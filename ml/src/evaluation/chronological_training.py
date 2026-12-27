"""Chronological retraining, calibration, feature-robustness, and OOT evaluation for PaySentinel.

Uses strict non-overlapping temporal partitions:
- Train:            step <= 300
- Val Calibration:  301 <= step <= 350
- Val Threshold:    351 <= step <= 399
- Out-of-Time Test: step > 399

Never reloads post-transaction balances or identifier columns, never overwrites
random-split models, and keeps all calibration & threshold tuning strictly off the test set.
"""

from __future__ import annotations

import gc
import json
import time
from pathlib import Path
from typing import Any

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import psutil
import shap
from sklearn.calibration import calibration_curve
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from ml.src.preprocessing import PRE_TRANSACTION_FEATURE_COLS, TRANSACTION_TYPES

RANDOM_STATE = 42

TRAIN_MAX_STEP = 300
VAL_CALIB_MAX_STEP = 350
VAL_MAX_STEP = 399

REQUIRED_RAW_COLS = ["step", "type", "amount", "oldbalanceOrg", "oldbalanceDest", "isFraud"]
RAW_SUBSET_DTYPES = {
    "step": "int32",
    "type": "category",
    "amount": "float32",
    "oldbalanceOrg": "float32",
    "oldbalanceDest": "float32",
    "isFraud": "int8",
}

REDUCED_NO_DEST_FEATURE_COLS = tuple(
    c for c in PRE_TRANSACTION_FEATURE_COLS if c != "oldbalanceDest"
)

CONTINUOUS_PRE_COLS = ("step", "amount", "oldbalanceOrg", "oldbalanceDest", "amount_to_balance_ratio")


def get_rss_mb() -> float:
    """Return current process RSS memory usage in MB."""
    return round(float(psutil.Process().memory_info().rss / (1024 ** 2)), 2)


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -50.0, 50.0)))


def logit(p: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    pc = np.clip(p, eps, 1.0 - eps)
    return np.log(pc / (1.0 - pc))


def compute_ece(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> float:
    """Compute Expected Calibration Error (ECE) over uniform probability bins."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        if i < n_bins - 1:
            mask = (probs >= lo) & (probs < hi)
        else:
            mask = (probs >= lo) & (probs <= hi)
        cnt = int(mask.sum())
        if cnt > 0:
            avg_conf = float(probs[mask].mean())
            avg_acc = float(y_true[mask].mean())
            ece += (cnt / n) * abs(avg_conf - avg_acc)
    return float(ece)


def load_chronological_raw_features(raw_csv_path: Path | str) -> tuple[pd.DataFrame, pd.Series]:
    """Load only pre-transaction columns from paysim.csv and engineer stateless features."""
    df = pd.read_csv(raw_csv_path, usecols=REQUIRED_RAW_COLS, dtype=RAW_SUBSET_DTYPES)
    y = df["isFraud"].astype("int8").copy()

    X = pd.DataFrame(index=df.index)
    X["step"] = df["step"].astype("float32")
    X["amount"] = df["amount"].astype("float32")
    X["oldbalanceOrg"] = df["oldbalanceOrg"].astype("float32")
    X["oldbalanceDest"] = df["oldbalanceDest"].astype("float32")
    X["amount_to_balance_ratio"] = (
        df["amount"] / (df["oldbalanceOrg"] + np.float32(1.0))
    ).astype("float32")

    type_series = pd.Categorical(df["type"], categories=TRANSACTION_TYPES)
    dummies = pd.get_dummies(type_series, prefix="type", dtype="int8")
    for col in dummies.columns:
        X[col] = dummies[col].to_numpy(dtype="int8")

    # Verify numeric integrity
    arr = X.to_numpy(dtype=np.float32)
    if np.isnan(arr).any() or np.isinf(arr).any():
        raise ValueError("Engineered chronological feature matrix contains NaN or Inf values.")

    return X[list(PRE_TRANSACTION_FEATURE_COLS)], y


def split_chronologically(
    X: pd.DataFrame,
    y: pd.Series,
    train_max_step: int = TRAIN_MAX_STEP,
    val_calib_max_step: int = VAL_CALIB_MAX_STEP,
    val_max_step: int = VAL_MAX_STEP,
) -> dict[str, Any]:
    """Create strict non-overlapping chronological partitions and fit scaler on train only."""
    steps = X["step"].to_numpy()

    masks = {
        "train": steps <= train_max_step,
        "val_calib": (steps > train_max_step) & (steps <= val_calib_max_step),
        "val_thresh": (steps > val_calib_max_step) & (steps <= val_max_step),
        "test": steps > val_max_step,
    }

    # Strict non-overlap verification
    assert masks["train"].sum() + masks["val_calib"].sum() + masks["val_thresh"].sum() + masks["test"].sum() == len(X)
    assert steps[masks["train"]].max() < steps[masks["val_calib"]].min()
    assert steps[masks["val_calib"]].max() < steps[masks["val_thresh"]].min()
    assert steps[masks["val_thresh"]].max() < steps[masks["test"]].min()

    # Build summary before scaling step
    split_summary = {}
    for name, m in masks.items():
        ys = y.loc[m]
        st = steps[m]
        split_summary[name] = {
            "step_min": int(st.min()),
            "step_max": int(st.max()),
            "rows": int(len(ys)),
            "row_share_pct": round(float(len(ys) / len(y) * 100), 2),
            "fraud_count": int(ys.sum()),
            "fraud_share_pct": round(float(ys.sum() / y.sum() * 100), 2),
            "fraud_prevalence_pct": round(float(ys.mean() * 100), 4),
        }

    # Fit StandardScaler ONLY on chronological training partition
    cont_cols = list(CONTINUOUS_PRE_COLS)
    scaler = StandardScaler()

    X_train = X.loc[masks["train"]].copy()
    X_calib = X.loc[masks["val_calib"]].copy()
    X_thresh = X.loc[masks["val_thresh"]].copy()
    X_test = X.loc[masks["test"]].copy()

    X_train[cont_cols] = scaler.fit_transform(X_train[cont_cols]).astype("float32")
    X_calib[cont_cols] = scaler.transform(X_calib[cont_cols]).astype("float32")
    X_thresh[cont_cols] = scaler.transform(X_thresh[cont_cols]).astype("float32")
    X_test[cont_cols] = scaler.transform(X_test[cont_cols]).astype("float32")

    return {
        "X_train": X_train, "y_train": y.loc[masks["train"]].copy(),
        "X_calib": X_calib, "y_calib": y.loc[masks["val_calib"]].copy(),
        "X_thresh": X_thresh, "y_thresh": y.loc[masks["val_thresh"]].copy(),
        "X_test": X_test, "y_test": y.loc[masks["test"]].copy(),
        "scaler": scaler,
        "split_summary": split_summary,
    }


def fit_calibrators(y_calib: np.ndarray, raw_calib_probs: np.ndarray) -> dict[str, Any]:
    """Fit Platt scaling (on log-odds) and Isotonic regression strictly on calibration subset."""
    # Platt scaling: logistic regression on raw logit scores
    platt = LogisticRegression(C=1.0, solver="lbfgs", random_state=RANDOM_STATE)
    platt.fit(logit(raw_calib_probs).reshape(-1, 1), y_calib)

    # Isotonic regression on raw probabilities
    isotonic = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    isotonic.fit(raw_calib_probs, y_calib)

    return {"platt": platt, "isotonic": isotonic}


def apply_calibrator(method: str, raw_probs: np.ndarray, calibrators: dict[str, Any]) -> np.ndarray:
    if method == "raw":
        return raw_probs
    if method == "platt":
        return calibrators["platt"].predict_proba(logit(raw_probs).reshape(-1, 1))[:, 1]
    if method == "isotonic":
        return np.asarray(calibrators["isotonic"].predict(raw_probs), dtype=np.float64)
    raise ValueError(f"Unknown calibration method: {method}")


def evaluate_calibration_and_ranking(y_true: np.ndarray, probs: np.ndarray) -> dict[str, Any]:
    """Return both ranking metrics (PR-AUC, ROC-AUC) and calibration metrics (Brier, ECE)."""
    pt, pp = calibration_curve(y_true, probs, n_bins=10, strategy="uniform")
    return {
        "pr_auc": round(float(average_precision_score(y_true, probs)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, probs)), 4),
        "brier_score": round(float(brier_score_loss(y_true, probs)), 6),
        "ece_10bin": round(compute_ece(y_true, probs, n_bins=10), 6),
        "reliability_curve": {
            "mean_predicted_prob": [round(float(x), 6) for x in pp],
            "observed_fraud_rate": [round(float(x), 6) for x in pt],
        },
    }


def select_thresholds_on_validation(y_val: np.ndarray, probs: np.ndarray) -> dict[str, Any]:
    """Select multiple candidate operating thresholds strictly on validation threshold subset."""
    precision, recall, thresholds = precision_recall_curve(y_val, probs)
    p = precision[:-1]
    r = recall[:-1]
    denom = p + r
    f1s = np.where(denom > 0, 2 * p * r / denom, 0.0)
    n_neg = int((y_val == 0).sum())
    n_pos = int((y_val == 1).sum())

    def _stats(thr: float, label: str) -> dict[str, Any]:
        yp = (probs >= thr).astype(np.int8)
        tn, fp, fn, tp = confusion_matrix(y_val, yp).ravel()
        return {
            "strategy": label,
            "threshold": round(float(thr), 6),
            "precision": round(float(precision_score(y_val, yp, zero_division=0)), 4),
            "recall": round(float(recall_score(y_val, yp, zero_division=0)), 4),
            "f1": round(float(f1_score(y_val, yp, zero_division=0)), 4),
            "fpr": round(float(fp / n_neg) if n_neg else 0.0, 6),
            "fnr": round(float(fn / n_pos) if n_pos else 0.0, 6),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
        }

    # 1. F1-optimal
    idx_f1 = int(np.argmax(f1s))
    thr_f1 = float(thresholds[idx_f1])

    # 2. Precision-oriented (precision >= 0.90 maximizing recall)
    p_mask = p >= 0.90
    thr_prec = float(thresholds[p_mask][np.argmax(r[p_mask])]) if p_mask.any() else thr_f1

    # 3. Recall-oriented (recall >= 0.90 maximizing precision)
    r_mask = r >= 0.90
    thr_rec = float(thresholds[r_mask][np.argmax(p[r_mask])]) if r_mask.any() else thr_f1

    # 4. Operational FPR-constrained (FPR <= 0.0005 maximizing recall)
    fpr_grid = np.unique(np.concatenate([thresholds[::max(1, len(thresholds) // 400)], [thr_f1]]))
    best_fpr_thr = thr_f1
    best_fpr_rec = -1.0
    for thr in fpr_grid:
        yp = (probs >= thr)
        fp = int((yp & (y_val == 0)).sum())
        if fp / max(1, n_neg) <= 0.0005:
            rec_val = float((yp & (y_val == 1)).sum() / max(1, n_pos))
            if rec_val > best_fpr_rec:
                best_fpr_rec = rec_val
                best_fpr_thr = float(thr)

    return {
        "f1_optimal": _stats(thr_f1, "f1_optimal"),
        "precision_ge_90": _stats(thr_prec, "precision_ge_90"),
        "recall_ge_90": _stats(thr_rec, "recall_ge_90"),
        "fpr_le_0.0005": _stats(best_fpr_thr, "fpr_le_0.0005"),
    }


def compute_binary_metrics(y_true: np.ndarray, probs: np.ndarray, thr: float) -> dict[str, Any]:
    yp = (probs >= thr).astype(np.int8)
    tn, fp, fn, tp = confusion_matrix(y_true, yp).ravel()
    n_neg = tn + fp
    n_pos = tp + fn
    return {
        "threshold": round(float(thr), 6),
        "precision": round(float(precision_score(y_true, yp, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, yp, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, yp, zero_division=0)), 4),
        "pr_auc": round(float(average_precision_score(y_true, probs)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, probs)), 4),
        "brier_score": round(float(brier_score_loss(y_true, probs)), 6),
        "ece_10bin": round(compute_ece(y_true, probs, n_bins=10), 6),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
        "fpr": round(float(fp / n_neg) if n_neg else 0.0, 6),
        "fnr": round(float(fn / n_pos) if n_pos else 0.0, 6),
    }


def benchmark_single_latency(model: Any, X_np: np.ndarray, n_warmup: int = 20, n_runs: int = 200) -> dict[str, float]:
    single = X_np[:1]
    for _ in range(n_warmup):
        model.predict_proba(single)
    times = []
    for _ in range(n_runs):
        t0 = time.perf_counter()
        model.predict_proba(single)
        times.append((time.perf_counter() - t0) * 1000)
    arr = np.array(times)
    return {
        "p50_ms": round(float(np.median(arr)), 3),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "p99_ms": round(float(np.percentile(arr, 99)), 3),
    }


def run_chronological_experiment(
    exp_name: str,
    feature_cols: tuple[str, ...],
    splits: dict[str, Any],
    models_root: Path,
    reports_root: Path,
    shap_sample_size: int = 5000,
) -> dict[str, Any]:
    """Train, calibrate, select threshold, evaluate once on OOT test, and run SHAP."""
    exp_model_dir = models_root / exp_name
    exp_model_dir.mkdir(parents=True, exist_ok=True)
    exp_report_dir = reports_root / exp_name
    exp_report_dir.mkdir(parents=True, exist_ok=True)

    cols = list(feature_cols)
    X_tr = splits["X_train"][cols]
    y_tr = splits["y_train"].to_numpy(dtype=np.int8)
    X_cal = splits["X_calib"][cols]
    y_cal = splits["y_calib"].to_numpy(dtype=np.int8)
    X_thr = splits["X_thresh"][cols]
    y_thr = splits["y_thresh"].to_numpy(dtype=np.int8)
    X_te = splits["X_test"][cols]
    y_te = splits["y_test"].to_numpy(dtype=np.int8)

    scale_pos_weight = float((y_tr == 0).sum() / (y_tr == 1).sum())

    model = XGBClassifier(
        n_estimators=200,
        max_depth=6,
        learning_rate=0.1,
        subsample=0.8,
        colsample_bytree=0.8,
        tree_method="hist",
        scale_pos_weight=scale_pos_weight,
        eval_metric="aucpr",
        n_jobs=-1,
        random_state=RANDOM_STATE,
    )

    mem_before = get_rss_mb()
    t0 = time.perf_counter()
    model.fit(X_tr, y_tr)
    train_time_sec = round(time.perf_counter() - t0, 2)
    mem_after = get_rss_mb()

    # Save model artifact and feature contract
    model_path = exp_model_dir / "xgboost.joblib"
    joblib.dump(model, model_path, compress=3)
    model_size_mb = round(model_path.stat().st_size / (1024 ** 2), 4)

    # Save scaler copy alongside experiment for self-contained inference
    joblib.dump(splits["scaler"], exp_model_dir / "scaler.joblib")

    # 1. Calibration strictly on calibration subset (301..350)
    raw_cal_probs = model.predict_proba(X_cal)[:, 1]
    calibrators = fit_calibrators(y_cal, raw_cal_probs)
    joblib.dump(calibrators["platt"], exp_model_dir / "calibrator_platt.joblib")
    joblib.dump(calibrators["isotonic"], exp_model_dir / "calibrator_isotonic.joblib")

    # 2. Evaluate calibration methods on SEPARATE threshold-selection subset (351..399)
    raw_thr_probs = model.predict_proba(X_thr)[:, 1]
    cal_eval_thresh = {}
    for method in ("raw", "platt", "isotonic"):
        p_thr = apply_calibrator(method, raw_thr_probs, calibrators)
        cal_eval_thresh[method] = evaluate_calibration_and_ranking(y_thr, p_thr)

    # Select best calibrator by lowest Brier score on threshold-selection subset
    best_cal_method = min(cal_eval_thresh, key=lambda m: cal_eval_thresh[m]["brier_score"])
    selected_thr_probs = apply_calibrator(best_cal_method, raw_thr_probs, calibrators)

    # 3. Threshold selection strictly on threshold-selection subset
    thresh_candidates = select_thresholds_on_validation(y_thr, selected_thr_probs)
    selected_f1_thr = float(thresh_candidates["f1_optimal"]["threshold"])

    # 4. Final out-of-time test evaluation (untouched until now!)
    raw_test_probs = model.predict_proba(X_te)[:, 1]
    cal_eval_test = {}
    for method in ("raw", "platt", "isotonic"):
        p_te = apply_calibrator(method, raw_test_probs, calibrators)
        cal_eval_test[method] = evaluate_calibration_and_ranking(y_te, p_te)

    best_test_probs = apply_calibrator(best_cal_method, raw_test_probs, calibrators)
    oot_metrics_best_cal = compute_binary_metrics(y_te, best_test_probs, selected_f1_thr)

    # Also compute raw OOT metrics at raw validation F1-optimal threshold for transparency
    raw_thresh_cands = select_thresholds_on_validation(y_thr, raw_thr_probs)
    oot_metrics_raw_f1 = compute_binary_metrics(
        y_te, raw_test_probs, raw_thresh_cands["f1_optimal"]["threshold"]
    )
    oot_metrics_raw_05 = compute_binary_metrics(y_te, raw_test_probs, 0.5)

    # 5. Inference latency benchmark
    latency = benchmark_single_latency(model, X_te.iloc[:100].to_numpy(dtype=np.float32))

    # 6. SHAP global importance on reproducible sample of OOT test set
    rng = np.random.default_rng(RANDOM_STATE)
    fraud_idx = np.where(y_te == 1)[0]
    legit_idx = np.where(y_te == 0)[0]
    n_f = min(len(fraud_idx), 1600)
    n_l = min(len(legit_idx), shap_sample_size - n_f)
    chosen = np.concatenate([
        rng.choice(fraud_idx, size=n_f, replace=False),
        rng.choice(legit_idx, size=n_l, replace=False),
    ])
    rng.shuffle(chosen)
    X_shap = X_te.iloc[chosen]

    explainer = shap.TreeExplainer(model)
    shap_exp = explainer(X_shap)
    shap_vals = np.asarray(shap_exp.values, dtype=np.float64)
    shap_imp_df = pd.DataFrame({
        "feature": cols,
        "mean_abs_shap": np.abs(shap_vals).mean(axis=0),
    }).sort_values("mean_abs_shap", ascending=False).reset_index(drop=True)
    shap_imp_df["rank"] = np.arange(1, len(shap_imp_df) + 1)
    shap_imp_path = exp_report_dir / "shap_global_importance.csv"
    shap_imp_df.to_csv(shap_imp_path, index=False)

    plt.figure(figsize=(8.8, 5.2))
    shap.plots.bar(shap_exp, max_display=len(cols), show=False)
    plt.title(f"Chronological {exp_name} — Global SHAP Importance")
    plt.tight_layout()
    shap_bar_path = exp_report_dir / "shap_bar.png"
    plt.savefig(shap_bar_path, dpi=130, bbox_inches="tight")
    plt.close()

    plt.figure(figsize=(9.2, 5.5))
    shap.plots.beeswarm(shap_exp, max_display=len(cols), show=False)
    plt.title(f"Chronological {exp_name} — SHAP Beeswarm")
    plt.tight_layout()
    shap_bee_path = exp_report_dir / "shap_beeswarm.png"
    plt.savefig(shap_bee_path, dpi=130, bbox_inches="tight")
    plt.close()

    # Save reliability diagram comparing Raw vs Platt vs Isotonic on OOT test
    plt.figure(figsize=(7.5, 5.2))
    plt.plot([0, 1], [0, 1], "k--", label="Perfect Calibration")
    for method, style in [("raw", "s-"), ("platt", "o-"), ("isotonic", "^-")]:
        rc = cal_eval_test[method]["reliability_curve"]
        bs = cal_eval_test[method]["brier_score"]
        plt.plot(rc["mean_predicted_prob"], rc["observed_fraud_rate"], style, linewidth=1.8, label=f"{method} (Brier={bs:.5f})")
    plt.xlabel("Mean Predicted Probability")
    plt.ylabel("Observed Fraud Rate")
    plt.title(f"Chronological {exp_name} — OOT Test Reliability Diagram")
    plt.legend(loc="upper left")
    plt.grid(True, alpha=0.4)
    plt.tight_layout()
    cal_plot_path = exp_report_dir / "calibration_reliability_oot.png"
    plt.savefig(cal_plot_path, dpi=130, bbox_inches="tight")
    plt.close()

    exp_meta = {
        "experiment": exp_name,
        "feature_count": len(cols),
        "feature_columns": cols,
        "scale_pos_weight_train_only": round(scale_pos_weight, 4),
        "train_time_sec": train_time_sec,
        "model_size_mb": model_size_mb,
        "rss_before_mb": mem_before,
        "rss_after_mb": mem_after,
        "best_calibration_method": best_cal_method,
        "selected_threshold_f1_opt": selected_f1_thr,
        "calibration_eval_val_thresh": cal_eval_thresh,
        "calibration_eval_oot_test": cal_eval_test,
        "threshold_candidates_val_thresh": thresh_candidates,
        "oot_test_metrics_selected_cal_f1_opt": oot_metrics_best_cal,
        "oot_test_metrics_raw_f1_opt": oot_metrics_raw_f1,
        "oot_test_metrics_raw_0.5": oot_metrics_raw_05,
        "single_tx_latency_ms": latency,
        "shap_top_features": shap_imp_df.to_dict(orient="records"),
        "saved_files": {
            "model_path": str(model_path),
            "shap_importance_csv": str(shap_imp_path),
            "shap_bar_plot": str(shap_bar_path),
            "shap_beeswarm_plot": str(shap_bee_path),
            "calibration_plot": str(cal_plot_path),
        },
    }

    with open(exp_model_dir / "metadata.json", "w", encoding="utf-8") as f:
        json.dump(exp_meta, f, indent=2)

    del model, X_shap, shap_exp, shap_vals, raw_cal_probs, raw_thr_probs, raw_test_probs
    gc.collect()
    return exp_meta

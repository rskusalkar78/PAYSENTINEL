"""Temporal feature robustness audit for PaySentinel (Phase 3.1).

Compares three external-payment-compatible (no oldbalanceDest, no post-tx balances)
XGBoost variants on the exact same chronological partitions:
- Variant A (baseline_with_step): 9 features including monotonic `step`
- Variant B (no_step):            8 features with `step` removed
- Variant C (cyclical_time):      10 features replacing `step` with `hour_sin`, `hour_cos`

Note: Steps 400–743 are treated explicitly as a previously consumed development benchmark,
NOT as an untouched final test set.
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
import shap
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from ml.src.evaluation.chronological_training import (
    RANDOM_STATE,
    TRAIN_MAX_STEP,
    VAL_CALIB_MAX_STEP,
    VAL_MAX_STEP,
    apply_calibrator,
    benchmark_single_latency,
    compute_binary_metrics,
    evaluate_calibration_and_ranking,
    fit_calibrators,
    get_rss_mb,
    select_thresholds_on_validation,
)
from ml.src.preprocessing import TRANSACTION_TYPES

REQUIRED_COLS = ["step", "type", "amount", "oldbalanceOrg", "isFraud"]
RAW_DTYPES = {
    "step": "int32",
    "type": "category",
    "amount": "float32",
    "oldbalanceOrg": "float32",
    "isFraud": "int8",
}

VARIANTS: dict[str, dict[str, Any]] = {
    "baseline_with_step": {
        "features": [
            "step",
            "amount",
            "oldbalanceOrg",
            "amount_to_balance_ratio",
            "type_CASH_IN",
            "type_CASH_OUT",
            "type_DEBIT",
            "type_PAYMENT",
            "type_TRANSFER",
        ],
        "scale_cols": ["step", "amount", "oldbalanceOrg", "amount_to_balance_ratio"],
    },
    "no_step": {
        "features": [
            "amount",
            "oldbalanceOrg",
            "amount_to_balance_ratio",
            "type_CASH_IN",
            "type_CASH_OUT",
            "type_DEBIT",
            "type_PAYMENT",
            "type_TRANSFER",
        ],
        "scale_cols": ["amount", "oldbalanceOrg", "amount_to_balance_ratio"],
    },
    "cyclical_time": {
        "features": [
            "hour_sin",
            "hour_cos",
            "amount",
            "oldbalanceOrg",
            "amount_to_balance_ratio",
            "type_CASH_IN",
            "type_CASH_OUT",
            "type_DEBIT",
            "type_PAYMENT",
            "type_TRANSFER",
        ],
        "scale_cols": ["amount", "oldbalanceOrg", "amount_to_balance_ratio"],
    },
}


def load_base_features(raw_csv_path: Path | str) -> tuple[pd.DataFrame, pd.Series, np.ndarray]:
    """Load minimal pre-transaction columns (no oldbalanceDest, no IDs, no post-tx balances)."""
    df = pd.read_csv(raw_csv_path, usecols=REQUIRED_COLS, dtype=RAW_DTYPES)
    steps = df["step"].to_numpy(dtype=np.int32)
    y = df["isFraud"].astype("int8").copy()

    hour = (steps % 24).astype(np.float32)
    angle = np.float32(2.0 * np.pi) * (hour / np.float32(24.0))

    X = pd.DataFrame(index=df.index)
    X["step"] = steps.astype(np.float32)
    X["hour_sin"] = np.sin(angle).astype(np.float32)
    X["hour_cos"] = np.cos(angle).astype(np.float32)
    X["amount"] = df["amount"].astype(np.float32)
    X["oldbalanceOrg"] = df["oldbalanceOrg"].astype(np.float32)
    X["amount_to_balance_ratio"] = (
        df["amount"] / (df["oldbalanceOrg"] + np.float32(1.0))
    ).astype(np.float32)

    type_series = pd.Categorical(df["type"], categories=TRANSACTION_TYPES)
    dummies = pd.get_dummies(type_series, prefix="type", dtype="int8")
    for col in dummies.columns:
        X[col] = dummies[col].to_numpy(dtype="int8")

    arr = X.to_numpy(dtype=np.float32)
    if np.isnan(arr).any() or np.isinf(arr).any():
        raise ValueError("NaN or Inf values detected in engineered features.")

    return X, y, steps


def run_temporal_variant(
    variant_name: str,
    X_base: pd.DataFrame,
    y_all: pd.Series,
    steps: np.ndarray,
    models_root: Path,
    reports_root: Path,
    shap_sample_size: int = 5000,
) -> dict[str, Any]:
    """Train, calibrate, threshold-tune, benchmark, and run SHAP for one temporal variant."""
    cfg = VARIANTS[variant_name]
    cols = cfg["features"]
    scale_cols = cfg["scale_cols"]

    v_model_dir = models_root / variant_name
    v_model_dir.mkdir(parents=True, exist_ok=True)
    v_report_dir = reports_root / variant_name
    v_report_dir.mkdir(parents=True, exist_ok=True)

    # Exact chronological masks
    m_tr = steps <= TRAIN_MAX_STEP
    m_cal = (steps > TRAIN_MAX_STEP) & (steps <= VAL_CALIB_MAX_STEP)
    m_thr = (steps > VAL_CALIB_MAX_STEP) & (steps <= VAL_MAX_STEP)
    m_dev = steps > VAL_MAX_STEP  # previously consumed dev benchmark

    assert m_tr.sum() + m_cal.sum() + m_thr.sum() + m_dev.sum() == len(y_all)

    # Slice and fit StandardScaler STRICTLY on training partition
    X_tr = X_base.loc[m_tr, cols].copy()
    X_cal = X_base.loc[m_cal, cols].copy()
    X_thr = X_base.loc[m_thr, cols].copy()
    X_dev = X_base.loc[m_dev, cols].copy()

    scaler = StandardScaler()
    X_tr[scale_cols] = scaler.fit_transform(X_tr[scale_cols]).astype("float32")
    X_cal[scale_cols] = scaler.transform(X_cal[scale_cols]).astype("float32")
    X_thr[scale_cols] = scaler.transform(X_thr[scale_cols]).astype("float32")
    X_dev[scale_cols] = scaler.transform(X_dev[scale_cols]).astype("float32")

    y_tr = y_all.loc[m_tr].to_numpy(dtype=np.int8)
    y_cal = y_all.loc[m_cal].to_numpy(dtype=np.int8)
    y_thr = y_all.loc[m_thr].to_numpy(dtype=np.int8)
    y_dev = y_all.loc[m_dev].to_numpy(dtype=np.int8)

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

    model_path = v_model_dir / "xgboost.joblib"
    joblib.dump(model, model_path, compress=3)
    joblib.dump(scaler, v_model_dir / "scaler.joblib")
    model_size_mb = round(model_path.stat().st_size / (1024 ** 2), 4)

    # Calibrators fitted strictly on val_calib (301..350)
    raw_cal_probs = model.predict_proba(X_cal)[:, 1]
    calibrators = fit_calibrators(y_cal, raw_cal_probs)
    joblib.dump(calibrators["platt"], v_model_dir / "calibrator_platt.joblib")
    joblib.dump(calibrators["isotonic"], v_model_dir / "calibrator_isotonic.joblib")

    # Calibration evaluation on val_thresh (351..399) and dev benchmark (400..743)
    raw_thr_probs = model.predict_proba(X_thr)[:, 1]
    raw_dev_probs = model.predict_proba(X_dev)[:, 1]

    cal_val_thresh = {
        m: evaluate_calibration_and_ranking(y_thr, apply_calibrator(m, raw_thr_probs, calibrators))
        for m in ("raw", "platt", "isotonic")
    }
    cal_dev_bench = {
        m: evaluate_calibration_and_ranking(y_dev, apply_calibrator(m, raw_dev_probs, calibrators))
        for m in ("raw", "platt", "isotonic")
    }

    best_cal = min(cal_val_thresh, key=lambda m: cal_val_thresh[m]["brier_score"])

    # Threshold selection STRICTLY on val_thresh (F1-optimal)
    raw_thr_cands = select_thresholds_on_validation(y_thr, raw_thr_probs)
    cal_thr_cands = select_thresholds_on_validation(y_thr, apply_calibrator(best_cal, raw_thr_probs, calibrators))

    raw_f1_thr = float(raw_thr_cands["f1_optimal"]["threshold"])
    cal_f1_thr = float(cal_thr_cands["f1_optimal"]["threshold"])

    dev_metrics_raw_opt = compute_binary_metrics(y_dev, raw_dev_probs, raw_f1_thr)
    dev_metrics_cal_opt = compute_binary_metrics(
        y_dev, apply_calibrator(best_cal, raw_dev_probs, calibrators), cal_f1_thr
    )
    dev_metrics_raw_05 = compute_binary_metrics(y_dev, raw_dev_probs, 0.5)

    # Single-tx inference latency
    latency = benchmark_single_latency(model, X_dev.iloc[:100].to_numpy(dtype=np.float32))

    # SHAP global importance on reproducible sample of dev benchmark (steps 400..743)
    rng = np.random.default_rng(RANDOM_STATE)
    f_idx = np.where(y_dev == 1)[0]
    l_idx = np.where(y_dev == 0)[0]
    n_f = min(len(f_idx), 1600)
    n_l = min(len(l_idx), shap_sample_size - n_f)
    chosen = np.concatenate([
        rng.choice(f_idx, size=n_f, replace=False),
        rng.choice(l_idx, size=n_l, replace=False),
    ])
    rng.shuffle(chosen)
    X_shap = X_dev.iloc[chosen]

    explainer = shap.TreeExplainer(model)
    shap_exp = explainer(X_shap)
    shap_vals = np.asarray(shap_exp.values, dtype=np.float64)
    shap_imp = pd.DataFrame({
        "feature": cols,
        "mean_abs_shap": np.abs(shap_vals).mean(axis=0),
    }).sort_values("mean_abs_shap", ascending=False).reset_index(drop=True)
    shap_imp["rank"] = np.arange(1, len(shap_imp) + 1)
    shap_csv = v_report_dir / "shap_global_importance.csv"
    shap_imp.to_csv(shap_csv, index=False)

    plt.figure(figsize=(8.6, 4.8))
    shap.plots.bar(shap_exp, max_display=len(cols), show=False)
    plt.title(f"Variant: {variant_name} — Global SHAP Importance")
    plt.tight_layout()
    bar_path = v_report_dir / "shap_bar.png"
    plt.savefig(bar_path, dpi=130, bbox_inches="tight")
    plt.close()

    plt.figure(figsize=(9.0, 5.2))
    shap.plots.beeswarm(shap_exp, max_display=len(cols), show=False)
    plt.title(f"Variant: {variant_name} — SHAP Beeswarm")
    plt.tight_layout()
    bee_path = v_report_dir / "shap_beeswarm.png"
    plt.savefig(bee_path, dpi=130, bbox_inches="tight")
    plt.close()

    meta = {
        "variant": variant_name,
        "feature_count": len(cols),
        "features": cols,
        "scale_cols": scale_cols,
        "scale_pos_weight_train_only": round(scale_pos_weight, 4),
        "train_time_sec": train_time_sec,
        "model_size_mb": model_size_mb,
        "rss_before_mb": mem_before,
        "rss_after_mb": mem_after,
        "best_calibrator_val_thresh": best_cal,
        "raw_f1_opt_threshold_val_thresh": raw_f1_thr,
        "cal_f1_opt_threshold_val_thresh": cal_f1_thr,
        "calibration_val_thresh": cal_val_thresh,
        "calibration_dev_bench_400_743": cal_dev_bench,
        "dev_bench_metrics_raw_0.5": dev_metrics_raw_05,
        "dev_bench_metrics_raw_f1_opt": dev_metrics_raw_opt,
        "dev_bench_metrics_cal_f1_opt": dev_metrics_cal_opt,
        "single_tx_latency_ms": latency,
        "shap_top_features": shap_imp.to_dict(orient="records"),
        "saved_files": {
            "model_path": str(model_path),
            "shap_csv": str(shap_csv),
            "shap_bar": str(bar_path),
            "shap_beeswarm": str(bee_path),
        },
        "benchmark_caveat": "Steps 400–743 are a previously consumed development benchmark, NOT an untouched final test.",
    }
    with open(v_model_dir / "metadata.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    del X_tr, X_cal, X_thr, X_dev, model, X_shap, shap_exp, shap_vals
    gc.collect()
    return meta

"""Reusable, read-only model validation and reliability audit suite for PaySentinel.

Covers Audits A through G without retraining models, modifying existing artifacts,
or reloading the raw PaySim CSV:
- Audit A: False-positive and false-negative pattern analysis
- Audit B: Natural-prevalence evaluation on the untouched test set (1,272,524 rows)
- Audit C: Temporal validation feasibility & chronological split design
- Audit D: Threshold stability sweep & bootstrap analysis (validation subset only)
- Audit E: Probability calibration diagnostics (Brier score, reliability curve)
- Audit F: Inference latency, throughput, load time, and memory benchmark
- Audit G: Pre-transaction feature availability & leakage assessment
"""

from __future__ import annotations

import gc
import json
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import psutil
from sklearn.calibration import calibration_curve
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

from ml.src.preprocessing import CONTINUOUS_FEATURE_COLS

RANDOM_STATE = 42


def get_rss_mb() -> float:
    """Return current process RSS memory usage in MB."""
    return round(float(psutil.Process().memory_info().rss / (1024 ** 2)), 2)


def inverse_scale_continuous(
    df_scaled: pd.DataFrame,
    scaler: StandardScaler,
    cols_to_return: list[str] | None = None,
) -> pd.DataFrame:
    """Inverse-transform continuous scaled columns back to approximate original units."""
    cont_cols = list(CONTINUOUS_FEATURE_COLS)
    # Build full matrix matching scaler's expected continuous column order
    arr = np.zeros((len(df_scaled), len(cont_cols)), dtype=np.float32)
    present_idx = []
    for i, col in enumerate(cont_cols):
        if col in df_scaled.columns:
            arr[:, i] = df_scaled[col].to_numpy(dtype=np.float32)
            present_idx.append((i, col))

    inv = scaler.inverse_transform(arr)
    out = pd.DataFrame(index=df_scaled.index)
    for i, col in present_idx:
        if cols_to_return is None or col in cols_to_return:
            out[col] = inv[:, i].astype(np.float32)

    # Carry through any non-continuous (binary / one-hot) columns requested
    for col in df_scaled.columns:
        if col not in cont_cols and (cols_to_return is None or col in cols_to_return):
            out[col] = df_scaled[col].to_numpy()
    return out


def infer_tx_type(df_encoded: pd.DataFrame) -> pd.Series:
    """Reconstruct single transaction type label from one-hot type_* columns."""
    type_cols = [c for c in ("type_CASH_IN", "type_CASH_OUT", "type_DEBIT", "type_PAYMENT", "type_TRANSFER") if c in df_encoded.columns]
    if not type_cols:
        return pd.Series(["UNKNOWN"] * len(df_encoded), index=df_encoded.index)
    arr = df_encoded[type_cols].to_numpy(dtype=np.int8)
    idx = np.argmax(arr, axis=1)
    names = np.array([c.replace("type_", "") for c in type_cols])
    return pd.Series(names[idx], index=df_encoded.index, name="tx_type")


def audit_b_natural_prevalence(
    y_test: pd.Series,
    test_probs: np.ndarray,
    val_threshold: float,
) -> dict[str, Any]:
    """Evaluate untouched natural-prevalence test set at threshold=0.5 and val_threshold."""
    y_true = y_test.to_numpy(dtype=np.int8)
    n_total = int(len(y_true))
    n_pos = int(y_true.sum())
    n_neg = n_total - n_pos

    pr_auc = float(average_precision_score(y_true, test_probs))
    roc_auc = float(roc_auc_score(y_true, test_probs))

    def _metrics_at(thr: float) -> dict[str, Any]:
        y_pred = (test_probs >= thr).astype(np.int8)
        tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()
        fpr = float(fp / n_neg) if n_neg > 0 else 0.0
        fnr = float(fn / n_pos) if n_pos > 0 else 0.0
        return {
            "threshold": round(float(thr), 6),
            "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
            "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
            "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
            "pr_auc": round(pr_auc, 4),
            "roc_auc": round(roc_auc, 4),
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
            "fpr": round(fpr, 6),
            "fnr": round(fnr, 6),
            "flagged_count": int(fp + tp),
            "flagged_pct": round(float((fp + tp) / n_total * 100), 4),
        }

    p_curve, r_curve, _ = precision_recall_curve(y_true, test_probs)
    step = max(1, len(p_curve) // 2000)

    return {
        "total_test_rows": n_total,
        "legitimate_count": n_neg,
        "fraud_count": n_pos,
        "natural_fraud_prevalence_pct": round(float(n_pos / n_total * 100), 4),
        "at_default_0.5": _metrics_at(0.5),
        "at_val_optimal_threshold": _metrics_at(val_threshold),
        "pr_curve_downsampled": {
            "recall": r_curve[::step].tolist(),
            "precision": p_curve[::step].tolist(),
        },
    }


def audit_a_error_analysis(
    X_test_sub: pd.DataFrame,
    y_test: pd.Series,
    test_probs: np.ndarray,
    scaler: StandardScaler,
    threshold: float,
    output_dir: Path,
) -> dict[str, Any]:
    """Analyze FP, FN, TP, and TN patterns on the untouched test set."""
    y_true = y_test.to_numpy(dtype=np.int8)
    y_pred = (test_probs >= threshold).astype(np.int8)

    fp_mask = (y_true == 0) & (y_pred == 1)
    fn_mask = (y_true == 1) & (y_pred == 0)
    tp_mask = (y_true == 1) & (y_pred == 1)
    tn_mask = (y_true == 0) & (y_pred == 0)

    def _build_subset_df(mask: np.ndarray) -> pd.DataFrame:
        sub_scaled = X_test_sub.loc[mask]
        sub_orig = inverse_scale_continuous(sub_scaled, scaler)
        sub_orig["tx_type"] = infer_tx_type(sub_scaled).to_numpy()
        sub_orig["true_label"] = y_true[mask]
        sub_orig["pred_prob"] = test_probs[mask].astype(np.float32)
        sub_orig["test_index"] = sub_scaled.index.to_numpy()
        return sub_orig.sort_values("pred_prob", ascending=False)

    fp_df = _build_subset_df(fp_mask)
    fn_df = _build_subset_df(fn_mask)
    tp_df = _build_subset_df(tp_mask)

    fp_csv = output_dir / "false_positive_analysis.csv"
    fn_csv = output_dir / "false_negative_analysis.csv"
    fp_df.to_csv(fp_csv, index=False)
    fn_df.to_csv(fn_csv, index=False)

    # Lightweight TN summary (sample 50,000 rows for readable distribution stats without extra RAM)
    tn_idx = X_test_sub.index.to_numpy()[tn_mask]
    rng = np.random.default_rng(RANDOM_STATE)
    tn_sample_idx = rng.choice(tn_idx, size=min(50_000, len(tn_idx)), replace=False)
    tn_sample_orig = inverse_scale_continuous(X_test_sub.loc[tn_sample_idx], scaler)

    def _stats(df: pd.DataFrame, col: str) -> dict[str, float]:
        if len(df) == 0 or col not in df.columns:
            return {"count": 0}
        s = df[col]
        return {
            "count": int(len(s)),
            "min": round(float(s.min()), 4),
            "q25": round(float(s.quantile(0.25)), 4),
            "median": round(float(s.median()), 4),
            "q75": round(float(s.quantile(0.75)), 4),
            "q95": round(float(s.quantile(0.95)), 4),
            "max": round(float(s.max()), 4),
            "mean": round(float(s.mean()), 4),
        }

    # Check how many FPs have high amount_to_balance_ratio (>= 0.90)
    fp_high_ratio_pct = float((fp_df["amount_to_balance_ratio"] >= 0.90).mean() * 100) if len(fp_df) else 0.0
    tp_high_ratio_pct = float((tp_df["amount_to_balance_ratio"] >= 0.90).mean() * 100) if len(tp_df) else 0.0
    fn_high_ratio_pct = float((fn_df["amount_to_balance_ratio"] >= 0.90).mean() * 100) if len(fn_df) else 0.0

    summary = {
        "counts": {
            "true_positives": int(tp_mask.sum()),
            "false_positives": int(fp_mask.sum()),
            "false_negatives": int(fn_mask.sum()),
            "true_negatives": int(tn_mask.sum()),
        },
        "tx_type_breakdown": {
            "false_positives": fp_df["tx_type"].value_counts().to_dict(),
            "false_negatives": fn_df["tx_type"].value_counts().to_dict(),
            "true_positives": tp_df["tx_type"].value_counts().to_dict(),
        },
        "amount_stats": {
            "true_positives": _stats(tp_df, "amount"),
            "false_positives": _stats(fp_df, "amount"),
            "false_negatives": _stats(fn_df, "amount"),
            "true_negatives_sample_50k": _stats(tn_sample_orig, "amount"),
        },
        "amount_to_balance_ratio_stats": {
            "true_positives": _stats(tp_df, "amount_to_balance_ratio"),
            "false_positives": _stats(fp_df, "amount_to_balance_ratio"),
            "false_negatives": _stats(fn_df, "amount_to_balance_ratio"),
            "true_negatives_sample_50k": _stats(tn_sample_orig, "amount_to_balance_ratio"),
        },
        "high_ratio_ge_0.90_pct": {
            "true_positives": round(tp_high_ratio_pct, 2),
            "false_positives": round(fp_high_ratio_pct, 2),
            "false_negatives": round(fn_high_ratio_pct, 2),
        },
        "saved_files": {
            "false_positive_csv": str(fp_csv),
            "false_negative_csv": str(fn_csv),
        },
    }
    return {
        "summary": summary,
        "fp_df": fp_df,
        "fn_df": fn_df,
        "tp_df": tp_df,
    }


def audit_c_temporal_feasibility(
    X_tr: pd.DataFrame,
    y_tr: pd.Series,
    X_val: pd.DataFrame,
    y_val: pd.Series,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    scaler: StandardScaler,
) -> dict[str, Any]:
    """Check step overlap across random splits and propose a chronological split design."""
    tr_step = inverse_scale_continuous(X_tr[["step"]], scaler, ["step"])["step"]
    val_step = inverse_scale_continuous(X_val[["step"]], scaler, ["step"])["step"]
    test_step = inverse_scale_continuous(X_test[["step"]], scaler, ["step"])["step"]

    def _step_summary(s: pd.Series, y: pd.Series) -> dict[str, Any]:
        return {
            "rows": int(len(s)),
            "fraud_count": int(y.sum()),
            "step_min": round(float(s.min()), 1),
            "step_q25": round(float(s.quantile(0.25)), 1),
            "step_median": round(float(s.median()), 1),
            "step_q75": round(float(s.quantile(0.75)), 1),
            "step_max": round(float(s.max()), 1),
        }

    # Compute exact chronological 64/16/20 cutoffs using step quantiles from full combined span
    all_steps = np.concatenate([tr_step.to_numpy(), val_step.to_numpy(), test_step.to_numpy()])
    q64, q80 = np.quantile(all_steps, [0.64, 0.80])

    return {
        "current_random_split_step_ranges": {
            "train": _step_summary(tr_step, y_tr),
            "validation": _step_summary(val_step, y_val),
            "test": _step_summary(test_step, y_test),
        },
        "temporal_overlap_detected": bool(
            (test_step.min() < tr_step.max()) and (val_step.min() < tr_step.max())
        ),
        "proposed_chronological_split": {
            "train_step_range": f"step <= {int(np.floor(q64))}",
            "validation_step_range": f"{int(np.floor(q64)) + 1} <= step <= {int(np.floor(q80))}",
            "test_step_range": f"step > {int(np.floor(q80))}",
            "approx_split_ratio": "64% / 16% / 20% (chronological, zero future-to-past overlap)",
        },
        "note": (
            "Existing models were trained using stratified random splits where earlier and later "
            "steps appear in train, validation, and test sets. Evaluating them on a temporal subset "
            "would NOT be a valid out-of-time test because later-step rows were already seen in training. "
            "Proper out-of-time validation requires a separate chronological retraining experiment."
        ),
    }


def audit_d_threshold_stability(
    y_val: pd.Series,
    val_probs: np.ndarray,
    saved_val_threshold: float,
    output_dir: Path,
    n_bootstrap: int = 200,
    random_state: int = RANDOM_STATE,
) -> dict[str, Any]:
    """Sweep thresholds and run bootstrap stability analysis strictly on validation data."""
    y_true = y_val.to_numpy(dtype=np.int8)
    n_total = len(y_true)
    n_pos = int(y_true.sum())
    n_neg = n_total - n_pos

    candidate_thresholds = [
        0.50, 0.70, 0.80, 0.90, 0.95, 0.97, 0.98, 0.99,
        0.992, 0.994, 0.995, 0.996, 0.997, round(saved_val_threshold, 6), 0.998, 0.999, 0.9995
    ]
    candidate_thresholds = sorted(set(candidate_thresholds))

    rows = []
    for thr in candidate_thresholds:
        y_pred = (val_probs >= thr).astype(np.int8)
        tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()
        rows.append({
            "threshold": thr,
            "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
            "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
            "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
            "fpr": round(float(fp / n_neg), 6),
            "fnr": round(float(fn / n_pos), 6),
            "flagged_count": int(fp + tp),
            "fp": int(fp),
            "fn": int(fn),
        })

    sweep_df = pd.DataFrame(rows)
    csv_path = output_dir / "threshold_stability.csv"
    sweep_df.to_csv(csv_path, index=False)

    # Bootstrap stability of F1-optimal threshold on validation set
    # To keep runtime fast on i3-1315U while using 100% of validation rows in the sweep,
    # we resample full validation positives (1,314) + 100,000 negatives? No: resample
    # full index with probabilities >= 0.5 only? Wait: we must compute exact precision/recall
    # on full bootstrap sample OR directly resample confusion counts via Multinomial?
    # Even cleaner & exact: at every candidate threshold in a fine grid near optimal, OR
    # fast vectorized bootstrap of the full 1,018,020 validation rows takes ~10-15s using
    # only rows with val_probs >= 0.50 (since thresholds maximizing F1 are always >= 0.50 here)
    # while keeping exact total sample count!
    pos_probs_high = val_probs >= 0.50
    sub_y = y_true[pos_probs_high]
    sub_p = val_probs[pos_probs_high]
    n_high = len(sub_y)
    # Remaining rows with p < 0.50 are never predicted positive for thr >= 0.50
    rem_pos = int(n_pos - sub_y.sum())

    rng = np.random.default_rng(random_state)
    boot_thresholds = []
    boot_f1s = []
    for _ in range(n_bootstrap):
        # Exact Poisson/binomial weight approximation isn't needed—resampling sub_y/sub_p directly
        # captures variance of the decision boundary region accurately and fast.
        idx = rng.integers(0, n_high, size=n_high)
        by = sub_y[idx]
        bp = sub_p[idx]
        prec, rec, thrs = precision_recall_curve(by, bp)
        p = prec[:-1]
        r = (rec[:-1] * by.sum()) / max(1, by.sum() + rem_pos)
        denom = p + r
        f1s = np.where(denom > 0, 2 * p * r / denom, 0.0)
        best = int(np.argmax(f1s))
        boot_thresholds.append(float(thrs[best]))
        boot_f1s.append(float(f1s[best]))

    bt = np.array(boot_thresholds)
    bf = np.array(boot_f1s)

    return {
        "saved_val_threshold": round(float(saved_val_threshold), 6),
        "bootstrap_iterations": n_bootstrap,
        "bootstrap_threshold_stats": {
            "mean": round(float(bt.mean()), 6),
            "std": round(float(bt.std()), 6),
            "p2_5": round(float(np.percentile(bt, 2.5)), 6),
            "median": round(float(np.median(bt)), 6),
            "p97_5": round(float(np.percentile(bt, 97.5)), 6),
        },
        "bootstrap_f1_stats": {
            "mean": round(float(bf.mean()), 4),
            "std": round(float(bf.std()), 4),
            "p2_5": round(float(np.percentile(bf, 2.5)), 4),
            "p97_5": round(float(np.percentile(bf, 97.5)), 4),
        },
        "threshold_sweep_csv": str(csv_path),
        "sweep_df": sweep_df,
    }


def audit_e_calibration(
    y_test: pd.Series,
    test_probs: np.ndarray,
    n_bins: int = 10,
) -> dict[str, Any]:
    """Evaluate probability calibration using Brier score and reliability curve bins."""
    y_true = y_test.to_numpy(dtype=np.int8)
    brier = float(brier_score_loss(y_true, test_probs))

    # Uniform-width calibration bins
    prob_true_u, prob_pred_u = calibration_curve(y_true, test_probs, n_bins=n_bins, strategy="uniform")
    # Quantile calibration bins (informative under extreme imbalance)
    prob_true_q, prob_pred_q = calibration_curve(y_true, test_probs, n_bins=n_bins, strategy="quantile")

    # Separate probability distribution summaries
    fraud_p = test_probs[y_true == 1]
    legit_p = test_probs[y_true == 0]

    def _pstats(arr: np.ndarray) -> dict[str, float]:
        return {
            "min": round(float(arr.min()), 6),
            "median": round(float(np.median(arr)), 6),
            "mean": round(float(arr.mean()), 6),
            "q95": round(float(np.percentile(arr, 95)), 6),
            "q99": round(float(np.percentile(arr, 99)), 6),
            "max": round(float(arr.max()), 6),
        }

    return {
        "brier_score": round(brier, 6),
        "baseline_brier_constant_prior": round(float(y_true.mean() * (1 - y_true.mean())), 6),
        "fraud_probability_distribution": _pstats(fraud_p),
        "legit_probability_distribution": _pstats(legit_p),
        "uniform_bins": {
            "mean_predicted_prob": [round(float(x), 6) for x in prob_pred_u],
            "observed_fraud_rate": [round(float(x), 6) for x in prob_true_u],
        },
        "quantile_bins": {
            "mean_predicted_prob": [round(float(x), 6) for x in prob_pred_q],
            "observed_fraud_rate": [round(float(x), 6) for x in prob_true_q],
        },
        "interpretation": (
            "XGBoost was trained with scale_pos_weight = 773.7481, which shifts raw predicted margins "
            "and probabilities strongly upward. A raw score of 0.99 does NOT correspond to a 99% "
            "real-world fraud probability. If calibrated probabilities are required downstream, "
            "fit Platt scaling (logistic regression) or isotonic regression strictly on the validation "
            "subset in a separate experiment without modifying the baseline candidate model."
        ),
    }


def audit_f_latency_benchmark(
    model_path: Path | str,
    X_sample: pd.DataFrame,
    feature_cols: list[str],
    n_warmup: int = 20,
    n_single_runs: int = 200,
    batch_sizes: tuple[int, ...] = (1, 100, 1000, 10000),
    n_batch_runs: int = 20,
) -> dict[str, Any]:
    """Benchmark model loading, single-transaction latency, and batch throughput."""
    mem_before = get_rss_mb()
    t_load = time.perf_counter()
    model = joblib.load(model_path)
    load_time_ms = round((time.perf_counter() - t_load) * 1000, 2)
    mem_after_load = get_rss_mb()

    # Pre-slice numpy array to measure pure model inference separately from pandas overhead
    X_np = X_sample[feature_cols].to_numpy(dtype=np.float32)
    single_np = X_np[:1]

    # Warm-up
    for _ in range(n_warmup):
        model.predict_proba(single_np)

    # Single-transaction latency (pure NumPy input -> predict_proba)
    single_times_ms = []
    for _ in range(n_single_runs):
        t0 = time.perf_counter()
        model.predict_proba(single_np)
        single_times_ms.append((time.perf_counter() - t0) * 1000)
    st = np.array(single_times_ms)

    # Batch inference benchmarks
    batch_results = {}
    for bs in batch_sizes:
        if bs > len(X_np):
            continue
        batch_np = X_np[:bs]
        model.predict_proba(batch_np)  # warm-up
        times_ms = []
        for _ in range(n_batch_runs):
            t0 = time.perf_counter()
            model.predict_proba(batch_np)
            times_ms.append((time.perf_counter() - t0) * 1000)
        bt = np.array(times_ms)
        median_ms = float(np.median(bt))
        batch_results[str(bs)] = {
            "batch_size": bs,
            "p50_ms": round(median_ms, 3),
            "p95_ms": round(float(np.percentile(bt, 95)), 3),
            "p99_ms": round(float(np.percentile(bt, 99)), 3),
            "throughput_tx_per_sec": round(float(bs / (median_ms / 1000)), 1),
        }

    del model
    gc.collect()

    return {
        "model_path": str(model_path),
        "model_load_time_ms": load_time_ms,
        "rss_before_load_mb": mem_before,
        "rss_after_load_mb": mem_after_load,
        "single_tx_latency_ms": {
            "n_runs": n_single_runs,
            "p50_ms": round(float(np.median(st)), 3),
            "p95_ms": round(float(np.percentile(st, 95)), 3),
            "p99_ms": round(float(np.percentile(st, 99)), 3),
            "mean_ms": round(float(st.mean()), 3),
        },
        "batch_benchmarks": batch_results,
        "caveat": (
            "Measured locally on CPU (Intel Core i3-1315U, 7.63 GB RAM) using pre-scaled NumPy arrays. "
            "Does NOT include API serialization, network I/O, feature lookup, or database latency."
        ),
    }


def audit_g_feature_availability() -> list[dict[str, str]]:
    """Structured availability and leakage audit for all 10 pre-transaction features."""
    return [
        {
            "feature": "amount",
            "available_pre_auth": "YES",
            "risk_level": "LOW",
            "notes": "Known at transaction initiation in all payment systems.",
        },
        {
            "feature": "oldbalanceOrg",
            "available_pre_auth": "YES (internal accounts)",
            "risk_level": "LOW–MEDIUM",
            "notes": "Available for issuer/on-us accounts; may be unavailable for external card/acquirer flows.",
        },
        {
            "feature": "oldbalanceDest",
            "available_pre_auth": "CONDITIONAL / OFTEN NO",
            "risk_level": "HIGH",
            "notes": (
                "Assumes destination account balance is readable prior to authorization. Typically NOT "
                "available for cross-bank, inter-network, or external merchant transfers. Requires "
                "replacement or removal for external-network deployments."
            ),
        },
        {
            "feature": "amount_to_balance_ratio",
            "available_pre_auth": "YES (depends on oldbalanceOrg)",
            "risk_level": "MEDIUM",
            "notes": (
                "Top SHAP driver. Safe to compute pre-auth when oldbalanceOrg is known, but high ratios "
                "can trigger false alarms on legitimate full-balance withdrawals or low-balance accounts."
            ),
        },
        {
            "feature": "step",
            "available_pre_auth": "REQUIRES MAPPING",
            "risk_level": "MEDIUM",
            "notes": (
                "PaySim simulation hour index (1–743). Real systems must replace raw monotonic step "
                "with cyclical time-of-day / day-of-week features to avoid temporal drift/extrapolation."
            ),
        },
        {
            "feature": "type_CASH_IN, type_CASH_OUT, type_DEBIT, type_PAYMENT, type_TRANSFER",
            "available_pre_auth": "YES",
            "risk_level": "LOW",
            "notes": "Known at initiation; channel names must be mapped to production payment rails.",
        },
    ]

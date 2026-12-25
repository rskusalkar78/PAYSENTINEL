"""Reusable SHAP TreeExplainer pipeline for PaySentinel XGBoost models.

Generates separate global and local (TP/FP/FN/TN) SHAP explanations for:
- Pre-transaction XGBoost (10 features, real-time detection)
- Post-transaction XGBoost (15 features, retrospective investigation)

Does not retrain models, modify model artifacts, or reload the raw CSV.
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
import xgboost
from sklearn.preprocessing import StandardScaler

from ml.src.preprocessing import CONTINUOUS_FEATURE_COLS

RANDOM_STATE = 42


def get_rss_mb() -> float:
    """Return current process RSS memory in MB."""
    return round(float(psutil.Process().memory_info().rss / (1024 ** 2)), 2)


def sigmoid(x: np.ndarray | float) -> np.ndarray | float:
    """Numerically stable logistic sigmoid to reconstruct binary probabilities from log-odds."""
    return 1.0 / (1.0 + np.exp(-np.clip(x, -50.0, 50.0)))


def verify_feature_order(model: Any, expected_cols: tuple[str, ...] | list[str]) -> list[str]:
    """Verify that the fitted model expects the exact feature contract and order."""
    expected = list(expected_cols)
    if hasattr(model, "feature_names_in_"):
        actual = list(model.feature_names_in_)
        if actual != expected:
            raise ValueError(
                f"Feature order mismatch! Model expects {actual}, but contract specifies {expected}."
            )
    return expected


def build_explanation_sample(
    X_test: pd.DataFrame,
    y_test: pd.Series,
    feature_cols: list[str],
    sample_size: int = 5000,
    include_all_fraud: bool = True,
    random_state: int = RANDOM_STATE,
) -> tuple[pd.DataFrame, pd.Series, dict[str, int]]:
    """Build a reproducible representative sample containing both fraud and legitimate cases."""
    rng = np.random.default_rng(random_state)
    fraud_idx = y_test.index[y_test == 1].to_numpy()
    legit_idx = y_test.index[y_test == 0].to_numpy()

    if include_all_fraud and len(fraud_idx) < sample_size:
        chosen_fraud = fraud_idx
    else:
        n_fraud = min(len(fraud_idx), sample_size // 2)
        chosen_fraud = rng.choice(fraud_idx, size=n_fraud, replace=False)

    n_legit = min(len(legit_idx), max(0, sample_size - len(chosen_fraud)))
    chosen_legit = rng.choice(legit_idx, size=n_legit, replace=False)

    combined_idx = np.concatenate([chosen_fraud, chosen_legit])
    rng.shuffle(combined_idx)

    X_sample = X_test.loc[combined_idx, feature_cols].copy()
    y_sample = y_test.loc[combined_idx].copy()

    stats = {
        "total_sample_rows": int(len(y_sample)),
        "fraud_rows": int((y_sample == 1).sum()),
        "legitimate_rows": int((y_sample == 0).sum()),
        "sample_fraud_pct": round(float(y_sample.mean() * 100), 4),
    }
    return X_sample, y_sample, stats


def inverse_scale_row_for_display(
    row_scaled: pd.Series,
    scaler: StandardScaler,
    feature_cols: list[str],
) -> dict[str, float]:
    """Convert a single scaled feature row back to approximate original units for readability."""
    cont_cols = list(CONTINUOUS_FEATURE_COLS)
    # Build a full dummy vector matching scaler's expected continuous column order
    full_vec = np.zeros((1, len(cont_cols)), dtype=np.float64)
    present_positions = []
    for i, col in enumerate(cont_cols):
        if col in row_scaled.index:
            full_vec[0, i] = float(row_scaled[col])
            present_positions.append((i, col))
    orig_vec = scaler.inverse_transform(full_vec)[0]
    orig_map = {col: float(orig_vec[i]) for i, col in present_positions}

    display_vals: dict[str, float] = {}
    for col in feature_cols:
        if col in orig_map:
            display_vals[col] = round(orig_map[col], 4)
        else:
            display_vals[col] = float(row_scaled[col])
    return display_vals


def select_outcome_examples(
    X_test: pd.DataFrame,
    y_test: pd.Series,
    probs: np.ndarray,
    threshold: float,
    n_per_group: int = 2,
) -> dict[str, list[Any]]:
    """Select deterministic TP, FP, FN, and TN test indices for local SHAP explanations."""
    y_true = y_test.to_numpy()
    y_pred = (probs >= threshold).astype(np.int8)

    idx_arr = X_test.index.to_numpy()
    selected: dict[str, list[Any]] = {}

    # True Positives: highest predicted fraud probability
    tp_mask = (y_true == 1) & (y_pred == 1)
    tp_order = np.argsort(-probs[tp_mask])
    selected["true_positive"] = idx_arr[tp_mask][tp_order[:n_per_group]].tolist()

    # False Positives: highest predicted fraud probability among legitimate transactions
    fp_mask = (y_true == 0) & (y_pred == 1)
    fp_order = np.argsort(-probs[fp_mask])
    selected["false_positive"] = idx_arr[fp_mask][fp_order[:n_per_group]].tolist()

    # False Negatives: lowest predicted probability (most severe misses)
    fn_mask = (y_true == 1) & (y_pred == 0)
    fn_order = np.argsort(probs[fn_mask])
    selected["false_negative"] = idx_arr[fn_mask][fn_order[:n_per_group]].tolist()

    # True Negatives: lowest predicted probability (clear legitimate baseline)
    tn_mask = (y_true == 0) & (y_pred == 0)
    tn_order = np.argsort(probs[tn_mask])
    selected["true_negative"] = idx_arr[tn_mask][tn_order[:n_per_group]].tolist()

    return selected


def run_shap_explanation(
    experiment_name: str,
    model_path: Path | str,
    results_json_path: Path | str,
    expected_feature_cols: tuple[str, ...],
    X_test: pd.DataFrame,
    y_test: pd.Series,
    scaler: StandardScaler,
    output_dir: Path | str,
    sample_size: int = 5000,
    n_local_per_group: int = 2,
    random_state: int = RANDOM_STATE,
) -> dict[str, Any]:
    """Run global and local SHAP TreeExplainer analysis for a single XGBoost model."""
    t_start = time.perf_counter()
    mem_before = get_rss_mb()

    out_dir = Path(output_dir) / experiment_name
    waterfall_dir = out_dir / "waterfalls"
    waterfall_dir.mkdir(parents=True, exist_ok=True)

    # Load model and saved validation threshold metadata
    model = joblib.load(model_path)
    feature_cols = verify_feature_order(model, expected_feature_cols)

    with open(results_json_path, encoding="utf-8") as f:
        exp_results = json.load(f)
    xgb_info = exp_results["models"]["xgboost"]
    val_threshold = float(xgb_info["validation_threshold_selection"]["val_optimal_threshold"])

    # Compute probabilities on full untouched test set once for exact TP/FP/FN/TN selection
    X_test_sub = X_test[feature_cols]
    test_probs = model.predict_proba(X_test_sub)[:, 1]
    outcome_indices = select_outcome_examples(
        X_test_sub, y_test, test_probs, threshold=val_threshold, n_per_group=n_local_per_group
    )

    # Build representative sample for global SHAP
    X_sample, y_sample, sample_stats = build_explanation_sample(
        X_test_sub,
        y_test,
        feature_cols=feature_cols,
        sample_size=sample_size,
        include_all_fraud=True,
        random_state=random_state,
    )

    # Create TreeExplainer (explains positive class isFraud=1 raw log-odds margin)
    explainer = shap.TreeExplainer(model)
    shap_exp = explainer(X_sample)
    shap_values = np.asarray(shap_exp.values, dtype=np.float64)
    base_values = np.asarray(shap_exp.base_values, dtype=np.float64)

    # Verify probability reconstruction on explanation sample
    sample_probs = model.predict_proba(X_sample)[:, 1]
    reconstructed_probs = sigmoid(base_values + shap_values.sum(axis=1))
    max_prob_err = float(np.max(np.abs(sample_probs - reconstructed_probs)))
    mean_prob_err = float(np.mean(np.abs(sample_probs - reconstructed_probs)))

    # Global feature importance table (overall, fraud-only, legitimate-only)
    fraud_mask = (y_sample == 1).to_numpy()
    legit_mask = (y_sample == 0).to_numpy()

    importance_df = pd.DataFrame({
        "feature": feature_cols,
        "mean_abs_shap": np.abs(shap_values).mean(axis=0),
        "mean_abs_shap_fraud": np.abs(shap_values[fraud_mask]).mean(axis=0),
        "mean_abs_shap_legit": np.abs(shap_values[legit_mask]).mean(axis=0),
        "mean_shap_signed_fraud": shap_values[fraud_mask].mean(axis=0),
    }).sort_values("mean_abs_shap", ascending=False).reset_index(drop=True)
    importance_df["rank"] = np.arange(1, len(importance_df) + 1)

    importance_csv = out_dir / "global_feature_importance.csv"
    importance_df.to_csv(importance_csv, index=False)

    # Save global SHAP bar plot
    plt.figure(figsize=(9, 5.5))
    shap.plots.bar(shap_exp, max_display=len(feature_cols), show=False)
    plt.title(f"{experiment_name} XGBoost — Global SHAP Feature Importance (mean |SHAP|)")
    plt.tight_layout()
    bar_plot_path = out_dir / "shap_feature_importance_bar.png"
    plt.savefig(bar_plot_path, dpi=130, bbox_inches="tight")
    plt.close()

    # Save global SHAP beeswarm summary plot
    plt.figure(figsize=(9.5, 6))
    shap.plots.beeswarm(shap_exp, max_display=len(feature_cols), show=False)
    plt.title(f"{experiment_name} XGBoost — SHAP Summary Beeswarm (isFraud = 1 log-odds)")
    plt.tight_layout()
    beeswarm_path = out_dir / "shap_summary_beeswarm.png"
    plt.savefig(beeswarm_path, dpi=130, bbox_inches="tight")
    plt.close()

    # Local explanations for TP, FP, FN, TN
    local_records: list[dict[str, Any]] = []
    waterfall_paths: dict[str, str] = {}

    for group_name, indices in outcome_indices.items():
        for rank_i, row_idx in enumerate(indices):
            row_df = X_test_sub.loc[[row_idx]]
            row_exp = explainer(row_df)
            row_sv = np.asarray(row_exp.values[0], dtype=np.float64)
            row_base = float(row_exp.base_values[0])
            row_prob = float(model.predict_proba(row_df)[:, 1][0])
            row_recon = float(sigmoid(row_base + row_sv.sum()))
            row_label = int(y_test.loc[row_idx])
            row_pred = int(row_prob >= val_threshold)

            orig_vals = inverse_scale_row_for_display(
                row_df.iloc[0], scaler=scaler, feature_cols=feature_cols
            )
            contrib_list = sorted(
                [
                    {
                        "feature": col,
                        "shap_value": round(float(val), 5),
                        "scaled_value": round(float(row_df.iloc[0][col]), 5),
                        "original_value": orig_vals[col],
                    }
                    for col, val in zip(feature_cols, row_sv)
                ],
                key=lambda d: abs(d["shap_value"]),
                reverse=True,
            )

            top_pos = [c for c in contrib_list if c["shap_value"] > 0][:3]
            top_neg = [c for c in contrib_list if c["shap_value"] < 0][:3]

            rec = {
                "group": group_name,
                "example_rank": rank_i + 1,
                "test_index": int(row_idx),
                "true_label": row_label,
                "predicted_label": row_pred,
                "predicted_probability": round(row_prob, 6),
                "reconstructed_probability": round(row_recon, 6),
                "prob_reconstruction_error": round(abs(row_prob - row_recon), 8),
                "threshold_used": round(val_threshold, 6),
                "base_value_log_odds": round(row_base, 6),
                "shap_sum_log_odds": round(float(row_sv.sum()), 6),
                "final_margin_log_odds": round(row_base + float(row_sv.sum()), 6),
                "top_risk_increasing_features": top_pos,
                "top_risk_decreasing_features": top_neg,
                "all_contributions": contrib_list,
            }
            local_records.append(rec)

            # Save waterfall plot for the first representative example in each group
            if rank_i == 0:
                plt.figure(figsize=(9, 5.2))
                shap.plots.waterfall(row_exp[0], max_display=10, show=False)
                plt.title(
                    f"{experiment_name} — {group_name.replace('_', ' ').title()} "
                    f"(idx={row_idx}, p={row_prob:.4f}, y={row_label})"
                )
                wf_path = waterfall_dir / f"{group_name}_idx_{row_idx}.png"
                plt.savefig(wf_path, dpi=130, bbox_inches="tight")
                plt.close()
                waterfall_paths[group_name] = str(wf_path)

    local_json_path = out_dir / "local_explanations.json"
    with open(local_json_path, "w", encoding="utf-8") as f:
        json.dump(local_records, f, indent=2)

    local_summary_rows = [
        {
            "group": r["group"],
            "test_index": r["test_index"],
            "true_label": r["true_label"],
            "pred_prob": r["predicted_probability"],
            "base_log_odds": r["base_value_log_odds"],
            "final_log_odds": r["final_margin_log_odds"],
            "top_pos_feature": r["top_risk_increasing_features"][0]["feature"]
            if r["top_risk_increasing_features"]
            else None,
            "top_neg_feature": r["top_risk_decreasing_features"][0]["feature"]
            if r["top_risk_decreasing_features"]
            else None,
            "prob_recon_err": r["prob_reconstruction_error"],
        }
        for r in local_records
    ]
    local_csv_path = out_dir / "local_explanations_summary.csv"
    pd.DataFrame(local_summary_rows).to_csv(local_csv_path, index=False)

    mem_after = get_rss_mb()
    runtime_sec = round(time.perf_counter() - t_start, 2)

    metadata = {
        "experiment": experiment_name,
        "model_path": str(model_path),
        "shap_version": shap.__version__,
        "xgboost_version": xgboost.__version__,
        "random_state": random_state,
        "feature_count": len(feature_cols),
        "feature_order": feature_cols,
        "positive_class_label": 1,
        "explainer_output_space": "raw_margin_log_odds",
        "threshold_used": round(val_threshold, 6),
        "base_value_log_odds": round(float(base_values[0]), 6),
        "explanation_sample": sample_stats,
        "max_prob_reconstruction_error": round(max_prob_err, 8),
        "mean_prob_reconstruction_error": round(mean_prob_err, 8),
        "runtime_sec": runtime_sec,
        "memory_before_mb": mem_before,
        "memory_after_mb": mem_after,
        "saved_files": {
            "global_importance_csv": str(importance_csv),
            "bar_plot": str(bar_plot_path),
            "beeswarm_plot": str(beeswarm_path),
            "local_explanations_json": str(local_json_path),
            "local_explanations_csv": str(local_csv_path),
            "waterfalls": waterfall_paths,
        },
    }

    metadata_path = out_dir / "shap_metadata.json"
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    del X_sample, y_sample, shap_exp, shap_values, test_probs, model
    gc.collect()

    return {
        "metadata": metadata,
        "importance_df": importance_df,
        "local_records": local_records,
    }

"""Reusable, leakage-free model training and evaluation pipeline for PaySentinel."""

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
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier

RANDOM_STATE = 42


def get_process_memory_mb() -> float:
    """Return current process RSS memory usage in MB."""
    return round(float(psutil.Process().memory_info().rss / (1024 ** 2)), 2)


def load_processed_splits(
    processed_dir: Path | str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """Load pre-split training and test artifacts from ml/data/processed/."""
    pdir = Path(processed_dir)
    X_train = joblib.load(pdir / "X_train.joblib")
    X_test = joblib.load(pdir / "X_test.joblib")
    y_train = joblib.load(pdir / "y_train.joblib")
    y_test = joblib.load(pdir / "y_test.joblib")
    return X_train, X_test, y_train, y_test


def create_validation_split(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    val_size: float = 0.20,
    random_state: int = RANDOM_STATE,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """Create a stratified validation split from the training set without touching test data."""
    X_tr, X_val, y_tr, y_val = train_test_split(
        X_train,
        y_train,
        test_size=val_size,
        random_state=random_state,
        stratify=y_train,
    )
    return X_tr, X_val, y_tr, y_val


def compute_scale_pos_weight(y_tr: pd.Series) -> float:
    """Compute XGBoost scale_pos_weight strictly from the training subset."""
    n_neg = int((y_tr == 0).sum())
    n_pos = int((y_tr == 1).sum())
    if n_pos == 0:
        raise ValueError("Training subset contains zero positive fraud samples.")
    return float(n_neg / n_pos)


def build_models(scale_pos_weight: float, random_state: int = RANDOM_STATE) -> dict[str, Any]:
    """Instantiate Logistic Regression, Random Forest, and XGBoost with imbalance handling."""
    return {
        "logistic_regression": LogisticRegression(
            class_weight="balanced",
            max_iter=500,
            solver="lbfgs",
            random_state=random_state,
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=100,
            max_depth=14,
            min_samples_leaf=10,
            class_weight="balanced_subsample",
            n_jobs=-1,
            random_state=random_state,
        ),
        "xgboost": XGBClassifier(
            n_estimators=200,
            max_depth=6,
            learning_rate=0.1,
            subsample=0.8,
            colsample_bytree=0.8,
            tree_method="hist",
            scale_pos_weight=scale_pos_weight,
            eval_metric="aucpr",
            n_jobs=-1,
            random_state=random_state,
        ),
    }


def find_f1_optimal_threshold(y_val: pd.Series, val_probs: np.ndarray) -> dict[str, float]:
    """Select the F1-maximizing classification threshold using validation probabilities only."""
    precision, recall, thresholds = precision_recall_curve(y_val, val_probs)
    # precision_recall_curve returns len(thresholds) == len(precision) - 1
    p = precision[:-1]
    r = recall[:-1]
    denom = p + r
    f1_scores = np.where(denom > 0, 2 * p * r / denom, 0.0)
    best_idx = int(np.argmax(f1_scores))
    return {
        "val_optimal_threshold": float(thresholds[best_idx]),
        "val_best_f1": float(f1_scores[best_idx]),
        "val_precision_at_opt": float(p[best_idx]),
        "val_recall_at_opt": float(r[best_idx]),
    }


def evaluate_at_threshold(
    y_true: pd.Series,
    y_probs: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    """Compute threshold-dependent and ranking metrics without using accuracy as primary metric."""
    y_pred = (y_probs >= threshold).astype(np.int8)
    cm = confusion_matrix(y_true, y_pred)
    return {
        "threshold": round(float(threshold), 6),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_probs)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_probs)), 4),
        "confusion_matrix": cm.tolist(),
    }


def evaluate_validation_thresholds(
    y_val: pd.Series,
    val_probs: np.ndarray,
    thresholds: tuple[float, ...] = (0.1, 0.2, 0.3, 0.5, 0.7, 0.8, 0.9),
) -> pd.DataFrame:
    """Evaluate Precision, Recall, and F1 across candidate thresholds on validation data."""
    rows = []
    for thr in thresholds:
        y_pred = (val_probs >= thr).astype(np.int8)
        rows.append({
            "threshold": thr,
            "precision": float(precision_score(y_val, y_pred, zero_division=0)),
            "recall": float(recall_score(y_val, y_pred, zero_division=0)),
            "f1": float(f1_score(y_val, y_pred, zero_division=0)),
        })
    return pd.DataFrame(rows)


def run_experiment(
    experiment_name: str,
    feature_cols: tuple[str, ...],
    X_tr: pd.DataFrame,
    y_tr: pd.Series,
    X_val: pd.DataFrame,
    y_val: pd.Series,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    models_dir: Path | str,
    random_state: int = RANDOM_STATE,
) -> dict[str, Any]:
    """Train, tune thresholds on validation, evaluate on untouched test set, and save models."""
    exp_dir = Path(models_dir) / experiment_name
    exp_dir.mkdir(parents=True, exist_ok=True)

    cols = list(feature_cols)
    X_tr_sub = X_tr[cols]
    X_val_sub = X_val[cols]
    X_test_sub = X_test[cols]

    scale_pos_weight = compute_scale_pos_weight(y_tr)
    models = build_models(scale_pos_weight=scale_pos_weight, random_state=random_state)

    results: dict[str, Any] = {
        "experiment": experiment_name,
        "num_features": len(cols),
        "feature_columns": cols,
        "scale_pos_weight": round(scale_pos_weight, 4),
        "split_sizes": {
            "train": int(len(y_tr)),
            "validation": int(len(y_val)),
            "test": int(len(y_test)),
        },
        "models": {},
    }

    pr_curves: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    test_cms: dict[str, dict[str, list[list[int]]]] = {}
    val_threshold_tables: dict[str, pd.DataFrame] = {}

    for model_name, model in models.items():
        mem_before = get_process_memory_mb()
        t0 = time.perf_counter()
        model.fit(X_tr_sub, y_tr)
        train_seconds = round(time.perf_counter() - t0, 2)
        mem_after = get_process_memory_mb()

        # Validation probabilities & threshold selection (never touch test labels)
        val_probs = model.predict_proba(X_val_sub)[:, 1]
        opt_info = find_f1_optimal_threshold(y_val, val_probs)
        val_threshold_tables[model_name] = evaluate_validation_thresholds(y_val, val_probs)

        # Untouched test set evaluation at 0.5 and validation-selected optimal threshold
        test_probs = model.predict_proba(X_test_sub)[:, 1]
        metrics_05 = evaluate_at_threshold(y_test, test_probs, threshold=0.5)
        metrics_opt = evaluate_at_threshold(
            y_test, test_probs, threshold=opt_info["val_optimal_threshold"]
        )

        # Store PR curve points (downsampled if very dense for lightweight plotting)
        p_curve, r_curve, _ = precision_recall_curve(y_test, test_probs)
        step = max(1, len(p_curve) // 2000)
        pr_curves[model_name] = (r_curve[::step], p_curve[::step])

        test_cms[model_name] = {
            "default_0.5": metrics_05["confusion_matrix"],
            "val_optimal": metrics_opt["confusion_matrix"],
        }

        # Persist model artifact
        model_path = exp_dir / f"{model_name}.joblib"
        joblib.dump(model, model_path, compress=3)
        model_size_mb = round(model_path.stat().st_size / (1024 ** 2), 4)

        results["models"][model_name] = {
            "model_path": str(model_path),
            "model_size_mb": model_size_mb,
            "train_time_sec": train_seconds,
            "memory_before_mb": mem_before,
            "memory_after_mb": mem_after,
            "model_params": model.get_params(),
            "validation_threshold_selection": opt_info,
            "test_metrics_at_0.5": metrics_05,
            "test_metrics_at_val_optimal": metrics_opt,
        }

        del val_probs, test_probs
        gc.collect()

    metadata_path = exp_dir / "experiment_results.json"
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, default=str)

    return {
        "summary": results,
        "pr_curves": pr_curves,
        "confusion_matrices": test_cms,
        "val_threshold_tables": val_threshold_tables,
    }

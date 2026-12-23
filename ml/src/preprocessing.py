"""Reusable, leakage-free data preprocessing pipeline for PaySentinel (PaySim dataset)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

RAW_DTYPES: dict[str, str] = {
    "step": "int32",
    "type": "category",
    "amount": "float32",
    "nameOrig": "string",
    "oldbalanceOrg": "float32",
    "newbalanceOrig": "float32",
    "nameDest": "string",
    "oldbalanceDest": "float32",
    "newbalanceDest": "float32",
    "isFraud": "int8",
    "isFlaggedFraud": "int8",
}

TARGET_COL = "isFraud"
IDENTIFIER_COLS = ("nameOrig", "nameDest")
LEGACY_FLAG_COLS = ("isFlaggedFraud",)
TRANSACTION_TYPES = ("CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER")

CONTINUOUS_FEATURE_COLS = (
    "step",
    "amount",
    "oldbalanceOrg",
    "newbalanceOrig",
    "oldbalanceDest",
    "newbalanceDest",
    "balance_change_orig",
    "balance_change_dest",
    "amount_to_balance_ratio",
)

BINARY_AND_ENCODED_COLS = (
    "is_zero_balance_orig",
    "type_CASH_IN",
    "type_CASH_OUT",
    "type_DEBIT",
    "type_PAYMENT",
    "type_TRANSFER",
)

ALL_FEATURE_COLS = CONTINUOUS_FEATURE_COLS + BINARY_AND_ENCODED_COLS

PRE_TRANSACTION_FEATURE_COLS = (
    "step",
    "amount",
    "oldbalanceOrg",
    "oldbalanceDest",
    "amount_to_balance_ratio",
    "type_CASH_IN",
    "type_CASH_OUT",
    "type_DEBIT",
    "type_PAYMENT",
    "type_TRANSFER",
)

POST_TRANSACTION_ONLY_COLS = (
    "newbalanceOrig",
    "newbalanceDest",
    "balance_change_orig",
    "balance_change_dest",
    "is_zero_balance_orig",
)

POST_TRANSACTION_FEATURE_COLS = ALL_FEATURE_COLS


def load_paysim_data(data_path: Path | str) -> pd.DataFrame:
    """Load the raw PaySim CSV using compact dtypes to minimize memory footprint."""
    path = Path(data_path)
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found at: {path}")
    return pd.read_csv(path, dtype=RAW_DTYPES)


def inspect_data_quality(df: pd.DataFrame) -> dict[str, Any]:
    """Return summary statistics for missing values, duplicates, dtypes, and target balance."""
    missing = df.isna().sum()
    fraud_counts = df[TARGET_COL].value_counts().sort_index()
    return {
        "rows": int(df.shape[0]),
        "cols": int(df.shape[1]),
        "memory_mb": round(float(df.memory_usage(deep=True).sum() / (1024 ** 2)), 2),
        "missing_total": int(missing.sum()),
        "missing_by_col": missing.to_dict(),
        "duplicate_rows": int(df.duplicated().sum()),
        "legitimate_count": int(fraud_counts.get(0, 0)),
        "fraud_count": int(fraud_counts.get(1, 0)),
        "fraud_pct": round(float(df[TARGET_COL].mean() * 100), 4),
    }


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """Handle missing values and exact duplicates without mutating the input DataFrame."""
    cleaned = df.copy()
    if cleaned.isna().any().any():
        cleaned = cleaned.dropna().reset_index(drop=True)
    dup_count = int(cleaned.duplicated().sum())
    if dup_count > 0:
        cleaned = cleaned.drop_duplicates().reset_index(drop=True)
    return cleaned


def engineer_features(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Engineer domain-specific fraud features and separate target from model inputs.

    Engineered features:
    - balance_change_orig: oldbalanceOrg - newbalanceOrig
    - balance_change_dest: newbalanceDest - oldbalanceDest
    - amount_to_balance_ratio: amount / (oldbalanceOrg + 1.0)
    - is_zero_balance_orig: 1 if newbalanceOrig == 0 else 0
    - type_* : fixed one-hot encoding of transaction type
    """
    y = df[TARGET_COL].astype("int8").copy()

    features = pd.DataFrame(index=df.index)
    for col in ("step", "amount", "oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest"):
        features[col] = df[col].astype("float32")

    features["balance_change_orig"] = (df["oldbalanceOrg"] - df["newbalanceOrig"]).astype("float32")
    features["balance_change_dest"] = (df["newbalanceDest"] - df["oldbalanceDest"]).astype("float32")
    features["amount_to_balance_ratio"] = (
        df["amount"] / (df["oldbalanceOrg"] + np.float32(1.0))
    ).astype("float32")
    features["is_zero_balance_orig"] = (df["newbalanceOrig"] == 0).astype("int8")

    # Deterministic one-hot encoding across fixed transaction categories
    type_series = pd.Categorical(df["type"], categories=TRANSACTION_TYPES)
    type_dummies = pd.get_dummies(type_series, prefix="type", dtype="int8")
    for col in type_dummies.columns:
        features[col] = type_dummies[col].to_numpy(dtype="int8")

    return features[list(ALL_FEATURE_COLS)], y


def validate_numeric_integrity(X: pd.DataFrame) -> dict[str, int]:
    """Check for NaN, +inf, and -inf values across all feature columns."""
    nan_count = int(X.isna().sum().sum())
    numeric_vals = X.select_dtypes(include=[np.number]).to_numpy()
    pos_inf_count = int(np.isposinf(numeric_vals).sum())
    neg_inf_count = int(np.isneginf(numeric_vals).sum())

    if nan_count > 0 or pos_inf_count > 0 or neg_inf_count > 0:
        raise ValueError(
            f"Numeric integrity check failed: NaN={nan_count}, +inf={pos_inf_count}, -inf={neg_inf_count}"
        )

    return {"nan_count": nan_count, "pos_inf_count": pos_inf_count, "neg_inf_count": neg_inf_count}


def split_and_scale(
    X: pd.DataFrame,
    y: pd.Series,
    test_size: float = 0.2,
    random_state: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series, StandardScaler]:
    """Stratified train/test split followed by train-only StandardScaler fitting."""
    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=test_size,
        random_state=random_state,
        stratify=y,
    )

    X_train = X_train.copy()
    X_test = X_test.copy()

    scaler = StandardScaler()
    cont_cols = list(CONTINUOUS_FEATURE_COLS)
    X_train[cont_cols] = scaler.fit_transform(X_train[cont_cols]).astype("float32")
    X_test[cont_cols] = scaler.transform(X_test[cont_cols]).astype("float32")

    return X_train, X_test, y_train, y_test, scaler


def save_processed_artifacts(
    output_dir: Path | str,
    X_train: pd.DataFrame,
    X_test: pd.DataFrame,
    y_train: pd.Series,
    y_test: pd.Series,
    scaler: StandardScaler,
    metadata: dict[str, Any],
) -> dict[str, Path]:
    """Persist processed train/test splits, fitted scaler, and metadata locally."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    paths = {
        "X_train": out / "X_train.joblib",
        "X_test": out / "X_test.joblib",
        "y_train": out / "y_train.joblib",
        "y_test": out / "y_test.joblib",
        "scaler": out / "scaler.joblib",
        "metadata": out / "preprocessing_metadata.json",
    }

    joblib.dump(X_train, paths["X_train"], compress=1)
    joblib.dump(X_test, paths["X_test"], compress=1)
    joblib.dump(y_train, paths["y_train"], compress=1)
    joblib.dump(y_test, paths["y_test"], compress=1)
    joblib.dump(scaler, paths["scaler"])

    with open(paths["metadata"], "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    return paths

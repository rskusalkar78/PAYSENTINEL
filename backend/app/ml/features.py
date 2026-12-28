"""Exact feature engineering reproducing the cyclical_time XGBoost contract.

Verified against ml/models/temporal_robustness/cyclical_time/metadata.json and
xgboost.joblib.feature_names_in_.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from backend.app.schemas.transaction import TransactionRequest

TRANSACTION_TYPES: tuple[str, ...] = (
    "CASH_IN",
    "CASH_OUT",
    "DEBIT",
    "PAYMENT",
    "TRANSFER",
)

EXACT_FEATURE_ORDER: tuple[str, ...] = (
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
)

SCALED_FEATURES: tuple[str, ...] = (
    "amount",
    "oldbalanceOrg",
    "amount_to_balance_ratio",
)


def logit(probs: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    """Numerically stable logit transform matching chronological_training.py."""
    clipped = np.clip(probs, eps, 1.0 - eps)
    return np.log(clipped / (1.0 - clipped))


def build_raw_feature_dataframe(transactions: list[TransactionRequest]) -> pd.DataFrame:
    """Build unscaled feature DataFrame in exact model column order."""
    rows = []
    for tx in transactions:
        hour = np.float32(tx.resolved_hour)
        angle = np.float32(2.0 * np.pi) * (hour / np.float32(24.0))
        amount = np.float32(tx.amount)
        old_bal = np.float32(tx.oldbalance_org)
        ratio = np.float32(amount / (old_bal + np.float32(1.0)))
        tx_type = tx.transaction_type.value

        row = {
            "hour_sin": np.float32(np.sin(angle)),
            "hour_cos": np.float32(np.cos(angle)),
            "amount": amount,
            "oldbalanceOrg": old_bal,
            "amount_to_balance_ratio": ratio,
            "type_CASH_IN": np.int8(1 if tx_type == "CASH_IN" else 0),
            "type_CASH_OUT": np.int8(1 if tx_type == "CASH_OUT" else 0),
            "type_DEBIT": np.int8(1 if tx_type == "DEBIT" else 0),
            "type_PAYMENT": np.int8(1 if tx_type == "PAYMENT" else 0),
            "type_TRANSFER": np.int8(1 if tx_type == "TRANSFER" else 0),
        }
        rows.append(row)

    df = pd.DataFrame(rows)
    return df[list(EXACT_FEATURE_ORDER)]


def scale_feature_dataframe(df_raw: pd.DataFrame, scaler: StandardScaler) -> pd.DataFrame:
    """Return a scaled copy applying the persisted StandardScaler only to SCALED_FEATURES."""
    df_scaled = df_raw.copy()
    scale_cols = list(SCALED_FEATURES)
    df_scaled[scale_cols] = scaler.transform(df_scaled[scale_cols]).astype(np.float32)
    return df_scaled[list(EXACT_FEATURE_ORDER)]

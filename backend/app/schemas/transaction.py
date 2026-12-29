"""Pydantic v2 schemas for PaySentinel fraud prediction API."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TransactionType(str, Enum):
    """Supported PaySim transaction channels matching the trained model's one-hot contract."""

    CASH_IN = "CASH_IN"
    CASH_OUT = "CASH_OUT"
    DEBIT = "DEBIT"
    PAYMENT = "PAYMENT"
    TRANSFER = "TRANSFER"


class RiskClassification(str, Enum):
    """Risk decision derived from comparing calibrated_risk_score against threshold."""

    LOW_RISK = "LOW_RISK"
    HIGH_RISK = "HIGH_RISK"


class TransactionRequest(BaseModel):
    """Validated input schema for a single pre-transaction fraud scoring request.

    Provide either `hour` (0-23) or PaySim `step` (>= 1). If both are provided, `hour` takes
    precedence. Note: `oldbalanceDest` and post-transaction balances are intentionally excluded
    from this 10-feature external-payment-compatible contract.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "transaction_type": "TRANSFER",
                "amount": 250000.0,
                "oldbalance_org": 250000.0,
                "hour": 14,
            }
        },
    )

    transaction_type: TransactionType = Field(..., description="Payment transaction type.")
    amount: float = Field(..., gt=0, description="Transaction amount (must be strictly positive).")
    oldbalance_org: float = Field(
        ..., ge=0, description="Origin account balance prior to transaction authorization."
    )
    hour: int | None = Field(
        default=None,
        ge=0,
        le=23,
        description="Hour of day (0-23) used to compute cyclical hour_sin / hour_cos features.",
    )
    step: int | None = Field(
        default=None,
        ge=1,
        description="Optional PaySim hourly step (>= 1). Converted via step % 24 if hour is omitted.",
    )

    @model_validator(mode="after")
    def validate_time_input(self) -> "TransactionRequest":
        if self.hour is None and self.step is None:
            raise ValueError("Either 'hour' (0-23) or 'step' (>= 1) must be provided.")
        return self

    @property
    def resolved_hour(self) -> int:
        if self.hour is not None:
            return self.hour % 24
        assert self.step is not None
        return self.step % 24


class FeatureContribution(BaseModel):
    """Single feature attribution from SHAP TreeExplainer (positive class isFraud = 1 log-odds)."""

    feature: str
    shap_value: float = Field(..., description="Additive contribution in log-odds space.")
    feature_value: float = Field(..., description="Unscaled feature value fed into model pipeline.")


class PredictionExplanation(BaseModel):
    """Optional local SHAP explanation for a single transaction prediction."""

    base_value_log_odds: float
    shap_sum_log_odds: float
    final_margin_log_odds: float
    contributions: list[FeatureContribution]
    note: str = (
        "SHAP values explain model attribution in raw XGBoost log-odds space (isFraud = 1), "
        "not causation."
    )


class PredictionResponse(BaseModel):
    """Response schema for a single fraud risk prediction."""

    raw_score: float = Field(..., ge=0.0, le=1.0, description="Raw XGBoost score (class-weighted).")
    calibrated_risk_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Platt-calibrated risk score. Not a guaranteed real-world probability of fraud.",
    )
    risk_classification: RiskClassification
    is_flagged: bool
    threshold_used: float
    model_version: str
    calibration_method: str = "platt"
    disclaimer: str = (
        "Model score from a research prototype trained on synthetic PaySim data. "
        "Do not treat as a guaranteed probability of fraud or production decision."
    )
    explanation: PredictionExplanation | None = None
    transaction_id: int | None = None
    persisted: bool = False


class BatchPredictionRequest(BaseModel):
    """Validated input schema for batch transaction scoring."""

    transactions: list[TransactionRequest] = Field(..., min_length=1)


class BatchFailureDetail(BaseModel):
    """Reports an individual record failure during batch persistence without blocking the batch."""

    index: int
    reason: str


class BatchPredictionResponse(BaseModel):
    """Response schema for batch transaction scoring."""

    count: int
    flagged_count: int
    persisted_count: int = 0
    persistence_failures: list[BatchFailureDetail] = Field(default_factory=list)
    threshold_used: float
    model_version: str
    calibration_method: str = "platt"
    predictions: list[PredictionResponse]


class HealthResponse(BaseModel):
    """Service liveness and model/database readiness status."""

    status: str
    app_name: str
    app_version: str
    model_loaded: bool
    database_connected: bool = False
    model_version: str
    environment: str


class TransactionRecordResponse(BaseModel):
    """Persisted transaction record returned by GET /api/v1/transactions."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    transaction_type: str
    amount: float
    oldbalance_org: float
    transaction_hour: int
    calibrated_risk_score: float
    raw_model_score: float
    prediction_classification: str
    threshold_used: float
    model_version: str
    source: str
    created_at: datetime


class PaginatedTransactionsResponse(BaseModel):
    items: list[TransactionRecordResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class FraudAlertResponse(BaseModel):
    """Persisted fraud alert returned by GET /api/v1/alerts."""

    model_config = ConfigDict(from_attributes=True)

    alert_id: int
    transaction_id: int
    risk_score: float
    alert_status: str
    created_at: datetime


class PaginatedAlertsResponse(BaseModel):
    items: list[FraudAlertResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class DashboardStatsResponse(BaseModel):
    """Aggregate KPIs computed directly from persisted database records."""

    total_transactions: int
    high_risk_count: int
    low_risk_count: int
    flagged_rate_pct: float
    open_alerts: int
    average_risk_score: float
    transactions_by_type: dict[str, int]


class ModelInfoResponse(BaseModel):
    """Read-only metadata describing the active model and exact feature contract."""

    model_version: str
    variant: str
    model_type: str
    feature_count: int
    features: list[str]
    scaled_features: list[str]
    supported_transaction_types: list[str]
    calibration_method: str
    risk_threshold: float
    raw_threshold_reference: float | None = None
    model_size_mb: float | None = None
    shap_enabled: bool
    excluded_features_note: str
    research_disclaimer: str
    metrics_summary: dict[str, Any]

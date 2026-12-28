"""Version 1 API endpoints for PaySentinel fraud scoring."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.app.api.dependencies import get_prediction_service
from backend.app.core.config import Settings, get_settings
from backend.app.schemas.transaction import (
    BatchPredictionRequest,
    BatchPredictionResponse,
    ModelInfoResponse,
    PredictionResponse,
    TransactionRequest,
)
from backend.app.services.prediction_service import PredictionService

router = APIRouter(prefix="/api/v1", tags=["Fraud Detection v1"])


@router.get(
    "/model/info",
    response_model=ModelInfoResponse,
    summary="Get active model metadata and feature contract",
)
def get_model_info(
    service: PredictionService = Depends(get_prediction_service),
) -> ModelInfoResponse:
    """Return read-only metadata for the loaded cyclical_time XGBoost + Platt model."""
    return service.get_model_info()


@router.post(
    "/predict",
    response_model=PredictionResponse,
    summary="Score a single pre-transaction payment",
)
def predict_transaction(
    transaction: TransactionRequest,
    include_explanation: bool = Query(
        default=False,
        description="If true, compute local SHAP TreeExplainer log-odds attributions.",
    ),
    service: PredictionService = Depends(get_prediction_service),
) -> PredictionResponse:
    """Validate input, engineer the exact 10 features, scale, predict, and Platt-calibrate."""
    return service.predict_single(transaction, include_explanation=include_explanation)


@router.post(
    "/predict/batch",
    response_model=BatchPredictionResponse,
    summary="Score a batch of pre-transaction payments",
)
def predict_batch(
    payload: BatchPredictionRequest,
    service: PredictionService = Depends(get_prediction_service),
    settings: Settings = Depends(get_settings),
) -> BatchPredictionResponse:
    """Score multiple transactions in a single vectorized XGBoost call."""
    if len(payload.transactions) > settings.max_batch_size:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Batch size exceeds maximum limit of {settings.max_batch_size} transactions.",
        )
    return service.predict_batch(payload.transactions)

"""Version 1 API endpoints for PaySentinel fraud scoring and persistence."""

from __future__ import annotations

import logging
import math
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_db, get_optional_db, get_prediction_service, require_roles
from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import DatabaseUnavailableError, RecordNotFoundError
from backend.app.models.user import User
from backend.app.repositories.transaction_repository import TransactionRepository
from backend.app.schemas.auth import UserRole
from backend.app.schemas.transaction import (
    BatchFailureDetail,
    BatchPredictionRequest,
    BatchPredictionResponse,
    DashboardStatsResponse,
    FraudAlertResponse,
    ModelInfoResponse,
    PaginatedAlertsResponse,
    PaginatedTransactionsResponse,
    PredictionResponse,
    TransactionRecordResponse,
    TransactionRequest,
    TransactionType,
)
from backend.app.services.prediction_service import PredictionService

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/api/v1",
    tags=["Fraud Detection v1"],
    dependencies=[Depends(require_roles(UserRole.FRAUD_ANALYST, UserRole.ADMIN))],
)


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
    summary="Score a single pre-transaction payment and persist to PostgreSQL",
)
def predict_transaction(
    transaction: TransactionRequest,
    include_explanation: bool = Query(
        default=False,
        description="If true, compute local SHAP TreeExplainer log-odds attributions.",
    ),
    service: PredictionService = Depends(get_prediction_service),
    db: Session | None = Depends(get_optional_db),
) -> PredictionResponse:
    """Validate input, score transaction, calibrate, and persist record (+ alert if flagged)."""
    response = service.predict_single(transaction, include_explanation=include_explanation)

    if db is not None:
        try:
            repo = TransactionRepository(db)
            tx = repo.save_prediction(transaction, response)
            response.transaction_id = tx.id
            response.persisted = True
        except SQLAlchemyError as exc:
            db.rollback()
            logger.warning("Failed to persist single prediction: %s", exc)
            response.persisted = False

    return response


@router.post(
    "/predict/batch",
    response_model=BatchPredictionResponse,
    summary="Score a batch of pre-transaction payments with partial-failure persistence",
)
def predict_batch(
    payload: BatchPredictionRequest,
    service: PredictionService = Depends(get_prediction_service),
    settings: Settings = Depends(get_settings),
    db: Session | None = Depends(get_optional_db),
) -> BatchPredictionResponse:
    """Score multiple transactions and persist each record independently without blocking batch."""
    if len(payload.transactions) > settings.max_batch_size:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Batch size exceeds maximum limit of {settings.max_batch_size} transactions.",
        )

    batch_resp = service.predict_batch(payload.transactions)
    persisted_count = 0
    failures: list[BatchFailureDetail] = []

    if db is not None:
        repo = TransactionRepository(db)
        for idx, (req_tx, pred_tx) in enumerate(zip(payload.transactions, batch_resp.predictions)):
            try:
                tx_row = repo.save_prediction(req_tx, pred_tx)
                pred_tx.transaction_id = tx_row.id
                pred_tx.persisted = True
                persisted_count += 1
            except Exception as exc:
                db.rollback()
                logger.warning("Batch persistence failure at index %d: %s", idx, exc)
                failures.append(BatchFailureDetail(index=idx, reason=str(exc)))
                pred_tx.persisted = False

    batch_resp.persisted_count = persisted_count
    batch_resp.persistence_failures = failures
    return batch_resp


@router.get(
    "/transactions",
    response_model=PaginatedTransactionsResponse,
    summary="List persisted transactions with filtering and pagination",
)
def list_transactions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    transaction_type: TransactionType | None = Query(default=None),
    classification: str | None = Query(default=None, pattern="^(LOW_RISK|HIGH_RISK)$"),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
) -> PaginatedTransactionsResponse:
    try:
        repo = TransactionRepository(db)
        items, total = repo.list_transactions(
            page=page,
            page_size=page_size,
            transaction_type=transaction_type.value if transaction_type else None,
            classification=classification,
            start_date=start_date,
            end_date=end_date,
        )
    except SQLAlchemyError as exc:
        logger.exception("Database query failed in list_transactions.")
        raise DatabaseUnavailableError(f"Database error while fetching transactions: {exc}") from exc

    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return PaginatedTransactionsResponse(
        items=[TransactionRecordResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/transactions/{transaction_id}",
    response_model=TransactionRecordResponse,
    summary="Fetch a single persisted transaction by ID",
)
def get_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
) -> TransactionRecordResponse:
    try:
        repo = TransactionRepository(db)
        tx = repo.get_by_id(transaction_id)
    except SQLAlchemyError as exc:
        logger.exception("Database query failed in get_transaction.")
        raise DatabaseUnavailableError(f"Database error while fetching transaction: {exc}") from exc

    if tx is None:
        raise RecordNotFoundError(f"Transaction {transaction_id} not found.")
    return TransactionRecordResponse.model_validate(tx)


@router.get(
    "/alerts",
    response_model=PaginatedAlertsResponse,
    summary="List persisted fraud alerts with pagination and filtering",
)
def list_alerts(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    alert_status: str | None = Query(default=None),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
) -> PaginatedAlertsResponse:
    try:
        repo = TransactionRepository(db)
        items, total = repo.list_alerts(
            page=page,
            page_size=page_size,
            alert_status=alert_status,
            start_date=start_date,
            end_date=end_date,
        )
    except SQLAlchemyError as exc:
        logger.exception("Database query failed in list_alerts.")
        raise DatabaseUnavailableError(f"Database error while fetching alerts: {exc}") from exc

    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return PaginatedAlertsResponse(
        items=[FraudAlertResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/dashboard/stats",
    response_model=DashboardStatsResponse,
    summary="Get aggregate dashboard KPIs computed from PostgreSQL records",
)
def get_dashboard_stats(
    db: Session = Depends(get_db),
) -> DashboardStatsResponse:
    try:
        repo = TransactionRepository(db)
        stats = repo.get_dashboard_stats()
    except SQLAlchemyError as exc:
        logger.exception("Database query failed in get_dashboard_stats.")
        raise DatabaseUnavailableError(f"Database error while fetching dashboard stats: {exc}") from exc

    return DashboardStatsResponse(**stats)

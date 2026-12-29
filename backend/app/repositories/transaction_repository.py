"""Repository layer for persistent transactions, fraud alerts, and dashboard stats."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models.transaction import FraudAlert, Transaction
from backend.app.schemas.transaction import PredictionResponse, TransactionRequest


class TransactionRepository:
    """Encapsulates all SQLAlchemy CRUD, filtering, pagination, and aggregation queries."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def save_prediction(
        self,
        request: TransactionRequest,
        response: PredictionResponse,
        source: str = "LIVE_API",
    ) -> Transaction:
        """Persist a scored transaction and, if flagged, a linked FraudAlert atomically."""
        tx = Transaction(
            transaction_type=request.transaction_type.value,
            amount=Decimal(str(round(request.amount, 2))),
            oldbalance_org=Decimal(str(round(request.oldbalance_org, 2))),
            transaction_hour=request.resolved_hour,
            calibrated_risk_score=response.calibrated_risk_score,
            raw_model_score=response.raw_score,
            prediction_classification=response.risk_classification.value,
            threshold_used=response.threshold_used,
            model_version=response.model_version,
            source=source,
        )
        self.db.add(tx)
        self.db.flush()  # Populate tx.id for FK linkage

        if response.is_flagged:
            alert = FraudAlert(
                transaction_id=tx.id,
                risk_score=response.calibrated_risk_score,
                alert_status="OPEN",
            )
            self.db.add(alert)

        self.db.commit()
        self.db.refresh(tx)
        return tx

    def get_by_id(self, transaction_id: int) -> Transaction | None:
        return self.db.get(Transaction, transaction_id)

    def list_transactions(
        self,
        page: int = 1,
        page_size: int = 20,
        transaction_type: str | None = None,
        classification: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> tuple[list[Transaction], int]:
        """Return paginated transactions and total matching count."""
        filters = []
        if transaction_type:
            filters.append(Transaction.transaction_type == transaction_type)
        if classification:
            filters.append(Transaction.prediction_classification == classification)
        if start_date:
            filters.append(Transaction.created_at >= start_date)
        if end_date:
            filters.append(Transaction.created_at <= end_date)

        count_stmt = select(func.count(Transaction.id)).where(*filters)
        total = int(self.db.execute(count_stmt).scalar_one())

        offset = (page - 1) * page_size
        stmt = (
            select(Transaction)
            .where(*filters)
            .order_by(Transaction.created_at.desc(), Transaction.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = list(self.db.execute(stmt).scalars().all())
        return items, total

    def list_alerts(
        self,
        page: int = 1,
        page_size: int = 20,
        alert_status: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> tuple[list[FraudAlert], int]:
        """Return paginated fraud alerts and total matching count."""
        filters = []
        if alert_status:
            filters.append(FraudAlert.alert_status == alert_status)
        if start_date:
            filters.append(FraudAlert.created_at >= start_date)
        if end_date:
            filters.append(FraudAlert.created_at <= end_date)

        total = int(self.db.execute(select(func.count(FraudAlert.alert_id)).where(*filters)).scalar_one())
        offset = (page - 1) * page_size
        stmt = (
            select(FraudAlert)
            .where(*filters)
            .order_by(FraudAlert.created_at.desc(), FraudAlert.alert_id.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = list(self.db.execute(stmt).scalars().all())
        return items, total

    def get_dashboard_stats(self) -> dict[str, Any]:
        """Compute aggregate KPIs directly from persisted database records."""
        total_tx = int(self.db.execute(select(func.count(Transaction.id))).scalar_one())
        high_risk = int(
            self.db.execute(
                select(func.count(Transaction.id)).where(
                    Transaction.prediction_classification == "HIGH_RISK"
                )
            ).scalar_one()
        )
        open_alerts = int(
            self.db.execute(
                select(func.count(FraudAlert.alert_id)).where(FraudAlert.alert_status == "OPEN")
            ).scalar_one()
        )
        avg_risk_raw = self.db.execute(select(func.avg(Transaction.calibrated_risk_score))).scalar_one()
        avg_risk = float(avg_risk_raw) if avg_risk_raw is not None else 0.0

        type_rows = self.db.execute(
            select(Transaction.transaction_type, func.count(Transaction.id))
            .group_by(Transaction.transaction_type)
        ).all()
        by_type = {str(t): int(c) for t, c in type_rows}

        return {
            "total_transactions": total_tx,
            "high_risk_count": high_risk,
            "low_risk_count": max(0, total_tx - high_risk),
            "flagged_rate_pct": round((high_risk / total_tx * 100.0) if total_tx else 0.0, 2),
            "open_alerts": open_alerts,
            "average_risk_score": round(avg_risk, 4),
            "transactions_by_type": by_type,
        }

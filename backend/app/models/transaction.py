"""SQLAlchemy 2.0 ORM models for PaySentinel transactions and fraud alerts."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Transaction(Base):
    """Persistent record of a scored pre-transaction payment.

    Intentionally avoids storing unnecessary sensitive PII (no account numbers, names, emails).
    """

    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_transactions_amount_positive"),
        CheckConstraint("oldbalance_org >= 0", name="ck_transactions_oldbalance_nonneg"),
        CheckConstraint("transaction_hour >= 0 AND transaction_hour <= 23", name="ck_transactions_hour_range"),
        CheckConstraint(
            "calibrated_risk_score >= 0.0 AND calibrated_risk_score <= 1.0",
            name="ck_transactions_cal_score_range",
        ),
        CheckConstraint(
            "raw_model_score >= 0.0 AND raw_model_score <= 1.0",
            name="ck_transactions_raw_score_range",
        ),
        Index("ix_transactions_type_created", "transaction_type", "created_at"),
        Index("ix_transactions_class_created", "prediction_classification", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    oldbalance_org: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    transaction_hour: Mapped[int] = mapped_column(Integer, nullable=False)

    calibrated_risk_score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    raw_model_score: Mapped[float] = mapped_column(Float, nullable=False)
    prediction_classification: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    threshold_used: Mapped[float] = mapped_column(Float, nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="LIVE_API")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, index=True
    )

    alerts: Mapped[list["FraudAlert"]] = relationship(
        back_populates="transaction",
        cascade="all, delete-orphan",
    )


class FraudAlert(Base):
    """Alert generated whenever a scored transaction is classified as HIGH_RISK."""

    __tablename__ = "fraud_alerts"
    __table_args__ = (
        CheckConstraint("risk_score >= 0.0 AND risk_score <= 1.0", name="ck_alerts_risk_score_range"),
        Index("ix_fraud_alerts_status_created", "alert_status", "created_at"),
    )

    alert_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("transactions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    alert_status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, index=True
    )

    transaction: Mapped["Transaction"] = relationship(back_populates="alerts")

"""Initial PostgreSQL schema for transactions and fraud_alerts.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-29
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "transactions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("transaction_type", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("oldbalance_org", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("transaction_hour", sa.Integer(), nullable=False),
        sa.Column("calibrated_risk_score", sa.Float(), nullable=False),
        sa.Column("raw_model_score", sa.Float(), nullable=False),
        sa.Column("prediction_classification", sa.String(length=20), nullable=False),
        sa.Column("threshold_used", sa.Float(), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False, server_default="LIVE_API"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_transactions_amount_positive"),
        sa.CheckConstraint("oldbalance_org >= 0", name="ck_transactions_oldbalance_nonneg"),
        sa.CheckConstraint("transaction_hour >= 0 AND transaction_hour <= 23", name="ck_transactions_hour_range"),
        sa.CheckConstraint(
            "calibrated_risk_score >= 0.0 AND calibrated_risk_score <= 1.0",
            name="ck_transactions_cal_score_range",
        ),
        sa.CheckConstraint(
            "raw_model_score >= 0.0 AND raw_model_score <= 1.0",
            name="ck_transactions_raw_score_range",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_transactions_transaction_type", "transactions", ["transaction_type"])
    op.create_index("ix_transactions_calibrated_risk_score", "transactions", ["calibrated_risk_score"])
    op.create_index("ix_transactions_prediction_classification", "transactions", ["prediction_classification"])
    op.create_index("ix_transactions_model_version", "transactions", ["model_version"])
    op.create_index("ix_transactions_created_at", "transactions", ["created_at"])
    op.create_index("ix_transactions_type_created", "transactions", ["transaction_type", "created_at"])
    op.create_index("ix_transactions_class_created", "transactions", ["prediction_classification", "created_at"])

    op.create_table(
        "fraud_alerts",
        sa.Column("alert_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("transaction_id", sa.Integer(), nullable=False),
        sa.Column("risk_score", sa.Float(), nullable=False),
        sa.Column("alert_status", sa.String(length=20), nullable=False, server_default="OPEN"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("risk_score >= 0.0 AND risk_score <= 1.0", name="ck_alerts_risk_score_range"),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("alert_id"),
    )
    op.create_index("ix_fraud_alerts_transaction_id", "fraud_alerts", ["transaction_id"])
    op.create_index("ix_fraud_alerts_alert_status", "fraud_alerts", ["alert_status"])
    op.create_index("ix_fraud_alerts_created_at", "fraud_alerts", ["created_at"])
    op.create_index("ix_fraud_alerts_status_created", "fraud_alerts", ["alert_status", "created_at"])


def downgrade() -> None:
    op.drop_table("fraud_alerts")
    op.drop_table("transactions")

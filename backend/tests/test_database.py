"""Isolated database & persistence tests for PaySentinel Phase 6.

Uses an in-memory SQLite engine with StaticPool to test SQLAlchemy ORM models,
constraints, repository CRUD, pagination, filtering, alerts, dashboard stats,
missing-DB 503 behavior, and batch partial-failure handling without requiring
production credentials or modifying real databases.
"""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import patch

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.dependencies import get_current_user, get_db, get_optional_db
from backend.app.core.config import get_settings
from backend.app.database.session import Base
from backend.app.main import create_app
from backend.app.ml.features import EXACT_FEATURE_ORDER, SCALED_FEATURES
from backend.app.ml.model_loader import FraudModelBundle
from backend.app.models.transaction import FraudAlert, Transaction
from backend.app.models.user import User
from backend.app.repositories.transaction_repository import TransactionRepository
from backend.app.services.prediction_service import PredictionService


class MockScaler:
    feature_names_in_ = np.array(SCALED_FEATURES)

    def transform(self, X):  # type: ignore[no-untyped-def]
        return np.asarray(X, dtype=np.float32) * 0.001


class MockModel:
    feature_names_in_ = np.array(EXACT_FEATURE_ORDER)

    def __init__(self, scores: list[float]) -> None:
        self.scores = scores

    def predict_proba(self, X):  # type: ignore[no-untyped-def]
        pos = np.array([self.scores[i % len(self.scores)] for i in range(len(X))], dtype=np.float64)
        return np.column_stack([1.0 - pos, pos])


class MockPlatt:
    def predict_proba(self, X_logit):  # type: ignore[no-untyped-def]
        # Identity-like monotonic curve: high score stays >= 0.9, low stays <= 0.05
        pos = 1.0 / (1.0 + np.exp(-0.8 * X_logit.reshape(-1)))
        return np.column_stack([1.0 - pos, pos])


@pytest.fixture()
def test_session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    yield factory
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _make_client_with_db(factory, scores: list[float] | None = None) -> TestClient:
    app = create_app(load_models=False)
    settings = get_settings()
    bundle = FraudModelBundle(
        model=MockModel(scores=scores or [0.99, 0.001]),
        scaler=MockScaler(),
        calibrator=MockPlatt(),
        metadata={"variant": "cyclical_time", "feature_count": 10, "features": list(EXACT_FEATURE_ORDER)},
        model_version=settings.model_version,
    )
    app.state.prediction_service = PredictionService(bundle=bundle, settings=settings)

    def _override_db() -> Generator[Session, None, None]:
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_optional_db] = _override_db
    app.dependency_overrides[get_current_user] = lambda: User(
        id=1,
        email="analyst@test.local",
        full_name="Test Analyst",
        hashed_password="not-used-in-mock",
        role="FRAUD_ANALYST",
        is_active=True,
    )
    return TestClient(app)


def test_persist_single_prediction_and_alert(test_session_factory) -> None:
    client = _make_client_with_db(test_session_factory, scores=[0.99])

    resp = client.post(
        "/api/v1/predict",
        json={"transaction_type": "TRANSFER", "amount": 250000.0, "oldbalance_org": 250000.0, "hour": 14},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["persisted"] is True
    assert body["is_flagged"] is True
    assert isinstance(body["transaction_id"], int)

    # Verify transaction lookup
    tx_resp = client.get(f"/api/v1/transactions/{body['transaction_id']}")
    assert tx_resp.status_code == 200
    assert tx_resp.json()["transaction_type"] == "TRANSFER"

    # Verify linked fraud alert created
    alert_resp = client.get("/api/v1/alerts")
    assert alert_resp.status_code == 200
    alerts = alert_resp.json()
    assert alerts["total"] == 1
    assert alerts["items"][0]["transaction_id"] == body["transaction_id"]
    assert alerts["items"][0]["alert_status"] == "OPEN"


def test_transaction_pagination_and_filters(test_session_factory) -> None:
    client = _make_client_with_db(test_session_factory, scores=[0.99, 0.001, 0.99])

    payload = {
        "transactions": [
            {"transaction_type": "TRANSFER", "amount": 10000.0, "oldbalance_org": 10000.0, "hour": 2},
            {"transaction_type": "PAYMENT", "amount": 50.0, "oldbalance_org": 1000.0, "hour": 12},
            {"transaction_type": "CASH_OUT", "amount": 20000.0, "oldbalance_org": 20000.0, "hour": 4},
        ]
    }
    batch_resp = client.post("/api/v1/predict/batch", json=payload)
    assert batch_resp.status_code == 200
    data = batch_resp.json()
    assert data["count"] == 3
    assert data["persisted_count"] == 3
    assert data["flagged_count"] == 2
    assert data["persistence_failures"] == []

    # Pagination
    page_resp = client.get("/api/v1/transactions?page=1&page_size=2")
    assert page_resp.status_code == 200
    assert page_resp.json()["total"] == 3
    assert len(page_resp.json()["items"]) == 2
    assert page_resp.json()["total_pages"] == 2

    # Filter by type
    type_resp = client.get("/api/v1/transactions?transaction_type=PAYMENT")
    assert type_resp.status_code == 200
    assert type_resp.json()["total"] == 1

    # Filter by classification
    cls_resp = client.get("/api/v1/transactions?classification=HIGH_RISK")
    assert cls_resp.status_code == 200
    assert cls_resp.json()["total"] == 2

    # Dashboard stats
    stats_resp = client.get("/api/v1/dashboard/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["total_transactions"] == 3
    assert stats["high_risk_count"] == 2
    assert stats["low_risk_count"] == 1
    assert stats["open_alerts"] == 2


def test_transaction_not_found_returns_404(test_session_factory) -> None:
    client = _make_client_with_db(test_session_factory)
    resp = client.get("/api/v1/transactions/99999")
    assert resp.status_code == 404
    assert resp.json()["error_code"] == "RECORD_NOT_FOUND"


def test_missing_database_returns_503() -> None:
    app = create_app(load_models=False)
    app.dependency_overrides[get_current_user] = lambda: User(
        id=1,
        email="analyst@test.local",
        full_name="Test Analyst",
        hashed_password="not-used-in-mock",
        role="FRAUD_ANALYST",
        is_active=True,
    )
    client = TestClient(app)
    resp = client.get("/api/v1/transactions")
    assert resp.status_code == 503
    assert resp.json()["error_code"] == "DATABASE_UNAVAILABLE"


def test_batch_partial_persistence_failure(test_session_factory) -> None:
    client = _make_client_with_db(test_session_factory, scores=[0.99, 0.001])

    orig_save = TransactionRepository.save_prediction
    call_counter = {"n": 0}

    def flaky_save(self, request, response, source="LIVE_API"):  # type: ignore[no-untyped-def]
        call_counter["n"] += 1
        if call_counter["n"] == 2:
            raise RuntimeError("Simulated single-record write failure")
        return orig_save(self, request, response, source=source)

    with patch.object(TransactionRepository, "save_prediction", flaky_save):
        resp = client.post(
            "/api/v1/predict/batch",
            json={
                "transactions": [
                    {"transaction_type": "TRANSFER", "amount": 500.0, "oldbalance_org": 500.0, "hour": 1},
                    {"transaction_type": "PAYMENT", "amount": 10.0, "oldbalance_org": 100.0, "hour": 12},
                ]
            },
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 2
    assert body["persisted_count"] == 1
    assert len(body["persistence_failures"]) == 1
    assert body["persistence_failures"][0]["index"] == 1
    assert body["predictions"][0]["persisted"] is True
    assert body["predictions"][1]["persisted"] is False

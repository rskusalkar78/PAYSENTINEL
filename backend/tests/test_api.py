"""Pytest suite for PaySentinel FastAPI backend (mocked unit tests + real artifact contract test)."""

from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_current_user
from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import FeatureContractError
from backend.app.main import create_app
from backend.app.models.user import User
from backend.app.ml.features import (
    EXACT_FEATURE_ORDER,
    SCALED_FEATURES,
    build_raw_feature_dataframe,
    logit,
    scale_feature_dataframe,
)
from backend.app.ml.model_loader import (
    FraudModelBundle,
    load_model_bundle,
    verify_feature_contract,
)
from backend.app.schemas.transaction import TransactionRequest, TransactionType
from backend.app.services.prediction_service import PredictionService


class MockScaler:
    feature_names_in_ = np.array(SCALED_FEATURES)

    def transform(self, X):  # type: ignore[no-untyped-def]
        return np.asarray(X, dtype=np.float32) * 0.001


class MockXGBModel:
    feature_names_in_ = np.array(EXACT_FEATURE_ORDER)

    def __init__(self, scores: list[float] | None = None) -> None:
        self.scores = scores or [0.99]

    def predict_proba(self, X):  # type: ignore[no-untyped-def]
        n = len(X)
        pos = np.array([self.scores[i % len(self.scores)] for i in range(n)], dtype=np.float64)
        return np.column_stack([1.0 - pos, pos])


class MockPlattCalibrator:
    def predict_proba(self, X_logit):  # type: ignore[no-untyped-def]
        # Deterministic monotonic mapping from logit to calibrated score
        pos = 1.0 / (1.0 + np.exp(-0.5 * X_logit.reshape(-1)))
        return np.column_stack([1.0 - pos, pos])


def _make_mock_client(scores: list[float] | None = None) -> TestClient:
    app = create_app(load_models=False)
    settings = get_settings()
    bundle = FraudModelBundle(
        model=MockXGBModel(scores=scores),
        scaler=MockScaler(),
        calibrator=MockPlattCalibrator(),
        metadata={
            "variant": "cyclical_time",
            "feature_count": 10,
            "features": list(EXACT_FEATURE_ORDER),
            "raw_f1_opt_threshold_val_thresh": 0.998426,
            "model_size_mb": 0.2193,
            "calibration_val_thresh": {"platt": {"brier_score": 0.000189}},
            "dev_bench_metrics_cal_f1_opt": {"f1": 0.8665},
        },
        model_version=settings.model_version,
    )
    app.state.prediction_service = PredictionService(bundle=bundle, settings=settings)
    app.dependency_overrides[get_current_user] = lambda: User(
        id=1,
        email="analyst@test.local",
        full_name="Test Analyst",
        hashed_password="not-used-in-mock",
        role="FRAUD_ANALYST",
        is_active=True,
    )
    return TestClient(app)


def test_health_endpoint_ok() -> None:
    client = _make_mock_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["model_loaded"] is True


def test_model_info_contract() -> None:
    client = _make_mock_client()
    resp = client.get("/api/v1/model/info")
    assert resp.status_code == 200
    data = resp.json()
    assert data["feature_count"] == 10
    assert data["features"] == list(EXACT_FEATURE_ORDER)
    assert data["scaled_features"] == list(SCALED_FEATURES)
    assert data["calibration_method"] == "platt"
    assert data["risk_threshold"] == pytest.approx(0.439306)


def test_valid_single_prediction_and_calibration() -> None:
    client = _make_mock_client(scores=[0.99])
    payload = {
        "transaction_type": "TRANSFER",
        "amount": 250000.0,
        "oldbalance_org": 250000.0,
        "hour": 14,
    }
    resp = client.post("/api/v1/predict", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["raw_score"] == pytest.approx(0.99)
    # Mock Platt maps logit(0.99) -> sigmoid(0.5 * logit(0.99)) ~ 0.9087
    expected_cal = float(1.0 / (1.0 + np.exp(-0.5 * logit(np.array([0.99]))[0])))
    assert data["calibrated_risk_score"] == pytest.approx(expected_cal, abs=1e-5)
    assert data["is_flagged"] is True
    assert data["risk_classification"] == "HIGH_RISK"
    assert data["calibration_method"] == "platt"


def test_low_risk_prediction() -> None:
    client = _make_mock_client(scores=[0.001])
    payload = {
        "transaction_type": "PAYMENT",
        "amount": 120.5,
        "oldbalance_org": 5000.0,
        "step": 48,
    }
    resp = client.post("/api/v1/predict", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_flagged"] is False
    assert data["risk_classification"] == "LOW_RISK"


@pytest.mark.parametrize(
    "bad_payload",
    [
        # Missing time field (neither hour nor step)
        {"transaction_type": "TRANSFER", "amount": 100.0, "oldbalance_org": 100.0},
        # Missing required amount
        {"transaction_type": "TRANSFER", "oldbalance_org": 100.0, "hour": 10},
        # Negative amount
        {"transaction_type": "TRANSFER", "amount": -50.0, "oldbalance_org": 100.0, "hour": 10},
        # Zero amount
        {"transaction_type": "TRANSFER", "amount": 0.0, "oldbalance_org": 100.0, "hour": 10},
        # Negative balance
        {"transaction_type": "CASH_OUT", "amount": 50.0, "oldbalance_org": -10.0, "hour": 10},
        # Unsupported transaction type
        {"transaction_type": "WIRE", "amount": 50.0, "oldbalance_org": 100.0, "hour": 10},
        # Hour out of range
        {"transaction_type": "PAYMENT", "amount": 50.0, "oldbalance_org": 100.0, "hour": 24},
        # Unexpected extra field
        {"transaction_type": "PAYMENT", "amount": 50.0, "oldbalance_org": 100.0, "hour": 5, "oldbalance_dest": 0.0},
    ],
)
def test_invalid_transaction_inputs(bad_payload: dict) -> None:
    client = _make_mock_client()
    resp = client.post("/api/v1/predict", json=bad_payload)
    assert resp.status_code == 422


def test_batch_prediction() -> None:
    client = _make_mock_client(scores=[0.99, 0.001])
    payload = {
        "transactions": [
            {"transaction_type": "TRANSFER", "amount": 500000.0, "oldbalance_org": 500000.0, "hour": 3},
            {"transaction_type": "PAYMENT", "amount": 25.0, "oldbalance_org": 2000.0, "hour": 12},
        ]
    }
    resp = client.post("/api/v1/predict/batch", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 2
    assert data["flagged_count"] == 1
    assert data["predictions"][0]["is_flagged"] is True
    assert data["predictions"][1]["is_flagged"] is False


def test_feature_ordering_and_scaling() -> None:
    tx = TransactionRequest(
        transaction_type=TransactionType.CASH_OUT,
        amount=100.0,
        oldbalance_org=199.0,
        hour=6,
    )
    df_raw = build_raw_feature_dataframe([tx])
    assert tuple(df_raw.columns) == EXACT_FEATURE_ORDER
    assert df_raw["hour_sin"].iloc[0] == pytest.approx(1.0, abs=1e-5)
    assert df_raw["hour_cos"].iloc[0] == pytest.approx(0.0, abs=1e-5)
    assert df_raw["amount_to_balance_ratio"].iloc[0] == pytest.approx(100.0 / 200.0, abs=1e-5)
    assert int(df_raw["type_CASH_OUT"].iloc[0]) == 1
    assert int(df_raw["type_TRANSFER"].iloc[0]) == 0

    df_scaled = scale_feature_dataframe(df_raw, MockScaler())
    assert tuple(df_scaled.columns) == EXACT_FEATURE_ORDER
    assert df_scaled["hour_sin"].iloc[0] == pytest.approx(df_raw["hour_sin"].iloc[0])
    assert df_scaled["amount"].iloc[0] == pytest.approx(0.1, abs=1e-5)


def test_verify_feature_contract_mismatch_raises() -> None:
    bad_meta = {"features": ["wrong_col"]}
    with pytest.raises(FeatureContractError):
        verify_feature_contract(MockXGBModel(), MockScaler(), bad_meta)


def test_real_model_bundle_and_shap_integration() -> None:
    """Integration test verifying real persisted artifacts load and produce SHAP explanations."""
    settings = Settings()
    bundle = load_model_bundle(settings)
    service = PredictionService(bundle=bundle, settings=settings)

    tx = TransactionRequest(
        transaction_type=TransactionType.TRANSFER,
        amount=250000.0,
        oldbalance_org=250000.0,
        hour=14,
    )
    pred = service.predict_single(tx, include_explanation=True)
    assert 0.0 <= pred.raw_score <= 1.0
    assert 0.0 <= pred.calibrated_risk_score <= 1.0
    assert pred.explanation is not None
    assert len(pred.explanation.contributions) == 10
    contrib_names = {c.feature for c in pred.explanation.contributions}
    assert contrib_names == set(EXACT_FEATURE_ORDER)

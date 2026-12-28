"""Read-only model bundle loader with strict feature contract verification."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
import shap

from backend.app.core.config import Settings
from backend.app.core.exceptions import FeatureContractError, ModelNotLoadedError
from backend.app.ml.features import EXACT_FEATURE_ORDER, SCALED_FEATURES

logger = logging.getLogger(__name__)


@dataclass
class FraudModelBundle:
    """Holds the single in-memory copy of the model, scaler, calibrator, and metadata."""

    model: Any
    scaler: Any
    calibrator: Any
    metadata: dict[str, Any]
    model_version: str
    feature_order: tuple[str, ...] = EXACT_FEATURE_ORDER
    scaled_features: tuple[str, ...] = SCALED_FEATURES
    _explainer: Any | None = field(default=None, init=False, repr=False)

    def get_shap_explainer(self) -> Any:
        """Lazily initialize SHAP TreeExplainer to minimize baseline memory usage."""
        if self._explainer is None:
            logger.info("Initializing SHAP TreeExplainer lazily for single-prediction explanations.")
            self._explainer = shap.TreeExplainer(self.model)
        return self._explainer


def verify_feature_contract(model: Any, scaler: Any, metadata: dict[str, Any]) -> None:
    """Assert exact feature names and ordering match metadata, XGBoost model, and scaler."""
    expected_features = list(EXACT_FEATURE_ORDER)
    expected_scaled = list(SCALED_FEATURES)

    meta_features = metadata.get("features")
    if meta_features != expected_features:
        raise FeatureContractError(
            f"Metadata features mismatch: expected {expected_features}, got {meta_features}"
        )

    if hasattr(model, "feature_names_in_"):
        model_features = [str(x) for x in model.feature_names_in_]
        if model_features != expected_features:
            raise FeatureContractError(
                f"Model feature_names_in_ mismatch: expected {expected_features}, got {model_features}"
            )

    if hasattr(scaler, "feature_names_in_"):
        scaler_features = [str(x) for x in scaler.feature_names_in_]
        if scaler_features != expected_scaled:
            raise FeatureContractError(
                f"Scaler feature_names_in_ mismatch: expected {expected_scaled}, got {scaler_features}"
            )


def load_model_bundle(settings: Settings) -> FraudModelBundle:
    """Load persisted model artifacts read-only and verify contracts before serving."""
    required_paths: dict[str, Path] = {
        "model": settings.model_path,
        "scaler": settings.scaler_path,
        "calibrator": settings.calibrator_path,
        "metadata": settings.metadata_path,
    }
    for name, path in required_paths.items():
        if not path.exists():
            raise ModelNotLoadedError(f"Required {name} artifact not found at: {path}")

    with open(settings.metadata_path, encoding="utf-8") as f:
        metadata = json.load(f)

    model = joblib.load(settings.model_path)
    scaler = joblib.load(settings.scaler_path)
    calibrator = joblib.load(settings.calibrator_path)

    verify_feature_contract(model, scaler, metadata)

    logger.info(
        "Loaded PaySentinel model bundle successfully.",
        extra={
            "extra_fields": {
                "model_version": settings.model_version,
                "variant": metadata.get("variant"),
                "feature_count": metadata.get("feature_count"),
                "threshold": settings.risk_threshold,
            }
        },
    )
    return FraudModelBundle(
        model=model,
        scaler=scaler,
        calibrator=calibrator,
        metadata=metadata,
        model_version=settings.model_version,
    )

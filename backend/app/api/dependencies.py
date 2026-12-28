"""FastAPI dependency providers."""

from __future__ import annotations

from fastapi import Request

from backend.app.core.exceptions import ModelNotLoadedError
from backend.app.services.prediction_service import PredictionService


def get_prediction_service(request: Request) -> PredictionService:
    """Retrieve the singleton PredictionService initialized during app lifespan."""
    service = getattr(request.app.state, "prediction_service", None)
    if service is None:
        raise ModelNotLoadedError("Fraud detection model bundle is not loaded.")
    return service

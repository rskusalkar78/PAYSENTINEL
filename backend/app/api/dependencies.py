"""FastAPI dependency providers."""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Request
from sqlalchemy.orm import Session

from backend.app.core.exceptions import ModelNotLoadedError
from backend.app.database.session import db_manager
from backend.app.services.prediction_service import PredictionService


def get_prediction_service(request: Request) -> PredictionService:
    """Retrieve the singleton PredictionService initialized during app lifespan."""
    service = getattr(request.app.state, "prediction_service", None)
    if service is None:
        raise ModelNotLoadedError("Fraud detection model bundle is not loaded.")
    return service


def get_db() -> Generator[Session, None, None]:
    """Provide a request-scoped SQLAlchemy session (raises 503 if DB not configured)."""
    yield from db_manager.session_scope()


def get_optional_db() -> Generator[Session | None, None, None]:
    """Provide a SQLAlchemy session if configured, or None (for graceful prediction fallback)."""
    if db_manager.session_factory is None:
        yield None
        return
    session = db_manager.session_factory()
    try:
        yield session
    finally:
        session.close()

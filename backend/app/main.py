"""PaySentinel FastAPI application entrypoint."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.v1.auth import router as auth_router
from backend.app.api.v1.endpoints import router as v1_router
from backend.app.core.config import get_settings
from backend.app.core.exceptions import register_exception_handlers
from backend.app.core.logging import configure_logging
from backend.app.database.session import db_manager
from backend.app.ml.model_loader import load_model_bundle
from backend.app.schemas.transaction import HealthResponse
from backend.app.services.prediction_service import PredictionService

logger = logging.getLogger(__name__)


def create_app(load_models: bool = True) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db_manager.configure(settings)
        if load_models:
            bundle = load_model_bundle(settings)
            app.state.prediction_service = PredictionService(bundle=bundle, settings=settings)
        else:
            app.state.prediction_service = None
        yield
        app.state.prediction_service = None
        db_manager.dispose()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Research prototype API for real-time pre-transaction digital payment fraud scoring "
            "using the 10-feature cyclical_time XGBoost model with Platt calibration."
        ),
        lifespan=lifespan,
    )

    # CORS configured for future React frontend integration
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Lightweight structured request timing middleware
    @app.middleware("http")
    async def log_requests(request: Request, call_next):  # type: ignore[no-untyped-def]
        t0 = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        logger.info(
            "HTTP request completed",
            extra={
                "extra_fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "latency_ms": elapsed_ms,
                }
            },
        )
        return response

    register_exception_handlers(app)
    app.include_router(auth_router)
    app.include_router(v1_router)

    @app.get("/health", response_model=HealthResponse, tags=["Health"])
    def health_check(request: Request) -> HealthResponse:
        service = getattr(request.app.state, "prediction_service", None)
        return HealthResponse(
            status="ok",
            app_name=settings.app_name,
            app_version=settings.app_version,
            model_loaded=service is not None,
            database_connected=db_manager.check_connection(),
            model_version=settings.model_version,
            environment=settings.environment,
        )

    return app


app = create_app(load_models=True)

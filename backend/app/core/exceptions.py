"""Custom exceptions and centralized FastAPI exception handlers."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class PaySentinelError(Exception):
    """Base application exception."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ModelNotLoadedError(PaySentinelError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    error_code = "MODEL_NOT_LOADED"


class FeatureContractError(PaySentinelError):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code = "FEATURE_CONTRACT_MISMATCH"


class InferenceError(PaySentinelError):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code = "INFERENCE_ERROR"


class DatabaseUnavailableError(PaySentinelError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    error_code = "DATABASE_UNAVAILABLE"


class RecordNotFoundError(PaySentinelError):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "RECORD_NOT_FOUND"


class UnauthorizedError(PaySentinelError):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "UNAUTHORIZED"


class ForbiddenError(PaySentinelError):
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "FORBIDDEN"


class ConflictError(PaySentinelError):
    status_code = status.HTTP_409_CONFLICT
    error_code = "CONFLICT"


class RateLimitError(PaySentinelError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    error_code = "TOO_MANY_REQUESTS"


class SecurityConfigError(PaySentinelError):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code = "SECURITY_CONFIG_ERROR"


def register_exception_handlers(app: FastAPI) -> None:
    """Attach centralized JSON exception handlers to the FastAPI application."""

    @app.exception_handler(PaySentinelError)
    async def handle_app_error(request: Request, exc: PaySentinelError) -> JSONResponse:
        logger.error(
            exc.message,
            extra={"extra_fields": {"error_code": exc.error_code, "path": request.url.path}},
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error_code": exc.error_code,
                "message": exc.message,
                "path": request.url.path,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        safe_errors = jsonable_encoder(exc.errors())
        logger.warning(
            "Request validation failed",
            extra={"extra_fields": {"path": request.url.path, "errors": safe_errors}},
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "error_code": "VALIDATION_ERROR",
                "message": "Invalid transaction input payload.",
                "details": safe_errors,
                "path": request.url.path,
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled server exception",
            extra={"extra_fields": {"path": request.url.path}},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error_code": "UNHANDLED_ERROR",
                "message": "An unexpected internal error occurred.",
                "path": request.url.path,
            },
        )

"""FastAPI dependency providers for ML scoring, DB sessions, and JWT/RBAC auth."""

from __future__ import annotations

from collections.abc import Callable, Generator

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import (
    ForbiddenError,
    ModelNotLoadedError,
    UnauthorizedError,
)
from backend.app.core.security import decode_access_token
from backend.app.database.session import db_manager
from backend.app.models.user import User
from backend.app.repositories.user_repository import UserRepository
from backend.app.schemas.auth import UserRole
from backend.app.services.prediction_service import PredictionService

_bearer_scheme = HTTPBearer(auto_error=False)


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


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Validate Bearer JWT and ALWAYS load current role & is_active status from PostgreSQL."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing or invalid authorization credentials.")

    payload = decode_access_token(credentials.credentials, settings)
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise UnauthorizedError("Invalid token subject claim.") from exc

    user = UserRepository(db).get_by_id(user_id)
    if user is None:
        raise UnauthorizedError("Authenticated user no longer exists.")
    if not user.is_active:
        raise UnauthorizedError("Authenticated user account is inactive.")
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Dependency factory enforcing RBAC using the live database user role."""
    allowed_values = {r.value for r in allowed_roles}

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_values:
            raise ForbiddenError("Insufficient permissions for this resource.")
        return current_user

    return _checker

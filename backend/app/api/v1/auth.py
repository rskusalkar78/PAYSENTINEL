"""Authentication and user management API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_current_user, get_db, require_roles
from backend.app.core.config import Settings, get_settings
from backend.app.models.user import User
from backend.app.schemas.auth import (
    LogoutResponse,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
    UserRole,
)
from backend.app.services.auth_service import AuthService

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new Fraud Analyst account",
)
def register(
    payload: UserRegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserResponse:
    """Public self-registration. Always assigns the least-privileged FRAUD_ANALYST role."""
    return AuthService(db, settings).register_user(payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate with email and password to receive a JWT access token",
)
def login(
    payload: UserLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    return AuthService(db, settings).authenticate_user(payload, client_ip=client_ip)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get the currently authenticated user profile",
)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Log out the current session",
)
def logout(_current_user: User = Depends(get_current_user)) -> LogoutResponse:
    """Stateless JWT logout confirmation; client discards the stored access token."""
    return LogoutResponse(
        message="Logged out successfully. Discard the access token on the client."
    )


@router.get(
    "/users",
    response_model=list[UserResponse],
    summary="List registered users (ADMIN only)",
)
def list_users(
    _admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[UserResponse]:
    return AuthService(db, settings).list_users()

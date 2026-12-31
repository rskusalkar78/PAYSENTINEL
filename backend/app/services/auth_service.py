"""Authentication and user management service layer."""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import ConflictError, UnauthorizedError
from backend.app.core.security import (
    create_access_token,
    hash_password,
    login_rate_limiter,
    verify_password,
)
from backend.app.models.user import User
from backend.app.repositories.user_repository import UserRepository
from backend.app.schemas.auth import (
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
    UserRole,
)

# Dummy Argon2 hash used to mitigate timing differences when email is not found
_DUMMY_HASH = hash_password("dummy-timing-equalizer-password-never-used")


class AuthService:
    """Handles user registration, Argon2 login verification, and JWT issuance."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.repo = UserRepository(db)
        self.settings = settings

    def register_user(self, payload: UserRegisterRequest) -> UserResponse:
        """Register a new user. Always enforces least-privilege FRAUD_ANALYST role."""
        normalized_email = str(payload.email).strip().lower()
        existing = self.repo.get_by_email(normalized_email)
        if existing is not None:
            raise ConflictError("An account with this email already exists.")

        user = self.repo.create_user(
            email=normalized_email,
            full_name=payload.full_name,
            hashed_password=hash_password(payload.password),
            role=UserRole.FRAUD_ANALYST.value,
            is_active=True,
        )
        return UserResponse.model_validate(user)

    def authenticate_user(
        self, payload: UserLoginRequest, client_ip: str = "unknown"
    ) -> TokenResponse:
        """Verify credentials with rate limiting and return a signed JWT access token."""
        normalized_email = str(payload.email).strip().lower()
        rate_key = f"{client_ip}:{normalized_email}"

        login_rate_limiter.check(
            rate_key,
            max_attempts=self.settings.login_rate_limit_attempts,
            window_seconds=self.settings.login_rate_limit_window_seconds,
        )

        user: User | None = self.repo.get_by_email(normalized_email)
        if user is None:
            # Equalize timing to avoid revealing whether an account exists
            verify_password(payload.password, _DUMMY_HASH)
            login_rate_limiter.record_failure(rate_key, self.settings.login_rate_limit_window_seconds)
            raise UnauthorizedError("Invalid email or password.")

        if not verify_password(payload.password, user.hashed_password):
            login_rate_limiter.record_failure(rate_key, self.settings.login_rate_limit_window_seconds)
            raise UnauthorizedError("Invalid email or password.")

        if not user.is_active:
            login_rate_limiter.record_failure(rate_key, self.settings.login_rate_limit_window_seconds)
            raise UnauthorizedError("Account is inactive.")

        login_rate_limiter.reset(rate_key)
        token, expires_in = create_access_token(
            subject=str(user.id),
            role=user.role,
            settings=self.settings,
        )
        return TokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=expires_in,
            user=UserResponse.model_validate(user),
        )

    def list_users(self, limit: int = 100, offset: int = 0) -> list[UserResponse]:
        users = self.repo.list_users(limit=limit, offset=offset)
        return [UserResponse.model_validate(u) for u in users]

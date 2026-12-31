"""Comprehensive tests for PaySentinel Phase 7 authentication, JWT, RBAC, and rate limiting."""

from __future__ import annotations

from collections.abc import Generator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.dependencies import get_db
from backend.app.core.config import Settings, get_settings
from backend.app.core.security import (
    create_access_token,
    hash_password,
    login_rate_limiter,
    verify_password,
)
from backend.app.database.session import Base
from backend.app.main import create_app
from backend.app.repositories.user_repository import UserRepository

TEST_SECRET = "test-only-secret-key-with-more-than-32-characters-123456"


@pytest.fixture()
def auth_env():
    login_rate_limiter.clear_all()
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    test_settings = Settings(
        jwt_secret_key=TEST_SECRET,
        jwt_algorithm="HS256",
        jwt_access_token_expire_minutes=30,
        login_rate_limit_attempts=3,
        login_rate_limit_window_seconds=60,
    )

    app = create_app(load_models=False)

    def _override_db() -> Generator[Session, None, None]:
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    client = TestClient(app)
    yield client, factory, test_settings

    login_rate_limiter.clear_all()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_argon2_hashing_and_verification() -> None:
    pw = "StrongPass#2026"
    hashed = hash_password(pw)
    assert hashed != pw
    assert hashed.startswith("$argon2")
    assert verify_password(pw, hashed) is True
    assert verify_password("WrongPass", hashed) is False


def test_register_assigns_fraud_analyst_and_rejects_role_field(auth_env) -> None:
    client, factory, _ = auth_env

    # Attempt privilege escalation by sending role=ADMIN (must be rejected because extra="forbid")
    esc_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker@example.com",
            "full_name": "Bad Actor",
            "password": "StrongPassword123",
            "role": "ADMIN",
        },
    )
    assert esc_resp.status_code == 422

    # Valid registration -> always FRAUD_ANALYST, never returns hashed_password
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "Analyst@Example.com",
            "full_name": "Jane Analyst",
            "password": "StrongPassword123",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "analyst@example.com"
    assert data["role"] == "FRAUD_ANALYST"
    assert "hashed_password" not in data

    # Verify Argon2 hash stored in DB (not plaintext)
    with factory() as db:
        user = UserRepository(db).get_by_email("analyst@example.com")
        assert user is not None
        assert user.hashed_password != "StrongPassword123"
        assert user.hashed_password.startswith("$argon2")

    # Duplicate email rejected with 409
    dup_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "analyst@example.com",
            "full_name": "Duplicate",
            "password": "StrongPassword123",
        },
    )
    assert dup_resp.status_code == 409


def test_weak_password_rejected(auth_env) -> None:
    client, _, _ = auth_env
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": "short@example.com", "full_name": "Short Pw", "password": "123"},
    )
    assert resp.status_code == 422


def test_login_me_logout_and_protected_route(auth_env) -> None:
    client, _, _ = auth_env

    # Unauthenticated access to protected route -> 401
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/model/info").status_code == 401

    client.post(
        "/api/v1/auth/register",
        json={"email": "user@example.com", "full_name": "Test User", "password": "StrongPassword123"},
    )

    # Wrong password -> uniform 401
    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "wrong"},
    )
    assert bad_pw.status_code == 401

    # Valid login
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "StrongPassword123"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # /me returns profile without password
    me_resp = client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "user@example.com"
    assert "hashed_password" not in me_resp.json()

    # Logout confirmation
    logout_resp = client.post("/api/v1/auth/logout", headers=headers)
    assert logout_resp.status_code == 200


def test_expired_and_tampered_tokens_rejected(auth_env) -> None:
    client, factory, settings = auth_env
    with factory() as db:
        user = UserRepository(db).create_user(
            email="exp@example.com",
            full_name="Expired User",
            hashed_password=hash_password("StrongPassword123"),
            role="FRAUD_ANALYST",
        )

    expired_token, _ = create_access_token(
        subject=str(user.id),
        role=user.role,
        settings=settings,
        expires_delta=timedelta(seconds=-10),
    )
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer tampered.jwt.token"}).status_code == 401


def test_rbac_uses_live_db_role_not_jwt_claim(auth_env) -> None:
    client, factory, settings = auth_env

    # Create FRAUD_ANALYST in DB
    with factory() as db:
        analyst = UserRepository(db).create_user(
            email="analyst2@example.com",
            full_name="Analyst Two",
            hashed_password=hash_password("StrongPassword123"),
            role="FRAUD_ANALYST",
        )

    # Forge a valid signed token claiming role=ADMIN (DB says FRAUD_ANALYST)
    forged_role_token, _ = create_access_token(
        subject=str(analyst.id),
        role="ADMIN",
        settings=settings,
    )
    # Must be denied 403 because get_current_user reads role from PostgreSQL!
    assert (
        client.get("/api/v1/auth/users", headers={"Authorization": f"Bearer {forged_role_token}"}).status_code
        == 403
    )

    # Create real ADMIN -> allowed 200
    with factory() as db:
        admin = UserRepository(db).create_user(
            email="admin@example.com",
            full_name="Real Admin",
            hashed_password=hash_password("StrongPassword123"),
            role="ADMIN",
        )
    admin_token, _ = create_access_token(subject=str(admin.id), role="ADMIN", settings=settings)
    users_resp = client.get("/api/v1/auth/users", headers={"Authorization": f"Bearer {admin_token}"})
    assert users_resp.status_code == 200
    assert len(users_resp.json()) == 2


def test_deactivated_user_rejected_even_with_valid_token(auth_env) -> None:
    client, factory, settings = auth_env
    with factory() as db:
        user = UserRepository(db).create_user(
            email="inactive@example.com",
            full_name="Inactive User",
            hashed_password=hash_password("StrongPassword123"),
            role="FRAUD_ANALYST",
            is_active=True,
        )
        token, _ = create_access_token(subject=str(user.id), role=user.role, settings=settings)
        # Deactivate user in DB
        user.is_active = False
        db.commit()

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_login_rate_limiting(auth_env) -> None:
    client, _, _ = auth_env
    for _ in range(3):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "wrong"},
        )
        assert r.status_code == 401

    # 4th attempt exceeds limit (3) -> 429 Too Many Requests
    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "wrong"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error_code"] == "TOO_MANY_REQUESTS"

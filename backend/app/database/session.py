"""SQLAlchemy 2.0 engine, session management, and declarative Base."""

from __future__ import annotations

import logging
from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.app.core.config import Settings
from backend.app.core.exceptions import DatabaseUnavailableError

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Declarative base class for all PaySentinel ORM models."""


class DatabaseManager:
    """Manages SQLAlchemy engine and session factory cleanly without global side effects."""

    def __init__(self) -> None:
        self.engine: Engine | None = None
        self.session_factory: sessionmaker[Session] | None = None
        self.configured_url: str | None = None

    def configure(self, settings: Settings) -> None:
        """Initialize SQLAlchemy engine from environment-based DATABASE_URL."""
        if not settings.database_url:
            logger.warning(
                "DATABASE_URL is not configured; persistence endpoints will return 503."
            )
            self.engine = None
            self.session_factory = None
            self.configured_url = None
            return

        url = settings.database_url
        kwargs: dict[str, Any] = {
            "echo": settings.db_echo,
            "pool_pre_ping": True,
            "future": True,
        }
        if not url.startswith("sqlite"):
            kwargs["pool_size"] = settings.db_pool_size
            kwargs["max_overflow"] = settings.db_max_overflow
            kwargs["connect_args"] = {"connect_timeout": settings.db_connect_timeout}

        self.engine = create_engine(url, **kwargs)
        self.session_factory = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
        self.configured_url = url
        logger.info("SQLAlchemy engine configured successfully.")

    def check_connection(self) -> bool:
        """Return True if database responds to SELECT 1, False otherwise."""
        if self.engine is None:
            return False
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception as exc:
            logger.warning("Database connectivity check failed: %s", exc)
            return False

    def dispose(self) -> None:
        if self.engine is not None:
            self.engine.dispose()
            self.engine = None
            self.session_factory = None

    def session_scope(self) -> Generator[Session, None, None]:
        if self.session_factory is None:
            raise DatabaseUnavailableError(
                "PostgreSQL database is not configured. Set DATABASE_URL in backend/.env."
            )
        session = self.session_factory()
        try:
            yield session
        finally:
            session.close()


db_manager = DatabaseManager()

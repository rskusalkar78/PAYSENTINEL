"""Repository layer for User ORM queries."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.user import User


class UserRepository:
    """Encapsulates all SQLAlchemy user persistence operations."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        normalized = email.strip().lower()
        stmt = select(User).where(User.email == normalized)
        return self.db.execute(stmt).scalar_one_or_none()

    def create_user(
        self,
        email: str,
        full_name: str,
        hashed_password: str,
        role: str = "FRAUD_ANALYST",
        is_active: bool = True,
    ) -> User:
        user = User(
            email=email.strip().lower(),
            full_name=full_name.strip(),
            hashed_password=hashed_password,
            role=role,
            is_active=is_active,
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def list_users(self, limit: int = 100, offset: int = 0) -> list[User]:
        stmt = select(User).order_by(User.id.asc()).offset(offset).limit(limit)
        return list(self.db.execute(stmt).scalars().all())

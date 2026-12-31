"""Secure CLI script to bootstrap an ADMIN user account in PostgreSQL.

Usage (from project root):
    .venv\\Scripts\\python.exe -m backend.scripts.create_admin --email admin@paysentinel.local --name "System Admin"

Password is prompted interactively via getpass (or read from ADMIN_PASSWORD env var).
No credentials are ever hardcoded.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from backend.app.core.config import get_settings
from backend.app.core.security import hash_password
from backend.app.database.session import db_manager
from backend.app.repositories.user_repository import UserRepository
from backend.app.schemas.auth import UserRole


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap a PaySentinel ADMIN account.")
    parser.add_argument("--email", required=True, help="Admin email address.")
    parser.add_argument("--name", required=True, help="Admin full name.")
    args = parser.parse_args()

    password = os.getenv("ADMIN_PASSWORD")
    if not password:
        password = getpass.getpass("Enter Admin password (min 8 chars): ")
        confirm = getpass.getpass("Confirm Admin password: ")
        if password != confirm:
            print("ERROR: Passwords do not match.", file=sys.stderr)
            return 1

    if len(password) < 8:
        print("ERROR: Password must be at least 8 characters.", file=sys.stderr)
        return 1

    settings = get_settings()
    if not settings.database_url:
        print("ERROR: DATABASE_URL is not configured in backend/.env.", file=sys.stderr)
        return 1

    db_manager.configure(settings)
    if db_manager.session_factory is None:
        print("ERROR: Failed to initialize database session factory.", file=sys.stderr)
        return 1

    db = db_manager.session_factory()
    try:
        repo = UserRepository(db)
        email = args.email.strip().lower()
        existing = repo.get_by_email(email)
        if existing is not None:
            print(f"ERROR: User with email '{email}' already exists (role={existing.role}).", file=sys.stderr)
            return 1

        user = repo.create_user(
            email=email,
            full_name=args.name.strip(),
            hashed_password=hash_password(password),
            role=UserRole.ADMIN.value,
            is_active=True,
        )
        print(f"SUCCESS: Created ADMIN user id={user.id}, email={user.email}")
        return 0
    finally:
        db.close()
        db_manager.dispose()


if __name__ == "__main__":
    raise SystemExit(main())

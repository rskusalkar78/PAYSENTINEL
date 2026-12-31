"""Environment-based configuration for the PaySentinel FastAPI backend."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve repository root: backend/app/core/config.py -> parents[3]
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL_DIR = PROJECT_ROOT / "ml" / "models" / "temporal_robustness" / "cyclical_time"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / "backend" / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "PaySentinel Fraud Detection API"
    app_version: str = "0.1.0-research"
    environment: str = "development"
    log_level: str = "INFO"

    # Model artifact paths (read-only; never modified or overwritten by backend)
    model_dir: Path = Field(default=DEFAULT_MODEL_DIR)
    model_filename: str = "xgboost.joblib"
    scaler_filename: str = "scaler.joblib"
    calibrator_filename: str = "calibrator_platt.joblib"
    metadata_filename: str = "metadata.json"

    # Model identity & scoring configuration
    model_version: str = "cyclical_time_xgb_v1"
    # Validation-selected F1-optimal threshold on Platt-calibrated scores
    risk_threshold: float = Field(default=0.439306, gt=0.0, lt=1.0)
    max_batch_size: int = Field(default=500, ge=1, le=5000)

    # SHAP explainability is initialized lazily to keep baseline RAM low
    enable_shap_explanations: bool = True

    # CORS origins for future React frontend integration (comma-separated in env)
    cors_origins: str = "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000,http://127.0.0.1:5173"

    # PostgreSQL database configuration (never hardcode real credentials; override via .env)
    database_url: str | None = Field(default=None)
    db_echo: bool = False
    db_pool_size: int = Field(default=5, ge=1, le=20)
    db_max_overflow: int = Field(default=10, ge=0, le=30)
    db_connect_timeout: int = Field(default=5, ge=1, le=30)

    # JWT Authentication & Security (MUST be set via environment variable / backend/.env)
    jwt_secret_key: str | None = Field(default=None)
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    login_rate_limit_attempts: int = Field(default=5, ge=1, le=100)
    login_rate_limit_window_seconds: int = Field(default=60, ge=10, le=3600)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def model_path(self) -> Path:
        return self.model_dir / self.model_filename

    @property
    def scaler_path(self) -> Path:
        return self.model_dir / self.scaler_filename

    @property
    def calibrator_path(self) -> Path:
        return self.model_dir / self.calibrator_filename

    @property
    def metadata_path(self) -> Path:
        return self.model_dir / self.metadata_filename


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings singleton."""
    return Settings()

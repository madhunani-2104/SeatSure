from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_PATH = Path(__file__).resolve().parents[3] / ".env"
BACKEND_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


def normalize_postgres_url(url: str) -> str:
    """Normalize postgres:// or postgresql:// URLs to use the psycopg v3 driver."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_ENV_PATH), str(BACKEND_ENV_PATH)),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SeatSure API"
    api_v1_prefix: str = "/api/v1"
    database_url: str = Field(
        default="postgresql+psycopg://localhost:5432/seatsure"
    )
    test_database_url: str = Field(
        default="postgresql+psycopg://localhost:5432/seatsure_test"
    )
    jwt_secret_key: str | None = Field(default=None)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    hold_duration_seconds: int = 120
    expiry_worker_interval_seconds: int = 15
    enable_expiry_worker: bool = True
    auto_seed_demo_data: bool = True

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @field_validator("database_url", "test_database_url")
    @classmethod
    def _normalize_db_urls(cls, value: str) -> str:
        return normalize_postgres_url(value)

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def require_jwt_secret(self) -> str:
        """Return configured JWT secret or raise if missing."""
        if not self.jwt_secret_key or len(self.jwt_secret_key.strip()) < 16:
            raise RuntimeError(
                "JWT_SECRET_KEY must be set in environment (minimum 16 characters)."
            )
        return self.jwt_secret_key


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()

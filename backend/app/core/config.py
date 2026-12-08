from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import AliasChoices, Field, field_validator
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

    environment: str = "development"
    demo_seed_enabled: bool = False
    allow_demo_seed_in_production: bool = False
    seatsure_demo_password: str | None = None

    hold_duration_seconds: int = 120
    waitlist_offer_window_seconds: int = 180
    group_booking_default_expiry_minutes: int = 60
    expiry_worker_interval_seconds: int = 15
    enable_expiry_worker: bool = True
    auto_seed_demo_data: bool = False

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # API abuse protection. memory:// is process-local; use a shared Redis URI
    # when running multiple application instances.
    rate_limit_login: str = "5/minute"
    rate_limit_register: str = "3/minute"
    rate_limit_assistant: str = "10/minute"
    rate_limit_storage_uri: str = "memory://"
    trust_proxy_headers: bool = False
    trusted_proxy_cidrs: str = ""

    llm_provider: str = "openrouter"
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = Field(
        default="openai/gpt-4o-mini",
        validation_alias=AliasChoices("OPENROUTER_MODEL", "LLM_MODEL"),
    )
    openrouter_api_key: str | None = Field(default=None)

    @property
    def has_llm_configured(self) -> bool:
        """Return True only when an external LLM API key is explicitly provided."""
        return bool(self.openrouter_api_key and self.openrouter_api_key.strip())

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

    def validate_demo_seed_config(self) -> str | None:
        """Validate explicit demo-seed authorization and return the usable password."""
        if not self.demo_seed_enabled and not self.auto_seed_demo_data:
            return None
        if not self.demo_seed_enabled:
            raise RuntimeError(
                "Demo seeding requires DEMO_SEED_ENABLED=true"
            )

        environment = self.environment.strip().lower()
        if environment == "production" and not self.allow_demo_seed_in_production:
            raise RuntimeError(
                "Demo seeding is forbidden in production unless "
                "ALLOW_DEMO_SEED_IN_PRODUCTION=true"
            )

        password = self.seatsure_demo_password
        if not password:
            raise RuntimeError(
                "Demo seeding requires SEATSURE_DEMO_PASSWORD"
            )
        from app.seed import validate_demo_password
        validate_demo_password(password)
        return password

    def validate_production_config(self) -> None:
        """Fail closed when mandatory production settings are insecure or missing."""
        if self.environment.strip().lower() != "production":
            return

        if not self.database_url or not self.database_url.startswith("postgresql"):
            raise RuntimeError("DATABASE_URL must be a PostgreSQL connection URL")
        if "localhost" in self.database_url.lower() or "127.0.0.1" in self.database_url.lower():
            raise RuntimeError("DATABASE_URL must not point to a local PostgreSQL instance in production")

        weak_secrets = {
            "change-me",
            "change_me",
            "CHANGE_ME_GENERATE_STRONG_RANDOM_SECRET",
            "replace-with-a-generated-random-secret-at-least-32-chars",
            "test-only-ephemeral-secret-key-for-pytest-suite",
        }
        if not self.jwt_secret_key:
            raise RuntimeError("JWT_SECRET_KEY is required in production")
        if len(self.jwt_secret_key) < 32 or self.jwt_secret_key.strip() in weak_secrets:
            raise RuntimeError("JWT_SECRET_KEY must be at least 32 characters and non-default")
        if self.jwt_algorithm.upper() != "HS256":
            raise RuntimeError("JWT_ALGORITHM must be HS256")
        if not 5 <= self.access_token_expire_minutes <= 1440:
            raise RuntimeError("ACCESS_TOKEN_EXPIRE_MINUTES must be between 5 and 1440")

        origins = self.cors_origins_list
        if not origins:
            raise RuntimeError("CORS_ORIGINS is required in production")
        if "*" in origins:
            raise RuntimeError("CORS_ORIGINS must not contain wildcard origins in production")
        for origin in origins:
            if not origin.startswith("https://"):
                raise RuntimeError("CORS_ORIGINS must use HTTPS origins in production")

        storage = self.rate_limit_storage_uri.strip().lower()
        if not storage.startswith(("redis://", "rediss://")):
            raise RuntimeError(
                "Production multi-instance rate limiting requires REDIS:// or REDISS:// storage"
            )
        if self.trust_proxy_headers and not self.trusted_proxy_cidrs.strip():
            raise RuntimeError(
                "TRUSTED_PROXY_CIDRS is required when proxy headers are trusted"
            )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()

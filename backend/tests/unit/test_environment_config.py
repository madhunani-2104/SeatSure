import pytest

from app.core.config import get_settings


pytestmark = pytest.mark.unit


def _set_production_base(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://seatsure:synthetic-password@db.example.internal:5432/seatsure",
    )
    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "SyntheticProductionSecretValue!2026-OnlyForTests",
    )
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
    monkeypatch.setenv("CORS_ORIGINS", "https://seatsure.example.com")
    monkeypatch.setenv("RATE_LIMIT_STORAGE_URI", "rediss://synthetic-host:6380/0")
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "false")
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "")
    get_settings.cache_clear()


def test_production_config_accepts_safe_values(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_production_base(monkeypatch)
    get_settings().validate_production_config()


def test_production_config_rejects_missing_database(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_production_base(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        get_settings().validate_production_config()


def test_production_config_rejects_local_database(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_production_base(monkeypatch)
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://seatsure:password@localhost:5432/seatsure",
    )
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="local PostgreSQL"):
        get_settings().validate_production_config()


def test_production_config_rejects_weak_jwt(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_production_base(monkeypatch)
    monkeypatch.setenv("JWT_SECRET_KEY", "CHANGE_ME_GENERATE_STRONG_RANDOM_SECRET")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        get_settings().validate_production_config()


def test_production_config_rejects_insecure_algorithm(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_production_base(monkeypatch)
    monkeypatch.setenv("JWT_ALGORITHM", "none")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="HS256"):
        get_settings().validate_production_config()


@pytest.mark.parametrize("minutes", ["1", "1441"])
def test_production_config_rejects_invalid_expiry(
    monkeypatch: pytest.MonkeyPatch,
    minutes: str,
) -> None:
    _set_production_base(monkeypatch)
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", minutes)
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="ACCESS_TOKEN_EXPIRE_MINUTES"):
        get_settings().validate_production_config()


@pytest.mark.parametrize(
    "origins",
    ["*", "http://seatsure.example.com", "http://localhost:5173"],
)
def test_production_config_rejects_insecure_cors(
    monkeypatch: pytest.MonkeyPatch,
    origins: str,
) -> None:
    _set_production_base(monkeypatch)
    monkeypatch.setenv("CORS_ORIGINS", origins)
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        get_settings().validate_production_config()


def test_openrouter_model_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setenv("OPENROUTER_MODEL", "openrouter/synthetic-test-model")
    get_settings.cache_clear()
    assert get_settings().llm_model == "openrouter/synthetic-test-model"


def test_openrouter_key_is_optional(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    get_settings.cache_clear()
    assert get_settings().has_llm_configured is False


def test_production_rejects_memory_rate_limit_storage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_production_base(monkeypatch)
    monkeypatch.setenv("RATE_LIMIT_STORAGE_URI", "memory://")
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "false")
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="REDIS"):
        get_settings().validate_production_config()


def test_production_requires_trusted_proxy_cidrs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_production_base(monkeypatch)
    monkeypatch.setenv("RATE_LIMIT_STORAGE_URI", "rediss://synthetic-host:6380/0")
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="TRUSTED_PROXY_CIDRS"):
        get_settings().validate_production_config()

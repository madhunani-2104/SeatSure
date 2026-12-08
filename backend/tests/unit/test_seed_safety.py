import pytest
import asyncio
from fastapi import FastAPI

from app.core.config import get_settings
from app.seed import seed_demo_data, validate_demo_password
from app.main import lifespan


pytestmark = pytest.mark.unit


def test_default_demo_password_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEMO_SEED_ENABLED", "true")
    monkeypatch.setenv("AUTO_SEED_DEMO_DATA", "true")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("SEATSURE_DEMO_PASSWORD", "SeatSureDemo!2026")
    get_settings.cache_clear()

    with pytest.raises(RuntimeError, match="strong non-default"):
        get_settings().validate_demo_seed_config()


def test_missing_demo_password_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEMO_SEED_ENABLED", "true")
    monkeypatch.setenv("AUTO_SEED_DEMO_DATA", "true")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("SEATSURE_DEMO_PASSWORD", "")
    get_settings.cache_clear()

    with pytest.raises(RuntimeError, match="SEATSURE_DEMO_PASSWORD"):
        get_settings().validate_demo_seed_config()


def test_production_demo_seed_requires_explicit_authorization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DEMO_SEED_ENABLED", "true")
    monkeypatch.setenv("AUTO_SEED_DEMO_DATA", "true")
    monkeypatch.setenv("ALLOW_DEMO_SEED_IN_PRODUCTION", "false")
    monkeypatch.setenv("SEATSURE_DEMO_PASSWORD", "ProductionDemoOnly!2026")
    get_settings.cache_clear()

    with pytest.raises(RuntimeError, match="forbidden in production"):
        get_settings().validate_demo_seed_config()


def test_production_can_only_seed_with_all_explicit_flags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DEMO_SEED_ENABLED", "true")
    monkeypatch.setenv("AUTO_SEED_DEMO_DATA", "true")
    monkeypatch.setenv("ALLOW_DEMO_SEED_IN_PRODUCTION", "true")
    monkeypatch.setenv("SEATSURE_DEMO_PASSWORD", "ProductionDemoOnly!2026")
    get_settings.cache_clear()

    assert get_settings().validate_demo_seed_config() == "ProductionDemoOnly!2026"


def test_demo_seeding_is_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DEMO_SEED_ENABLED", "false")
    monkeypatch.setenv("AUTO_SEED_DEMO_DATA", "false")
    monkeypatch.setenv("SEATSURE_DEMO_PASSWORD", "")
    get_settings.cache_clear()

    assert get_settings().validate_demo_seed_config() is None


def test_seed_password_validation_rejects_short_and_accepts_strong() -> None:
    with pytest.raises(RuntimeError):
        validate_demo_password("Weak123!")
    assert validate_demo_password("LocalDemoPassword!2026") == "LocalDemoPassword!2026"


def test_seed_demo_data_rejects_default_password() -> None:
    with pytest.raises(RuntimeError, match="strong non-default"):
        seed_demo_data(None, demo_password="SeatSureDemo!2026")  # type: ignore[arg-type]


def test_startup_lifespan_rejects_unapproved_production_seeding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DEMO_SEED_ENABLED", "true")
    monkeypatch.setenv("AUTO_SEED_DEMO_DATA", "true")
    monkeypatch.setenv("ALLOW_DEMO_SEED_IN_PRODUCTION", "false")
    monkeypatch.setenv("SEATSURE_DEMO_PASSWORD", "ProductionDemoOnly!2026")
    get_settings.cache_clear()

    async def start() -> None:
        async with lifespan(FastAPI()):
            pass

    with pytest.raises(RuntimeError, match="forbidden in production"):
        asyncio.run(start())

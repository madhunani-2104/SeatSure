import os
from collections.abc import Generator

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import Base
import app.models  # noqa: F401


@pytest.fixture(autouse=True)
def _test_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    """Provide test settings and prevent accidental external OpenRouter calls."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    get_settings.cache_clear()
    if not (os.getenv("JWT_SECRET_KEY") or get_settings().jwt_secret_key):
        monkeypatch.setenv(
            "JWT_SECRET_KEY",
            "test-only-ephemeral-secret-key-for-pytest-suite",
        )
    monkeypatch.setenv("ENABLE_EXPIRY_WORKER", "false")
    monkeypatch.setenv("AUTO_SEED_DEMO_DATA", "false")
    monkeypatch.setenv("DEMO_SEED_ENABLED", "false")
    monkeypatch.setenv("ALLOW_DEMO_SEED_IN_PRODUCTION", "false")
    monkeypatch.setenv("SEATSURE_DEMO_PASSWORD", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def pg_engine() -> Generator[Engine, None, None]:
    """Connect to a real PostgreSQL test database; skip only if unreachable and not forced."""
    test_db_url = os.getenv("TEST_DATABASE_URL") or get_settings().test_database_url
    assert test_db_url.startswith("postgresql"), "Integration tests require PostgreSQL"
    engine = create_engine(test_db_url, pool_pre_ping=True, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except OperationalError as exc:
        engine.dispose()
        if os.getenv("REQUIRE_POSTGRES") == "1":
            pytest.fail(f"PostgreSQL test database required but unreachable: {exc}")
        pytest.skip(f"Live PostgreSQL not reachable at TEST_DATABASE_URL: {exc}")

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def pg_session_factory(pg_engine: Engine) -> sessionmaker[Session]:
    """Provide a clean PostgreSQL database schema before each integration test."""
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE idempotency_records, bookings, seat_holds, events, users RESTART IDENTITY CASCADE"
            )
        )
    return sessionmaker(
        bind=pg_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )

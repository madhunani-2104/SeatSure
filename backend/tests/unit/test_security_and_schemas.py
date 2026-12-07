from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from pydantic import ValidationError

from app.core.config import get_settings, normalize_postgres_url
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.user import UserRole
from app.schemas.auth import RegisterRequest
from app.schemas.event import EventCreateRequest
from app.schemas.hold import HoldCreateRequest
from app.services.inventory import (
    compute_available_seats,
    compute_confirm_request_hash,
)

pytestmark = pytest.mark.unit


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("S3cure!Pass#2026")
    assert hashed != "S3cure!Pass#2026"
    assert verify_password("S3cure!Pass#2026", hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_jwt_create_decode_and_expiry() -> None:
    uid = str(uuid4())
    token = create_access_token(
        subject=uid,
        role=UserRole.ORGANISER.value,
        expires_delta=timedelta(minutes=5),
    )
    payload = decode_access_token(token)
    assert payload["sub"] == uid
    assert payload["role"] == "organiser"

    expired_token = create_access_token(
        subject=uid,
        role=UserRole.ATTENDEE.value,
        expires_delta=timedelta(seconds=-5),
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired_token)


def test_jwt_rejects_tampered_token_and_missing_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = create_access_token(subject=str(uuid4()), role="attendee")
    parts = token.split(".")
    tampered = f"{parts[0]}.{parts[1]}.invalid_signature"
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(tampered)

    monkeypatch.setenv("JWT_SECRET_KEY", "short")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        create_access_token(subject=str(uuid4()), role="attendee")


def test_confirm_request_hash_is_deterministic_and_scoped() -> None:
    u1, u2 = uuid4(), uuid4()
    h1, h2 = uuid4(), uuid4()
    assert compute_confirm_request_hash(u1, h1) == compute_confirm_request_hash(u1, h1)
    assert compute_confirm_request_hash(u1, h1) != compute_confirm_request_hash(u1, h2)
    assert compute_confirm_request_hash(u1, h1) != compute_confirm_request_hash(u2, h1)


def test_inventory_reconciliation_formula() -> None:
    assert compute_available_seats(100, 15, 40) == 45
    assert compute_available_seats(10, 10, 0) == 0
    assert compute_available_seats(10, 0, 10) == 0


def test_schema_validation_rules() -> None:
    req = RegisterRequest(
        email="  Alice@Example.COM ",
        full_name="  Alice Dev  ",
        password="StrongPassword123",
    )
    assert req.email == "alice@example.com"
    assert req.full_name == "Alice Dev"
    assert req.role == UserRole.ATTENDEE

    with pytest.raises(ValidationError):
        HoldCreateRequest(seat_count=0)

    with pytest.raises(ValidationError):
        HoldCreateRequest(seat_count=51)

    with pytest.raises(ValidationError):
        EventCreateRequest(
            title="Conf",
            venue="Hall A",
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            capacity=0,
        )

    naive_event = EventCreateRequest(
        title="Summit 2026",
        venue="Main Auditorium",
        starts_at=datetime(2026, 12, 20, 18, 0),
        capacity=50,
    )
    assert naive_event.starts_at.tzinfo == timezone.utc


def test_normalize_postgres_url_handles_cloud_schemes() -> None:
    assert (
        normalize_postgres_url("postgres://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert (
        normalize_postgres_url("postgresql://u:p@host:5432/db?sslmode=require")
        == "postgresql+psycopg://u:p@host:5432/db?sslmode=require"
    )
    assert (
        normalize_postgres_url("postgresql+psycopg://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )

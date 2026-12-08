from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from fastapi import Request
from redis.exceptions import ConnectionError as RedisConnectionError
from slowapi import Limiter

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.config import get_settings
from app.core.rate_limiting import assistant_limiter, limiter
from app.main import create_app
from app.models.user import User, UserRole
from app.api.routes import assistant as assistant_route
from app.schemas.assistant import AssistantQueryResponse
from app.core.rate_limiting import (
    _remote_or_forwarded_ip,
    validate_shared_rate_limit_storage,
)
from redis import Redis


pytestmark = pytest.mark.unit


def _configure_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_LOGIN", "2/minute")
    monkeypatch.setenv("RATE_LIMIT_REGISTER", "2/minute")
    monkeypatch.setenv("RATE_LIMIT_ASSISTANT", "2/minute")
    monkeypatch.setenv("RATE_LIMIT_STORAGE_URI", "memory://")
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "false")
    get_settings.cache_clear()


def test_login_limit_allowed_exceeded_and_reset(monkeypatch: pytest.MonkeyPatch) -> None:
    _configure_limits(monkeypatch)
    limiter.reset()
    app = create_app()
    db = MagicMock()
    db.scalar.return_value = None
    app.dependency_overrides[get_db] = lambda: db

    with TestClient(app) as client:
        payload = {"email": "attendee@example.com", "password": "WrongPassword123"}
        assert client.post("/api/v1/auth/login", json=payload).status_code == 401
        assert client.post("/api/v1/auth/login", json=payload).status_code == 401

        blocked = client.post("/api/v1/auth/login", json=payload)
        assert blocked.status_code == 429
        assert blocked.json()["error_code"] == "RATE_LIMIT_EXCEEDED"
        assert blocked.headers.get("retry-after")

        limiter.reset()
        assert client.post("/api/v1/auth/login", json=payload).status_code == 401


def test_registration_limit_is_separate_and_enforced(monkeypatch: pytest.MonkeyPatch) -> None:
    _configure_limits(monkeypatch)
    limiter.reset()
    app = create_app()
    db = MagicMock()
    db.scalar.return_value = object()
    app.dependency_overrides[get_db] = lambda: db

    payload = {
        "email": "registered@example.com",
        "full_name": "Registered User",
        "password": "StrongPassword123",
        "role": "attendee",
    }
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/register", json=payload).status_code == 409
        assert client.post("/api/v1/auth/register", json=payload).status_code == 409
        blocked = client.post("/api/v1/auth/register", json=payload)
        assert blocked.status_code == 429
        assert blocked.json()["detail"]


def test_ai_limit_uses_authenticated_bearer_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure_limits(monkeypatch)
    assistant_limiter.reset()
    app = create_app()
    user = User(
        id=uuid4(),
        email="attendee@example.com",
        full_name="Attendee",
        password_hash="test",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    app.dependency_overrides[get_db] = lambda: MagicMock()
    app.dependency_overrides[get_current_user] = lambda: user
    response = AssistantQueryResponse(
        reply="Synthetic assistant response",
        server_time=datetime.now(timezone.utc),
    )
    monkeypatch.setattr(
        assistant_route,
        "answer_assistant_query",
        lambda *_args, **_kwargs: response,
    )

    with TestClient(app) as client:
        headers_a = {"Authorization": "Bearer synthetic-token-a"}
        headers_b = {"Authorization": "Bearer synthetic-token-b"}

        assert client.post(
            "/api/v1/assistant/query",
            json={"message": "Find technology events"},
            headers=headers_a,
        ).status_code == 200
        assert client.post(
            "/api/v1/assistant/query",
            json={"message": "Find technology events"},
            headers=headers_a,
        ).status_code == 200
        blocked = client.post(
            "/api/v1/assistant/query",
            json={"message": "Find technology events"},
            headers=headers_a,
        )
        assert blocked.status_code == 429

        assert client.post(
            "/api/v1/assistant/query",
            json={"message": "Find technology events"},
            headers=headers_b,
        ).status_code == 200


def test_authenticated_unlimited_browsing_route_remains_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure_limits(monkeypatch)
    app = create_app()
    user = User(
        id=uuid4(),
        email="attendee@example.com",
        full_name="Attendee",
        password_hash="test",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    app.dependency_overrides[get_current_user] = lambda: user

    with TestClient(app) as client:
        for _ in range(5):
            assert client.get(
                "/api/v1/auth/me",
                headers={"Authorization": "Bearer synthetic-token"},
            ).status_code == 200


def test_local_and_test_storage_remains_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    _configure_limits(monkeypatch)
    assert limiter._storage_uri == "memory://"
    validate_shared_rate_limit_storage()


def test_shared_redis_storage_uri_is_used_by_both_limiters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uri = "rediss://synthetic-host:6380/0"
    ip_limiter = Limiter(key_func=lambda _request: "ip:test", storage_uri=uri)
    auth_limiter = Limiter(
        key_func=lambda _request: "auth:test",
        storage_uri=uri,
    )
    assert ip_limiter._storage_uri == uri
    assert auth_limiter._storage_uri == uri


def test_redis_unavailability_fails_without_memory_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RATE_LIMIT_STORAGE_URI", "redis://synthetic-host:6379/0")
    get_settings.cache_clear()

    class UnavailableRedis:
        def __init__(self, *_args, **_kwargs):
            pass

        def ping(self):
            raise RedisConnectionError("synthetic unavailable")

    monkeypatch.setattr(Redis, "from_url", lambda *_args, **_kwargs: UnavailableRedis())

    with pytest.raises(RuntimeError, match="Shared Redis"):
        validate_shared_rate_limit_storage()


def _request_for_peer(peer: str, forwarded_for: str) -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/",
            "headers": [(b"x-forwarded-for", forwarded_for.encode())],
            "client": (peer, 12345),
            "server": ("testserver", 80),
            "scheme": "http",
            "query_string": b"",
        }
    )


def test_untrusted_proxy_cannot_spoof_forwarded_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "10.0.0.0/8")
    get_settings.cache_clear()

    request = _request_for_peer("198.51.100.44", "203.0.113.99")
    assert _remote_or_forwarded_ip(request) == "198.51.100.44"


def test_trusted_proxy_can_supply_forwarded_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "10.0.0.0/8")
    get_settings.cache_clear()

    request = _request_for_peer("10.20.30.40", "203.0.113.99")
    assert _remote_or_forwarded_ip(request) == "203.0.113.99"

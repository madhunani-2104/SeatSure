from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.main import create_app
from app.models.booking import Booking, BookingStatus
from app.models.event import Event, EventStatus
from app.models.hold import HoldStatus, SeatHold
from app.models.user import User, UserRole
from app.schemas.event import EventCreateRequest
from app.services import inventory
from app.services.categories import infer_event_category, normalize_category
from app.services.serializers import resolve_hold_status, serialize_events, to_hold_out

pytestmark = pytest.mark.unit


def test_category_inference_and_normalization() -> None:
    assert (
        infer_event_category(
            "Synthwave Under the Stars: Live Electronic Concert",
            "An open-air evening",
            "Jayamahal Palace Grounds",
        )
        == "Music & Arts"
    )
    assert (
        infer_event_category("Hands-On PostgreSQL Concurrency & FastAPI Lab")
        == "Workshop"
    )
    assert (
        normalize_category("  Custom Track  ", title="Workshop") == "Custom Track"
    )
    assert (
        normalize_category("   ", title="Founders Roundtable 2026") == "Business"
    )


def test_resolve_hold_status_and_serializer_expiration() -> None:
    now = datetime.now(timezone.utc)
    overdue_hold = SeatHold(
        id=uuid4(),
        event_id=uuid4(),
        user_id=uuid4(),
        seat_count=2,
        status=HoldStatus.ACTIVE,
        expires_at=now - timedelta(seconds=5),
        created_at=now - timedelta(minutes=2),
    )
    assert resolve_hold_status(overdue_hold, now) == HoldStatus.EXPIRED
    hold_out = to_hold_out(overdue_hold, now=now)
    assert hold_out.status == HoldStatus.EXPIRED
    assert hold_out.server_time == now


def test_batched_availability_map_matches_events_in_two_queries() -> None:
    now = datetime.now(timezone.utc)
    ev1 = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="AI Summit",
        description="",
        venue="Hall 1",
        starts_at=now + timedelta(days=5),
        capacity=100,
        price_cents=4900,
        category="Technology",
        seating_mode="general",
        status=EventStatus.PUBLISHED,
        created_at=now,
    )
    ev2 = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Open Source Meetup",
        description="",
        venue="Hub",
        starts_at=now + timedelta(days=3),
        capacity=50,
        price_cents=0,
        category="Community",
        seating_mode="general",
        status=EventStatus.PUBLISHED,
        created_at=now,
    )

    db = MagicMock()
    db.execute.side_effect = [
        SimpleNamespace(all=lambda: [(ev1.id, 4)]),
        SimpleNamespace(all=lambda: [(ev1.id, 30), (ev2.id, 12)]),
    ]

    result = inventory.get_events_availability_map(db, [ev1, ev2], now=now)
    assert db.execute.call_count == 2
    assert result[ev1.id].active_holds == 4
    assert result[ev1.id].confirmed_bookings == 30
    assert result[ev1.id].available_seats == 66
    assert result[ev2.id].active_holds == 0
    assert result[ev2.id].confirmed_bookings == 12
    assert result[ev2.id].available_seats == 38

    assert inventory.get_events_availability_map(db, [], now=now) == {}


def test_serialize_events_uses_batched_availability(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(timezone.utc)
    ev = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Workshop Lab",
        description="",
        venue="Lab",
        starts_at=now + timedelta(days=2),
        capacity=40,
        price_cents=2900,
        status=EventStatus.PUBLISHED,
        created_at=now,
    )
    called = {"count": 0}

    def fake_batch(db, events, now=None):
        called["count"] += 1
        return {
            e.id: inventory.EventAvailability(
                capacity=e.capacity,
                active_holds=2,
                confirmed_bookings=8,
                available_seats=30,
            )
            for e in events
        }

    from app.services import serializers

    monkeypatch.setattr(serializers, "get_events_availability_map", fake_batch)
    items = serialize_events(MagicMock(), [ev], now=now)
    assert called["count"] == 1
    assert items[0].category == "Workshop"
    assert items[0].seating_mode == "general"
    assert items[0].availability.available_seats == 30


def test_openrouter_config_flag_and_event_create_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.llm_provider == "openrouter"
    assert settings.has_llm_configured is False

    app = create_app()
    organiser = User(
        id=uuid4(),
        email="org@example.com",
        full_name="Organiser",
        password_hash="hash",
        role=UserRole.ORGANISER,
        created_at=datetime.now(timezone.utc),
    )
    db = MagicMock()
    db.scalar.return_value = 0

    def fake_refresh(obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid4()
        if getattr(obj, "created_at", None) is None:
            obj.created_at = datetime.now(timezone.utc)

    db.refresh.side_effect = fake_refresh
    app.dependency_overrides[get_current_user] = lambda: organiser
    app.dependency_overrides[get_db] = lambda: db

    with TestClient(app) as client:
        res = client.post(
            "/api/v1/events",
            json={
                "title": "DevOps Bootcamp",
                "venue": "Studio A",
                "starts_at": (datetime.now(timezone.utc) + timedelta(days=5)).isoformat(),
                "capacity": 40,
                "price_cents": 2000,
                "seating_mode": "assigned",
            },
        )
        assert res.status_code == 201
        data = res.json()
        assert data["category"] == "Workshop"
        assert data["seating_mode"] == "assigned"
    app.dependency_overrides.clear()

    req = EventCreateRequest(
        title="Custom Conf",
        venue="Center",
        starts_at=datetime.now(timezone.utc) + timedelta(days=2),
        capacity=100,
        category="Conference",
    )
    assert req.category == "Conference"

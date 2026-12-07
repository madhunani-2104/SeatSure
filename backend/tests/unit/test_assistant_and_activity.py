from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import get_db
from app.main import create_app
from app.models.booking import Booking, BookingStatus
from app.models.event import Event, EventStatus
from app.models.user import User, UserRole
from app.schemas.event import EventAvailability
from app.services import assistant as assistant_service

pytestmark = pytest.mark.unit


def _fake_db_with_data(events: list[Event], holds: list, bookings: list[Booking]) -> MagicMock:
    db = MagicMock()
    db.scalars.side_effect = [
        SimpleNamespace(all=lambda: events),
        SimpleNamespace(all=lambda: holds),
        SimpleNamespace(all=lambda: bookings),
    ]
    return db


def test_assistant_requires_authentication() -> None:
    app = create_app()
    with TestClient(app) as client:
        res = client.post("/api/v1/assistant/query", json={"message": "Find tech events"})
        assert res.status_code == 401


def test_assistant_filters_real_events_by_category_and_min_seats(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    ev_tech = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Cloud & AI Summit",
        description="Software architecture conference",
        venue="Hall A",
        starts_at=datetime.now(timezone.utc) + timedelta(days=4),
        capacity=10,
        price_cents=1500,
        status=EventStatus.PUBLISHED,
        created_at=datetime.now(timezone.utc),
    )
    ev_music = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Midnight Jazz Night",
        description="Live acoustic concert",
        venue="Lounge B",
        starts_at=datetime.now(timezone.utc) + timedelta(days=6),
        capacity=2,
        price_cents=2500,
        status=EventStatus.PUBLISHED,
        created_at=datetime.now(timezone.utc),
    )

    def fake_avail(_db, event, now=None):
        avail = 5 if event.id == ev_tech.id else 2
        return EventAvailability(
            capacity=event.capacity,
            active_holds=0,
            confirmed_bookings=event.capacity - avail,
            available_seats=avail,
        )

    monkeypatch.setattr(assistant_service, "get_event_availability", fake_avail)

    db1 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_tech = assistant_service.answer_assistant_query(
        db1, current_user=user, message="Find technology events"
    )
    assert resp_tech.mode == "rule-based"
    assert resp_tech.llm_connected is False
    assert "No external LLM" in resp_tech.limitation_note
    assert [e.id for e in resp_tech.events] == [ev_tech.id]

    db2 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_seats = assistant_service.answer_assistant_query(
        db2, current_user=user, message="Show events with at least 3 seats available"
    )
    assert [e.id for e in resp_seats.events] == [ev_tech.id]

    db3 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_named = assistant_service.answer_assistant_query(
        db3, current_user=user, message="How many seats are available for Jazz Night?"
    )
    assert [e.id for e in resp_named.events] == [ev_music.id]
    assert "2 seat(s) available" in resp_named.reply

    db4 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_missing = assistant_service.answer_assistant_query(
        db4, current_user=user, message="How many seats are available for Phantom Opera?"
    )
    assert "could not find a published event matching" in resp_missing.reply.lower()

    db5 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_shortage = assistant_service.answer_assistant_query(
        db5, current_user=user, message="I want to book 4 seats for Jazz Night"
    )
    assert "only has 2 seat(s) available" in resp_shortage.reply

    # Multi-token match ranks the most specific event first even if both share "summit"
    ev_summit = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="General Summit",
        description="Community gathering",
        venue="Hall C",
        starts_at=datetime.now(timezone.utc) + timedelta(days=1),
        capacity=10,
        price_cents=0,
        status=EventStatus.PUBLISHED,
        created_at=datetime.now(timezone.utc),
    )
    db5b = _fake_db_with_data([ev_summit, ev_tech], [], [])
    resp_specific = assistant_service.answer_assistant_query(
        db5b, current_user=user, message="I want to book 8 seats for Cloud & AI Summit"
    )
    assert "Cloud & AI Summit" in resp_specific.reply
    assert "only has 5 seat(s) available" in resp_specific.reply

    db6 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_invalid_zero = assistant_service.answer_assistant_query(
        db6, current_user=user, message="I want to book 0 seats"
    )
    assert "between 1 and 50 seats" in resp_invalid_zero.reply

    db7 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_howto = assistant_service.answer_assistant_query(
        db7, current_user=user, message="How does booking work?"
    )
    assert "3 guaranteed steps" in resp_howto.reply


def test_assistant_rejects_empty_message_with_422() -> None:
    app = create_app()
    user = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: MagicMock()
    with TestClient(app) as client:
        res = client.post("/api/v1/assistant/query", json={"message": ""})
        assert res.status_code == 422
    app.dependency_overrides.clear()


def test_assistant_booking_intent_is_read_only_and_requires_confirmation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    ev = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="FastAPI Summit",
        description="Backend engineering",
        venue="Hall 1",
        starts_at=datetime.now(timezone.utc) + timedelta(days=2),
        capacity=10,
        price_cents=0,
        status=EventStatus.PUBLISHED,
        created_at=datetime.now(timezone.utc),
    )
    monkeypatch.setattr(
        assistant_service,
        "get_event_availability",
        lambda _db, _ev, now=None: EventAvailability(
            capacity=10, active_holds=0, confirmed_bookings=0, available_seats=10
        ),
    )

    db = _fake_db_with_data([ev], [], [])
    resp = assistant_service.answer_assistant_query(
        db, current_user=user, message="I want to book 2 seats"
    )
    assert "No seats have been locked yet" in resp.reply
    assert any(a.kind == "confirm_hold_intent" and a.seat_count == 2 for a in resp.actions)
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_organiser_activity_requires_organiser_role() -> None:
    app = create_app()
    attendee = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    app.dependency_overrides[get_current_user] = lambda: attendee
    app.dependency_overrides[get_db] = lambda: MagicMock()
    with TestClient(app) as client:
        res = client.get("/api/v1/events/mine/activity")
        assert res.status_code == 403
    app.dependency_overrides.clear()

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError
from app.main import create_app
from app.models.event import Event, EventStatus
from app.models.user import User, UserRole
from app.models.waitlist import WaitlistEntry, WaitlistStatus
from app.schemas.event import EventAvailability
from app.services import fairqueue, inventory
from app.services.serializers import to_waitlist_entry_out

pytestmark = pytest.mark.unit


def test_waitlist_entry_serializer_marks_overdue_offer_expired_and_computes_ahead() -> None:
    now = datetime.now(timezone.utc)
    waiting = WaitlistEntry(
        id=uuid4(),
        event_id=uuid4(),
        user_id=uuid4(),
        seat_count=2,
        status=WaitlistStatus.WAITING,
        created_at=now - timedelta(minutes=5),
    )
    out_wait = to_waitlist_entry_out(
        waiting, now=now, queue_position=3, total_waiting=5
    )
    assert out_wait.status == WaitlistStatus.WAITING
    assert out_wait.queue_position == 3
    assert out_wait.people_ahead == 2
    assert out_wait.total_waiting == 5

    overdue_offer = WaitlistEntry(
        id=uuid4(),
        event_id=uuid4(),
        user_id=uuid4(),
        seat_count=1,
        status=WaitlistStatus.OFFERED,
        offer_expires_at=now - timedelta(seconds=1),
        created_at=now - timedelta(minutes=10),
    )
    out_exp = to_waitlist_entry_out(overdue_offer, now=now)
    assert out_exp.status == WaitlistStatus.EXPIRED
    assert out_exp.queue_position is None


def test_join_waitlist_rejects_when_seats_are_directly_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    event = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Open Event",
        description="",
        venue="Hall",
        starts_at=datetime.now(timezone.utc) + timedelta(days=2),
        capacity=10,
        price_cents=0,
        seating_mode="general",
        status=EventStatus.PUBLISHED,
    )
    db = MagicMock()
    db.scalar.return_value = event
    monkeypatch.setattr(inventory, "expire_event_holds_in_tx", lambda *a, **kw: 0)
    monkeypatch.setattr(
        inventory,
        "get_event_availability",
        lambda *a, **kw: EventAvailability(
            capacity=10, active_holds=0, confirmed_bookings=5, available_seats=5
        ),
    )

    with pytest.raises(ConflictError) as exc:
        fairqueue.join_waitlist(db, user_id=uuid4(), event_id=event.id, seat_count=2)
    assert exc.value.error_code == "SEATS_AVAILABLE_DIRECTLY"


def test_accept_waitlist_enforces_ownership_and_missing_idempotency_key() -> None:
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
        res_422 = client.post(f"/api/v1/waitlist/{uuid4()}/accept")
        assert res_422.status_code == 422
    app.dependency_overrides.clear()

    other_entry = WaitlistEntry(
        id=uuid4(),
        event_id=uuid4(),
        user_id=uuid4(),
        seat_count=1,
        status=WaitlistStatus.OFFERED,
        offered_hold_id=uuid4(),
    )
    db = MagicMock()
    db.scalar.return_value = other_entry
    with pytest.raises(ForbiddenError) as exc:
        fairqueue.accept_waitlist_offer(
            db, user_id=user.id, entry_id=other_entry.id, idempotency_key="k1"
        )
    assert exc.value.error_code == "NOT_WAITLIST_OWNER"

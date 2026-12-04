from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, GoneError
from app.main import create_app
from app.models.booking import Booking, BookingStatus
from app.models.event import Event, EventStatus
from app.models.hold import HoldStatus, SeatHold
from app.models.idempotency import IdempotencyRecord
from app.models.user import User, UserRole
from app.schemas.event import EventUpdateRequest
from app.services import inventory

pytestmark = pytest.mark.unit


def _make_fake_session() -> MagicMock:
    db = MagicMock()
    db.commit = MagicMock()
    db.rollback = MagicMock()
    db.refresh = MagicMock()
    db.flush = MagicMock()
    db.add = MagicMock()
    return db


def test_confirm_hold_replays_matching_idempotency_record() -> None:
    user_id = uuid4()
    hold_id = uuid4()
    booking_id = uuid4()
    req_hash = inventory.compute_confirm_request_hash(user_id, hold_id)

    record = IdempotencyRecord(
        id=uuid4(),
        user_id=user_id,
        idempotency_key="retry-key-1",
        operation="confirm_hold",
        request_hash=req_hash,
        booking_id=booking_id,
        response_status=201,
    )
    existing_booking = Booking(
        id=booking_id,
        event_id=uuid4(),
        user_id=user_id,
        hold_id=hold_id,
        seat_count=2,
        status=BookingStatus.CONFIRMED,
        idempotency_key="retry-key-1",
    )

    db = _make_fake_session()
    db.scalar.return_value = record
    db.get.return_value = existing_booking

    booking, is_replay = inventory.confirm_hold(
        db,
        user_id=user_id,
        hold_id=hold_id,
        idempotency_key="retry-key-1",
    )
    assert is_replay is True
    assert booking.id == booking_id
    db.add.assert_not_called()


def test_confirm_hold_rejects_idempotency_key_reuse_for_different_hold() -> None:
    user_id = uuid4()
    hold_a = uuid4()
    hold_b = uuid4()
    record = IdempotencyRecord(
        id=uuid4(),
        user_id=user_id,
        idempotency_key="shared-key",
        operation="confirm_hold",
        request_hash=inventory.compute_confirm_request_hash(user_id, hold_a),
        booking_id=uuid4(),
        response_status=201,
    )

    db = _make_fake_session()
    db.scalar.return_value = record

    with pytest.raises(ConflictError) as exc_info:
        inventory.confirm_hold(
            db,
            user_id=user_id,
            hold_id=hold_b,
            idempotency_key="shared-key",
        )
    assert exc_info.value.error_code == "IDEMPOTENCY_KEY_REUSED"


def test_confirm_hold_enforces_ownership() -> None:
    owner_id = uuid4()
    attacker_id = uuid4()
    event_id = uuid4()
    hold_id = uuid4()

    event = Event(
        id=event_id,
        organiser_id=uuid4(),
        title="Dev Summit",
        description="",
        venue="Hall 1",
        starts_at=datetime.now(timezone.utc) + timedelta(days=2),
        capacity=10,
        price_cents=0,
        status=EventStatus.PUBLISHED,
    )
    hold = SeatHold(
        id=hold_id,
        event_id=event_id,
        user_id=owner_id,
        seat_count=1,
        status=HoldStatus.ACTIVE,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=2),
    )

    db = _make_fake_session()
    # 1st scalar: idempotency check -> None
    # 2nd scalar: hold_meta lookup -> hold
    # 3rd scalar: lock_event_for_update -> event
    # 4th scalar: re-check idempotency -> None
    # 5th scalar: lock hold -> hold
    db.scalar.side_effect = [None, hold, event, None, hold]

    with pytest.raises(ForbiddenError) as exc_info:
        inventory.confirm_hold(
            db,
            user_id=attacker_id,
            hold_id=hold_id,
            idempotency_key="attacker-key",
        )
    assert exc_info.value.error_code == "NOT_HOLD_OWNER"
    db.rollback.assert_called_once()


def test_confirm_hold_expires_overdue_hold_and_raises_gone() -> None:
    user_id = uuid4()
    event_id = uuid4()
    hold_id = uuid4()

    event = Event(
        id=event_id,
        organiser_id=uuid4(),
        title="Dev Summit",
        description="",
        venue="Hall 1",
        starts_at=datetime.now(timezone.utc) + timedelta(days=2),
        capacity=10,
        price_cents=0,
        status=EventStatus.PUBLISHED,
    )
    hold = SeatHold(
        id=hold_id,
        event_id=event_id,
        user_id=user_id,
        seat_count=2,
        status=HoldStatus.ACTIVE,
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=5),
    )

    db = _make_fake_session()
    db.scalar.side_effect = [None, hold, event, None, hold]

    with pytest.raises(GoneError) as exc_info:
        inventory.confirm_hold(
            db,
            user_id=user_id,
            hold_id=hold_id,
            idempotency_key="expired-key",
        )
    assert exc_info.value.error_code == "HOLD_EXPIRED"
    assert hold.status == HoldStatus.EXPIRED
    db.commit.assert_called_once()


def test_cancel_booking_enforces_ownership_and_prevents_double_cancel() -> None:
    owner_id = uuid4()
    other_id = uuid4()
    event_id = uuid4()
    booking_id = uuid4()

    event = Event(
        id=event_id,
        organiser_id=uuid4(),
        title="AI Expo",
        description="",
        venue="Hall 2",
        starts_at=datetime.now(timezone.utc) + timedelta(days=2),
        capacity=20,
        price_cents=0,
        status=EventStatus.PUBLISHED,
    )
    booking = Booking(
        id=booking_id,
        event_id=event_id,
        user_id=owner_id,
        hold_id=uuid4(),
        seat_count=3,
        status=BookingStatus.CANCELLED,
        idempotency_key="key-1",
    )

    db = _make_fake_session()
    db.scalar.side_effect = [booking, event, booking]

    with pytest.raises(ForbiddenError) as exc_forbidden:
        inventory.cancel_booking(db, user_id=other_id, booking_id=booking_id)
    assert exc_forbidden.value.error_code == "NOT_BOOKING_OWNER"

    db.scalar.side_effect = [booking, event, booking]
    with pytest.raises(ConflictError) as exc_conflict:
        inventory.cancel_booking(db, user_id=owner_id, booking_id=booking_id)
    assert exc_conflict.value.error_code == "BOOKING_ALREADY_CANCELLED"


def test_update_event_blocks_non_organiser_and_capacity_underflow(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    organiser_id = uuid4()
    stranger_id = uuid4()
    event_id = uuid4()
    event = Event(
        id=event_id,
        organiser_id=organiser_id,
        title="Cloud Day",
        description="",
        venue="Center",
        starts_at=datetime.now(timezone.utc) + timedelta(days=5),
        capacity=10,
        price_cents=0,
        status=EventStatus.PUBLISHED,
    )

    db = _make_fake_session()
    db.scalar.return_value = event
    with pytest.raises(ForbiddenError) as exc_perm:
        inventory.update_event(
            db,
            organiser_id=stranger_id,
            event_id=event_id,
            payload=EventUpdateRequest(title="Hijacked"),
        )
    assert exc_perm.value.error_code == "NOT_EVENT_ORGANISER"

    monkeypatch.setattr(inventory, "expire_event_holds_in_tx", lambda *a, **kw: 0)
    monkeypatch.setattr(
        inventory,
        "get_event_availability",
        lambda *a, **kw: SimpleNamespace(
            capacity=10, active_holds=3, confirmed_bookings=5, available_seats=2
        ),
    )
    db.scalar.return_value = event
    with pytest.raises(ConflictError) as exc_cap:
        inventory.update_event(
            db,
            organiser_id=organiser_id,
            event_id=event_id,
            payload=EventUpdateRequest(capacity=7),
        )
    assert exc_cap.value.error_code == "CAPACITY_BELOW_COMMITTED"


def test_http_routes_auth_and_header_validation() -> None:
    app = create_app()
    attendee = User(
        id=uuid4(),
        email="attendee@example.com",
        full_name="Attendee User",
        password_hash="hash",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )

    with TestClient(app) as client:
        # Unauthenticated request rejected with 401
        resp_unauth = client.get("/api/v1/events")
        assert resp_unauth.status_code == 401

        # Authenticated attendee cannot create an event -> 403
        app.dependency_overrides[get_current_user] = lambda: attendee
        app.dependency_overrides[get_db] = lambda: _make_fake_session()
        resp_forbidden = client.post(
            "/api/v1/events",
            json={
                "title": "Unauthorized Event",
                "venue": "Main Hall",
                "starts_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
                "capacity": 10,
            },
        )
        assert resp_forbidden.status_code == 403

        # Missing Idempotency-Key header on hold confirmation -> 422
        resp_missing_key = client.post(f"/api/v1/holds/{uuid4()}/confirm")
        assert resp_missing_key.status_code == 422
        app.dependency_overrides.clear()


def test_create_hold_rejects_insufficient_seats_and_cancelled_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    event_id = uuid4()
    published_event = Event(
        id=event_id,
        organiser_id=uuid4(),
        title="Summit",
        description="",
        venue="Hall",
        starts_at=datetime.now(timezone.utc) + timedelta(days=3),
        capacity=5,
        price_cents=0,
        status=EventStatus.PUBLISHED,
    )
    cancelled_event = Event(
        id=event_id,
        organiser_id=uuid4(),
        title="Cancelled Summit",
        description="",
        venue="Hall",
        starts_at=datetime.now(timezone.utc) + timedelta(days=3),
        capacity=5,
        price_cents=0,
        status=EventStatus.CANCELLED,
    )

    db = _make_fake_session()
    db.scalar.return_value = cancelled_event
    with pytest.raises(ConflictError) as exc_cancelled:
        inventory.create_hold(
            db,
            user_id=user_id,
            event_id=event_id,
            seat_count=1,
            hold_duration_seconds=120,
        )
    assert exc_cancelled.value.error_code == "EVENT_CANCELLED"

    monkeypatch.setattr(inventory, "expire_event_holds_in_tx", lambda *a, **kw: 0)
    monkeypatch.setattr(
        inventory,
        "get_event_availability",
        lambda *a, **kw: SimpleNamespace(
            capacity=5, active_holds=2, confirmed_bookings=2, available_seats=1
        ),
    )
    db.scalar.return_value = published_event
    with pytest.raises(ConflictError) as exc_seats:
        inventory.create_hold(
            db,
            user_id=user_id,
            event_id=event_id,
            seat_count=2,
            hold_duration_seconds=120,
        )
    assert exc_seats.value.error_code == "INSUFFICIENT_SEATS"


def test_release_hold_enforces_ownership_and_expires_overdue() -> None:
    owner_id = uuid4()
    other_id = uuid4()
    event_id = uuid4()
    hold_id = uuid4()
    event = Event(
        id=event_id,
        organiser_id=uuid4(),
        title="Expo",
        description="",
        venue="Hall",
        starts_at=datetime.now(timezone.utc) + timedelta(days=3),
        capacity=10,
        price_cents=0,
        status=EventStatus.PUBLISHED,
    )
    hold = SeatHold(
        id=hold_id,
        event_id=event_id,
        user_id=owner_id,
        seat_count=2,
        status=HoldStatus.ACTIVE,
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=10),
    )

    db = _make_fake_session()
    db.scalar.side_effect = [hold, event, hold]
    with pytest.raises(ForbiddenError) as exc_owner:
        inventory.release_hold(db, user_id=other_id, hold_id=hold_id)
    assert exc_owner.value.error_code == "NOT_HOLD_OWNER"

    db.scalar.side_effect = [hold, event, hold]
    with pytest.raises(GoneError) as exc_expired:
        inventory.release_hold(db, user_id=owner_id, hold_id=hold_id)
    assert exc_expired.value.error_code == "HOLD_EXPIRED"
    assert hold.status == HoldStatus.EXPIRED
    db.commit.assert_called_once()


def test_http_confirm_returns_201_then_200_on_idempotent_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = create_app()
    user = User(
        id=uuid4(),
        email="buyer@example.com",
        full_name="Buyer User",
        password_hash="hash",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    event_id = uuid4()
    hold_id = uuid4()
    booking = Booking(
        id=uuid4(),
        event_id=event_id,
        user_id=user.id,
        hold_id=hold_id,
        seat_count=2,
        status=BookingStatus.CONFIRMED,
        idempotency_key="http-idem-1",
        created_at=datetime.now(timezone.utc),
    )
    event = Event(
        id=event_id,
        organiser_id=uuid4(),
        title="AI Conf",
        description="",
        venue="Hall Z",
        starts_at=datetime.now(timezone.utc) + timedelta(days=5),
        capacity=20,
        price_cents=1500,
        status=EventStatus.PUBLISHED,
    )

    db = _make_fake_session()
    db.get.return_value = event
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db

    calls = {"n": 0}

    def fake_confirm_hold(*args, **kwargs):
        calls["n"] += 1
        return booking, calls["n"] > 1

    monkeypatch.setattr("app.api.routes.holds.confirm_hold", fake_confirm_hold)

    with TestClient(app) as client:
        r1 = client.post(
            f"/api/v1/holds/{hold_id}/confirm",
            headers={"Idempotency-Key": "http-idem-1"},
        )
        assert r1.status_code == 201
        assert r1.json()["idempotent_replay"] is False

        r2 = client.post(
            f"/api/v1/holds/{hold_id}/confirm",
            headers={"Idempotency-Key": "http-idem-1"},
        )
        assert r2.status_code == 200
        assert r2.json()["idempotent_replay"] is True
        assert r2.json()["id"] == r1.json()["id"]

    app.dependency_overrides.clear()

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import ConflictError, ForbiddenError, GoneError
from app.core.security import hash_password
from app.models.booking import Booking, BookingStatus
from app.models.event import Event, EventStatus
from app.models.hold import HoldStatus, SeatHold
from app.models.user import User, UserRole
from app.schemas.event import EventUpdateRequest
from app.services.inventory import (
    cancel_booking,
    confirm_hold,
    create_hold,
    expire_stale_holds,
    get_event_availability,
    release_hold,
    update_event,
)

pytestmark = pytest.mark.postgres


def _seed_user(
    db: Session, *, email: str, role: UserRole = UserRole.ATTENDEE
) -> User:
    user = User(
        email=email,
        full_name=email.split("@")[0].title(),
        password_hash=hash_password("TestPassword123!"),
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _seed_event(db: Session, *, organiser_id: UUID, capacity: int) -> Event:
    event = Event(
        organiser_id=organiser_id,
        title="SeatSure Concurrency Summit",
        description="Real PostgreSQL locking test event",
        venue="Hall A",
        starts_at=datetime.now(timezone.utc) + timedelta(days=7),
        capacity=capacity,
        price_cents=2500,
        status=EventStatus.PUBLISHED,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def _verify_reconciliation(db: Session, event_id: UUID) -> tuple[int, int, int, int]:
    event = db.get(Event, event_id)
    assert event is not None
    now = datetime.now(timezone.utc)
    active_holds = int(
        db.scalar(
            select(func.coalesce(func.sum(SeatHold.seat_count), 0)).where(
                SeatHold.event_id == event_id,
                SeatHold.status == HoldStatus.ACTIVE,
                SeatHold.expires_at > now,
            )
        )
        or 0
    )
    confirmed_bookings = int(
        db.scalar(
            select(func.coalesce(func.sum(Booking.seat_count), 0)).where(
                Booking.event_id == event_id,
                Booking.status == BookingStatus.CONFIRMED,
            )
        )
        or 0
    )
    availability = get_event_availability(db, event, now=now)
    assert availability.active_holds == active_holds
    assert availability.confirmed_bookings == confirmed_bookings
    assert (
        availability.available_seats
        == event.capacity - active_holds - confirmed_bookings
    )
    assert availability.available_seats >= 0
    return (
        event.capacity,
        active_holds,
        confirmed_bookings,
        availability.available_seats,
    )


def test_concurrent_requests_competing_for_last_seat(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        organiser = _seed_user(db, email="org@seatsure.dev", role=UserRole.ORGANISER)
        event = _seed_event(db, organiser_id=organiser.id, capacity=1)
        users = [
            _seed_user(db, email=f"racer{i}@seatsure.dev") for i in range(10)
        ]

    def attempt_hold(user_id: UUID) -> str:
        with pg_session_factory() as db:
            try:
                hold = create_hold(
                    db,
                    user_id=user_id,
                    event_id=event.id,
                    seat_count=1,
                    hold_duration_seconds=120,
                )
                return f"ok:{hold.id}"
            except ConflictError:
                return "conflict"

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(attempt_hold, [u.id for u in users]))

    successes = [r for r in results if r.startswith("ok:")]
    conflicts = [r for r in results if r == "conflict"]
    assert len(successes) == 1
    assert len(conflicts) == 9

    with pg_session_factory() as db:
        cap, active, confirmed, avail = _verify_reconciliation(db, event.id)
        assert (cap, active, confirmed, avail) == (1, 1, 0, 0)


def test_multiple_users_booking_simultaneously_no_oversell(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        organiser = _seed_user(db, email="org2@seatsure.dev", role=UserRole.ORGANISER)
        event = _seed_event(db, organiser_id=organiser.id, capacity=5)
        users = [
            _seed_user(db, email=f"buyer{i}@seatsure.dev") for i in range(12)
        ]

    def hold_and_confirm(idx_user: tuple[int, UUID]) -> int:
        idx, user_id = idx_user
        with pg_session_factory() as db:
            try:
                hold = create_hold(
                    db,
                    user_id=user_id,
                    event_id=event.id,
                    seat_count=2,
                    hold_duration_seconds=120,
                )
                booking, _ = confirm_hold(
                    db,
                    user_id=user_id,
                    hold_id=hold.id,
                    idempotency_key=f"multi-{idx}",
                )
                return booking.seat_count
            except ConflictError:
                return 0

    with ThreadPoolExecutor(max_workers=12) as pool:
        booked_counts = list(
            pool.map(hold_and_confirm, [(i, u.id) for i, u in enumerate(users)])
        )

    assert sum(booked_counts) == 4  # capacity 5 with 2-seat requests -> max 2 bookings (4 seats)

    with pg_session_factory() as db:
        cap, active, confirmed, avail = _verify_reconciliation(db, event.id)
        assert (cap, active, confirmed, avail) == (5, 0, 4, 1)


def test_concurrent_and_sequential_idempotent_confirmations(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        organiser = _seed_user(db, email="org3@seatsure.dev", role=UserRole.ORGANISER)
        user = _seed_user(db, email="retry@seatsure.dev")
        event = _seed_event(db, organiser_id=organiser.id, capacity=10)
        hold1 = create_hold(
            db, user_id=user.id, event_id=event.id, seat_count=3, hold_duration_seconds=120
        )
        hold2 = create_hold(
            db, user_id=user.id, event_id=event.id, seat_count=2, hold_duration_seconds=120
        )

    def confirm_retry(_: int) -> tuple[UUID, bool]:
        with pg_session_factory() as db:
            booking, replay = confirm_hold(
                db,
                user_id=user.id,
                hold_id=hold1.id,
                idempotency_key="idem-same-key",
            )
            return booking.id, replay

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(confirm_retry, range(8)))

    booking_ids = {b_id for b_id, _ in outcomes}
    assert len(booking_ids) == 1
    assert sum(1 for _, replay in outcomes if replay is False) == 1

    # Reusing same idempotency key for a different hold must be rejected.
    with pg_session_factory() as db:
        with pytest.raises(ConflictError) as exc_info:
            confirm_hold(
                db,
                user_id=user.id,
                hold_id=hold2.id,
                idempotency_key="idem-same-key",
            )
        assert exc_info.value.error_code == "IDEMPOTENCY_KEY_REUSED"

        booking_count = db.scalar(
            select(func.count(Booking.id)).where(Booking.user_id == user.id)
        )
        assert booking_count == 1
        _verify_reconciliation(db, event.id)


def test_expired_hold_releases_seats_lazily_and_via_worker(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        organiser = _seed_user(db, email="org4@seatsure.dev", role=UserRole.ORGANISER)
        user1 = _seed_user(db, email="u1@seatsure.dev")
        user2 = _seed_user(db, email="u2@seatsure.dev")
        event = _seed_event(db, organiser_id=organiser.id, capacity=4)

        expired_hold = SeatHold(
            event_id=event.id,
            user_id=user1.id,
            seat_count=4,
            status=HoldStatus.ACTIVE,
            expires_at=datetime.now(timezone.utc) - timedelta(seconds=10),
        )
        db.add(expired_hold)
        db.commit()
        db.refresh(expired_hold)

        # Lazy exclusion allows availability check & user2 hold immediately.
        avail = get_event_availability(db, event)
        assert avail.available_seats == 4

        with pytest.raises(GoneError):
            confirm_hold(
                db,
                user_id=user1.id,
                hold_id=expired_hold.id,
                idempotency_key="too-late",
            )

        db.refresh(expired_hold)
        assert expired_hold.status == HoldStatus.EXPIRED

        # Also test background worker sweep on another overdue hold.
        overdue_hold = SeatHold(
            event_id=event.id,
            user_id=user2.id,
            seat_count=3,
            status=HoldStatus.ACTIVE,
            expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
        )
        db.add(overdue_hold)
        db.commit()

        swept = expire_stale_holds(db)
        assert swept == 1
        db.refresh(overdue_hold)
        assert overdue_hold.status == HoldStatus.EXPIRED
        cap, active, confirmed, available = _verify_reconciliation(db, event.id)
        assert (cap, active, confirmed, available) == (4, 0, 0, 4)


def test_unauthorized_user_cannot_modify_other_users_resources(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        organiser = _seed_user(db, email="org5@seatsure.dev", role=UserRole.ORGANISER)
        alice = _seed_user(db, email="alice@seatsure.dev")
        bob = _seed_user(db, email="bob@seatsure.dev")
        event = _seed_event(db, organiser_id=organiser.id, capacity=10)

        hold = create_hold(
            db, user_id=alice.id, event_id=event.id, seat_count=2, hold_duration_seconds=120
        )

        with pytest.raises(ForbiddenError):
            confirm_hold(db, user_id=bob.id, hold_id=hold.id, idempotency_key="bob-k")

        with pytest.raises(ForbiddenError):
            release_hold(db, user_id=bob.id, hold_id=hold.id)

        booking, _ = confirm_hold(
            db, user_id=alice.id, hold_id=hold.id, idempotency_key="alice-k"
        )

        with pytest.raises(ForbiddenError):
            cancel_booking(db, user_id=bob.id, booking_id=booking.id)

        with pytest.raises(ForbiddenError):
            update_event(
                db,
                organiser_id=bob.id,
                event_id=event.id,
                payload=EventUpdateRequest(title="Hacked"),
            )

        _verify_reconciliation(db, event.id)


def test_booking_cancellation_and_full_inventory_reconciliation(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        organiser = _seed_user(db, email="org6@seatsure.dev", role=UserRole.ORGANISER)
        u1 = _seed_user(db, email="c1@seatsure.dev")
        u2 = _seed_user(db, email="c2@seatsure.dev")
        event = _seed_event(db, organiser_id=organiser.id, capacity=10)

        h1 = create_hold(
            db, user_id=u1.id, event_id=event.id, seat_count=4, hold_duration_seconds=120
        )
        h2 = create_hold(
            db, user_id=u2.id, event_id=event.id, seat_count=3, hold_duration_seconds=120
        )
        h3 = create_hold(
            db, user_id=u1.id, event_id=event.id, seat_count=2, hold_duration_seconds=120
        )

        b1, _ = confirm_hold(
            db, user_id=u1.id, hold_id=h1.id, idempotency_key="c1-confirm"
        )
        release_hold(db, user_id=u2.id, hold_id=h2.id)
        # State now: capacity=10, confirmed=4 (b1), active_hold=2 (h3), released=3 (h2) -> avail=4
        assert _verify_reconciliation(db, event.id) == (10, 2, 4, 4)

        cancel_booking(db, user_id=u1.id, booking_id=b1.id)
        # Double cancel must fail without double-releasing
        with pytest.raises(ConflictError):
            cancel_booking(db, user_id=u1.id, booking_id=b1.id)

        # State now: capacity=10, confirmed=0, active_hold=2 (h3) -> avail=8
        assert _verify_reconciliation(db, event.id) == (10, 2, 0, 8)

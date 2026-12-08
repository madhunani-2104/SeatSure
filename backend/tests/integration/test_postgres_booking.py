from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import ConflictError, ForbiddenError, GoneError, NotFoundError
from app.core.security import hash_password
from app.models.booking import Booking, BookingStatus
from app.models.event import Event, EventStatus
from app.models.group import GroupBooking, GroupBookingStatus, GroupMember, GroupMemberStatus
from app.models.hold import HoldStatus, SeatHold
from app.models.seat import EventSeat, SeatAllocation, SeatAllocationStatus
from app.models.user import User, UserRole
from app.models.waitlist import WaitlistEntry, WaitlistStatus
from app.schemas.event import EventUpdateRequest
from app.schemas.group import GroupCreateRequest
from app.schemas.seat import SeatMapConfigureRequest
from app.seed import seed_demo_data
from app.services.assistant import answer_assistant_query
from app.services.fairqueue import (
    accept_waitlist_offer,
    get_event_waitlist_summary,
    join_waitlist,
    leave_or_decline_waitlist,
)
from app.services.group_bookings import (
    cancel_group_booking,
    claim_group_seat,
    confirm_group_member_seat,
    create_group_booking,
    get_group_detail,
    invite_member_to_group,
    join_group_by_token,
    preview_group_invite,
    release_group_seat_claim,
    remove_group_member,
    rotate_group_invite_token,
)
from app.services.insights import build_organiser_insights
from app.services.inventory import (
    cancel_booking,
    configure_event_seat_map,
    confirm_hold,
    create_hold,
    expire_stale_holds,
    get_event_availability,
    get_events_availability_map,
    release_hold,
    toggle_event_seat_disabled,
    update_event,
)
from app.services.seat_intelligence import (
    build_event_seat_map_response,
    ensure_event_seats_generated,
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


def test_assistant_queries_live_postgres_without_mutating_inventory(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        organiser = _seed_user(db, email="org_ai@seatsure.dev", role=UserRole.ORGANISER)
        alice = _seed_user(db, email="alice_ai@seatsure.dev")
        bob = _seed_user(db, email="bob_ai@seatsure.dev")
        event = _seed_event(db, organiser_id=organiser.id, capacity=6)

        h_alice = create_hold(
            db, user_id=alice.id, event_id=event.id, seat_count=2, hold_duration_seconds=120
        )
        confirm_hold(
            db, user_id=alice.id, hold_id=h_alice.id, idempotency_key="ai-alice-1"
        )

        # Bob asks for events with at least 3 seats and his own bookings.
        resp_avail = answer_assistant_query(
            db, current_user=bob, message="Show events with at least 3 seats available"
        )
        assert resp_avail.mode == "rule-based"
        assert resp_avail.llm_connected is False
        assert len(resp_avail.events) == 1
        assert resp_avail.events[0].availability.available_seats == 4

        # Real-time hold reduces assistant-reported availability immediately.
        h_bob = create_hold(
            db, user_id=bob.id, event_id=event.id, seat_count=3, hold_duration_seconds=120
        )
        resp_after_hold = answer_assistant_query(
            db,
            current_user=bob,
            message="How many seats are available for this event?",
            current_event_id=event.id,
        )
        assert "1 seat(s) available" in resp_after_hold.reply
        assert resp_after_hold.events[0].availability.active_holds == 3

        # Asking for more seats than currently available responds honestly.
        resp_over = answer_assistant_query(
            db,
            current_user=bob,
            message="I want to book 4 seats for SeatSure Concurrency Summit",
        )
        assert "only has 1 seat(s) available" in resp_over.reply

        # Releasing the hold restores assistant-reported availability immediately.
        release_hold(db, user_id=bob.id, hold_id=h_bob.id)
        resp_after_release = answer_assistant_query(
            db,
            current_user=bob,
            message="How many seats are available for SeatSure Concurrency Summit?",
        )
        assert "4 seat(s) available" in resp_after_release.reply

        # Unavailable / nonexistent event returns honest not-found message.
        resp_missing = answer_assistant_query(
            db,
            current_user=bob,
            message="How many seats are available for Nonexistent Symphony?",
        )
        assert "could not find a published event matching" in resp_missing.reply.lower()

        resp_bob_bookings = answer_assistant_query(
            db, current_user=bob, message="Show my upcoming bookings"
        )
        assert resp_bob_bookings.bookings == []
        assert resp_bob_bookings.holds == []

        resp_alice_bookings = answer_assistant_query(
            db, current_user=alice, message="Show my upcoming bookings"
        )
        assert len(resp_alice_bookings.bookings) == 1
        assert resp_alice_bookings.bookings[0].seat_count == 2

        # Confirm inventory was untouched by assistant queries.
        assert _verify_reconciliation(db, event.id) == (6, 0, 2, 4)


def test_seed_demo_data_is_idempotent_and_non_destructive(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        existing_org = _seed_user(db, email="existing_owner@seatsure.dev", role=UserRole.ORGANISER)
        existing_event = _seed_event(db, organiser_id=existing_org.id, capacity=9)

        first_run = seed_demo_data(db, demo_password="TestSeedPassword123!")
        assert first_run == {
            "users_created": 3,
            "events_created": 8,
            "bookings_created": 13,
            "holds_created": 1,
        }

        second_run = seed_demo_data(db, demo_password="TestSeedPassword123!")
        assert second_run == {
            "users_created": 0,
            "events_created": 0,
            "bookings_created": 0,
            "holds_created": 0,
        }

        # Existing non-demo event & user must remain intact.
        assert db.get(User, existing_org.id) is not None
        assert db.get(Event, existing_event.id) is not None
        assert _verify_reconciliation(db, existing_event.id) == (9, 0, 0, 9)

        all_events = list(db.scalars(select(Event)).all())
        assert len(all_events) == 9
        for ev in all_events:
            _verify_reconciliation(db, ev.id)

        # Verify batched availability query matches single-event calculation across all 9 events
        batched = get_events_availability_map(db, all_events)
        assert len(batched) == len(all_events)
        for ev in all_events:
            single = get_event_availability(db, ev)
            assert batched[ev.id] == single


def test_persisted_category_seating_mode_and_advisory_expiry(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        org = _seed_user(db, email="org_p1@seatsure.dev", role=UserRole.ORGANISER)
        att = _seed_user(db, email="att_p1@seatsure.dev", role=UserRole.ATTENDEE)
        ev = Event(
            organiser_id=org.id,
            title="Live Jazz Showcase",
            description="Evening concert",
            venue="Stage 1",
            starts_at=datetime.now(timezone.utc) + timedelta(days=5),
            capacity=40,
            price_cents=3500,
            category="Music & Arts",
            seating_mode="assigned",
            status=EventStatus.PUBLISHED,
        )
        db.add(ev)
        db.commit()
        db.refresh(ev)

        assert ev.category == "Music & Arts"
        assert ev.seating_mode == "assigned"

        hold = create_hold(
            db,
            user_id=att.id,
            event_id=ev.id,
            seat_count=3,
            hold_duration_seconds=60,
        )
        hold.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
        db.commit()

        expired = expire_stale_holds(db)
        assert expired == 1
        assert _verify_reconciliation(db, ev.id) == (40, 0, 0, 40)


def test_concurrent_users_competing_for_same_assigned_seat(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        org = _seed_user(db, email="seat_org@seatsure.dev", role=UserRole.ORGANISER)
        users = [_seed_user(db, email=f"seat_racer{i}@seatsure.dev") for i in range(6)]
        event = Event(
            organiser_id=org.id,
            title="Assigned Concurrency Test",
            description="",
            venue="Main Room",
            starts_at=datetime.now(timezone.utc) + timedelta(days=5),
            capacity=40,
            price_cents=3000,
            category="Workshop",
            seating_mode="assigned",
            layout_rows=5,
            layout_cols=8,
            status=EventStatus.PUBLISHED,
        )
        db.add(event)
        db.flush()
        seats = ensure_event_seats_generated(db, event, layout_rows=5, layout_cols=8)
        db.commit()
        target_seat_id = seats[0].id
        other_seat_id = seats[1].id

    def attempt_hold_same_seat(uid: UUID) -> str:
        with pg_session_factory() as thread_db:
            try:
                create_hold(
                    thread_db,
                    user_id=uid,
                    event_id=event.id,
                    seat_ids=[target_seat_id, other_seat_id],
                    hold_duration_seconds=120,
                )
                return "HELD"
            except ConflictError as exc:
                return exc.error_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(attempt_hold_same_seat, [u.id for u in users]))

    assert outcomes.count("HELD") == 1
    assert outcomes.count("SEAT_ALREADY_RESERVED") == 5

    with pg_session_factory() as db:
        assert _verify_reconciliation(db, event.id) == (40, 2, 0, 38)
        active_allocs = list(
            db.scalars(
                select(SeatAllocation).where(
                    SeatAllocation.event_id == event.id,
                    SeatAllocation.status == SeatAllocationStatus.HELD,
                )
            ).all()
        )
        assert {a.seat_id for a in active_allocs} == {target_seat_id, other_seat_id}


def test_assigned_seat_lifecycle_expiry_confirm_cancel_disable_and_legacy_compat(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        org = _seed_user(db, email="seat_life_org@seatsure.dev", role=UserRole.ORGANISER)
        stranger = _seed_user(db, email="seat_stranger@seatsure.dev", role=UserRole.ORGANISER)
        alice = _seed_user(db, email="seat_alice@seatsure.dev")
        bob = _seed_user(db, email="seat_bob@seatsure.dev")

        # Create event with an earlier general-admission booking first (legacy compat!)
        event = Event(
            organiser_id=org.id,
            title="Legacy Upgrade Assigned Event",
            description="",
            venue="Studio",
            starts_at=datetime.now(timezone.utc) + timedelta(days=4),
            capacity=40,
            price_cents=1500,
            category="Workshop",
            seating_mode="general",
            status=EventStatus.PUBLISHED,
        )
        db.add(event)
        db.commit()
        db.refresh(event)

        legacy_hold = create_hold(
            db,
            user_id=bob.id,
            event_id=event.id,
            seat_count=5,
            hold_duration_seconds=120,
        )
        legacy_booking, _ = confirm_hold(
            db,
            user_id=bob.id,
            hold_id=legacy_hold.id,
            idempotency_key="legacy-bob-confirm",
        )
        assert legacy_booking.seat_count == 5

        # Enable assigned seating after a legacy general booking already exists
        configured = configure_event_seat_map(
            db,
            organiser_id=org.id,
            event_id=event.id,
            payload=SeatMapConfigureRequest(seating_mode="assigned", layout_rows=5, layout_cols=8),
        )
        seats = list(
            db.scalars(
                select(EventSeat)
                .where(EventSeat.event_id == configured.id)
                .order_by(EventSeat.row_index.asc(), EventSeat.seat_number.asc())
            ).all()
        )
        assert len(seats) == 40

        # Non-owner organiser rejected
        with pytest.raises(ForbiddenError):
            toggle_event_seat_disabled(
                db,
                organiser_id=stranger.id,
                event_id=event.id,
                seat_id=seats[-1].id,
                is_disabled=True,
            )

        # Invalid seat ID rejected
        with pytest.raises(NotFoundError):
            create_hold(
                db,
                user_id=alice.id,
                event_id=event.id,
                seat_ids=[UUID("00000000-0000-0000-0000-000000000099")],
                hold_duration_seconds=120,
            )

        # Organiser disables last seat (E8) -> capacity drops cleanly from 40 to 39
        disabled_seat = toggle_event_seat_disabled(
            db,
            organiser_id=org.id,
            event_id=event.id,
            seat_id=seats[-1].id,
            is_disabled=True,
        )
        assert disabled_seat.is_disabled is True
        db.refresh(event)
        assert event.capacity == 39

        # Holding disabled seat fails cleanly
        with pytest.raises(ConflictError) as exc_dis:
            create_hold(
                db,
                user_id=alice.id,
                event_id=event.id,
                seat_ids=[disabled_seat.id],
                hold_duration_seconds=120,
            )
        assert exc_dis.value.error_code == "SEAT_DISABLED"

        # Alice holds A1 & A2, then hold expires -> seats become Available again
        s1, s2 = seats[0], seats[1]
        expiring_hold = create_hold(
            db,
            user_id=alice.id,
            event_id=event.id,
            seat_ids=[s1.id, s2.id],
            hold_duration_seconds=60,
        )
        expiring_hold.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()
        assert expire_stale_holds(db) == 1

        # Now Alice re-holds A1 & A2 and confirms
        hold2 = create_hold(
            db,
            user_id=alice.id,
            event_id=event.id,
            seat_ids=[s1.id, s2.id],
            hold_duration_seconds=120,
        )
        booking2, _ = confirm_hold(
            db,
            user_id=alice.id,
            hold_id=hold2.id,
            idempotency_key="alice-seats-confirm",
        )
        map_during = build_event_seat_map_response(
            db,
            event,
            get_event_availability(db, event),
            requested_count=2,
            current_user_id=alice.id,
            now=datetime.now(timezone.utc),
        )
        assert map_during.summary.booked_seats == 2
        assert map_during.summary.unassigned_booked_seats == 5
        assert map_during.summary.disabled_seats == 1
        assert map_during.summary.available_seats == 32

        # Cancelling Alice's booking releases A1 & A2 back to available
        cancel_booking(db, user_id=alice.id, booking_id=booking2.id)
        map_after = build_event_seat_map_response(
            db,
            event,
            get_event_availability(db, event),
            requested_count=2,
            current_user_id=alice.id,
            now=datetime.now(timezone.utc),
        )
        assert map_after.summary.booked_seats == 0
        assert map_after.summary.available_seats == 34
        s1_state = next(x.status for x in map_after.seats if x.id == s1.id)
        assert s1_state == "available"


def test_fairqueue_concurrent_join_and_duplicate_prevention(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        org = _seed_user(db, email="fq_org@seatsure.dev", role=UserRole.ORGANISER)
        buyer = _seed_user(db, email="fq_buyer@seatsure.dev")
        alice = _seed_user(db, email="fq_alice@seatsure.dev")
        event = _seed_event(db, organiser_id=org.id, capacity=2)
        h = create_hold(
            db, user_id=buyer.id, event_id=event.id, seat_count=2, hold_duration_seconds=120
        )
        confirm_hold(db, user_id=buyer.id, hold_id=h.id, idempotency_key="fq-fill-1")

    def attempt_duplicate_join(_: int) -> str:
        with pg_session_factory() as thread_db:
            try:
                join_waitlist(
                    thread_db,
                    user_id=alice.id,
                    event_id=event.id,
                    seat_count=1,
                )
                return "JOINED"
            except ConflictError as exc:
                return exc.error_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(attempt_duplicate_join, range(6)))

    assert outcomes.count("JOINED") == 1
    assert outcomes.count("ALREADY_ON_WAITLIST") == 5


def test_fairqueue_fifo_promotion_cancel_decline_accept_and_worker_races(
    pg_session_factory: sessionmaker[Session],
) -> None:
    with pg_session_factory() as db:
        org = _seed_user(db, email="fq2_org@seatsure.dev", role=UserRole.ORGANISER)
        holder1 = _seed_user(db, email="fq2_h1@seatsure.dev")
        holder2 = _seed_user(db, email="fq2_h2@seatsure.dev")
        w1 = _seed_user(db, email="fq2_w1@seatsure.dev")
        w2 = _seed_user(db, email="fq2_w2@seatsure.dev")
        w3 = _seed_user(db, email="fq2_w3@seatsure.dev")
        w4 = _seed_user(db, email="fq2_w4@seatsure.dev")

        event = Event(
            organiser_id=org.id,
            title="FairQueue Assigned Lab",
            description="",
            venue="Lab 1",
            starts_at=datetime.now(timezone.utc) + timedelta(days=5),
            capacity=4,
            price_cents=2000,
            category="Workshop",
            seating_mode="assigned",
            layout_rows=2,
            layout_cols=2,
            status=EventStatus.PUBLISHED,
        )
        db.add(event)
        db.flush()
        seats = ensure_event_seats_generated(db, event, layout_rows=2, layout_cols=2)
        db.commit()

        # Book 2 seats by holder1, hold 2 seats by holder2 -> 0 available
        h1 = create_hold(
            db,
            user_id=holder1.id,
            event_id=event.id,
            seat_ids=[seats[0].id, seats[1].id],
            hold_duration_seconds=120,
        )
        b1, _ = confirm_hold(
            db, user_id=holder1.id, hold_id=h1.id, idempotency_key="fq2-b1"
        )
        h2 = create_hold(
            db,
            user_id=holder2.id,
            event_id=event.id,
            seat_ids=[seats[2].id, seats[3].id],
            hold_duration_seconds=60,
        )

        # Join w1 (2 seats), w2 (2 seats), w3 (1 seat), w4 (1 seat) in FIFO order
        e1 = join_waitlist(db, user_id=w1.id, event_id=event.id, seat_count=2)
        e2 = join_waitlist(db, user_id=w2.id, event_id=event.id, seat_count=2)
        e3 = join_waitlist(db, user_id=w3.id, event_id=event.id, seat_count=1)
        e4 = join_waitlist(db, user_id=w4.id, event_id=event.id, seat_count=1)

        w1_id, w2_id, w3_id, w4_id = w1.id, w2.id, w3.id, w4.id
        event_id = event.id
        # Save IDs before exiting the first session context.
        assert (e1.queue_position, e1.people_ahead) == (1, 0)
        assert (e2.queue_position, e2.people_ahead) == (2, 1)

        # w4 voluntarily leaves queue cleanly
        left_e4 = leave_or_decline_waitlist(db, user_id=w4.id, entry_id=e4.id)
        assert left_e4.status == WaitlistStatus.CANCELLED

        # holder1 cancels b1 (2 seats freed) -> strictly w1 (FIFO #1) gets OFFERED!
        cancel_booking(db, user_id=holder1.id, booking_id=b1.id)
        db.expire_all()
        s_w1 = db.get(WaitlistEntry, e1.id)
        s_w2 = db.get(WaitlistEntry, e2.id)
        assert s_w1 is not None and s_w1.status == WaitlistStatus.OFFERED
        assert s_w1.offered_hold_id is not None
        assert s_w2 is not None and s_w2.status == WaitlistStatus.WAITING
        assert _verify_reconciliation(db, event.id) == (4, 4, 0, 0)

        # w1 declines offer -> w2 (FIFO #2) immediately promoted!
        leave_or_decline_waitlist(db, user_id=w1.id, entry_id=e1.id)
        db.expire_all()
        s_w1_after = db.get(WaitlistEntry, e1.id)
        s_w2_after = db.get(WaitlistEntry, e2.id)
        assert s_w1_after is not None and s_w1_after.status == WaitlistStatus.CANCELLED
        assert s_w2_after is not None and s_w2_after.status == WaitlistStatus.OFFERED
        assert _verify_reconciliation(db, event.id) == (4, 4, 0, 0)

        # Force w2's offer AND h2 hold to expire, then have 4 workers race expire_stale_holds!
        h2_db = db.get(SeatHold, h2.id)
        w2_hold = db.get(SeatHold, s_w2_after.offered_hold_id)
        assert h2_db is not None and w2_hold is not None
        past = datetime.now(timezone.utc) - timedelta(seconds=10)
        h2_db.expires_at = past
        w2_hold.expires_at = past
        s_w2_after.offer_expires_at = past
        db.commit()

    def run_worker_sweep(_: int) -> int:
        with pg_session_factory() as t_db:
            return expire_stale_holds(t_db)

    with ThreadPoolExecutor(max_workers=4) as pool:
        worker_counts = list(pool.map(run_worker_sweep, range(4)))

    # Combined expired holds across concurrent workers must equal exactly 2 (never double-swept or duplicated)
    assert sum(worker_counts) == 2

    with pg_session_factory() as db:
        db.expire_all()
        s_w2_exp = db.get(WaitlistEntry, e2.id)
        s_w3_prom = db.get(WaitlistEntry, e3.id)
        assert s_w2_exp is not None and s_w2_exp.status == WaitlistStatus.EXPIRED
        # w3 wanted 1 seat -> promoted cleanly, leaving 3 of 4 seats available!
        assert s_w3_prom is not None and s_w3_prom.status == WaitlistStatus.OFFERED
        assert _verify_reconciliation(db, event.id) == (4, 1, 0, 3)

        # w3 explicitly accepts offer idempotently
        booking_w3, replay_false = accept_waitlist_offer(
            db, user_id=w3_id, entry_id=e3.id, idempotency_key="w3-accept-key"
        )
        booking_w3_replay, replay_true = accept_waitlist_offer(
            db, user_id=w3_id, entry_id=e3.id, idempotency_key="w3-accept-key"
        )
        assert replay_false is False
        assert replay_true is True
        assert booking_w3.id == booking_w3_replay.id
        assert len(booking_w3.seat_labels) == 1

        s_w3_acc = db.get(WaitlistEntry, e3.id)
        assert s_w3_acc is not None and s_w3_acc.status == WaitlistStatus.ACCEPTED
        assert _verify_reconciliation(db, event_id) == (4, 0, 1, 3)

        summary = get_event_waitlist_summary(db, event_id=event_id, user_id=w3_id)
        assert summary.waiting_count == 0
        assert summary.promoted_count == 2  # w2 expired + w3 accepted (w1 declined->cancelled)

        # Confirm zero duplicate active SeatAllocations exist
        active_allocs = list(
            db.scalars(
                select(SeatAllocation).where(
                    SeatAllocation.event_id == event_id,
                    SeatAllocation.status.in_(
                        [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                    ),
                )
            ).all()
        )
        assert len(active_allocs) == 1


def test_group_booking_tokens_concurrency_claims_expiry_and_lifecycle(
    pg_session_factory: sessionmaker[Session],
) -> None:
    """Verify unguessable tokens, duplicate membership prevention, concurrent seat claims, confirm/cancel, and expiry."""
    with pg_session_factory() as db:
        organiser = _seed_user(db, email="gb.org@example.com", role=UserRole.ORGANISER)
        creator = _seed_user(db, email="gb.creator@example.com")
        m2 = _seed_user(db, email="gb.m2@example.com")
        m3 = _seed_user(db, email="gb.m3@example.com")
        m4 = _seed_user(db, email="gb.m4@example.com")
        waiter = _seed_user(db, email="gb.waiter@example.com")

        event = Event(
            organiser_id=organiser.id,
            title="Group Seating Showcase",
            description="Assigned-seat group booking test event",
            venue="Studio A",
            starts_at=datetime.now(timezone.utc) + timedelta(days=5),
            capacity=4,
            price_cents=3500,
            category="Workshop",
            seating_mode="assigned",
            layout_rows=1,
            layout_cols=4,
            status=EventStatus.PUBLISHED,
        )
        db.add(event)
        db.commit()
        db.refresh(event)
        seats = ensure_event_seats_generated(db, event)
        db.commit()

        event_id = event.id
        target_seat_id = seats[0].id
        creator_id, m2_id, m3_id, m4_id, waiter_id = (
            creator.id,
            m2.id,
            m3.id,
            m4.id,
            waiter.id,
        )

        created_group = create_group_booking(
            db,
            user_id=creator_id,
            event_id=event_id,
            payload=GroupCreateRequest(
                name="Design Squad",
                target_size=3,
                expiry_minutes=30,
                invite_emails=["gb.m2@example.com"],
            ),
        )
        assert created_group.invite_token is not None
        assert len(created_group.invite_token) >= 40
        assert created_group.invited_count == 1
        assert created_group.joined_count == 1
        assert created_group.remaining_member_slots == 1

        group_id = created_group.id
        old_token = created_group.invite_token

        # Non-member cannot inspect group detail
        with pytest.raises(ForbiddenError):
            get_group_detail(db, user_id=m4_id, group_id=group_id)

        # Duplicate invite of already-invited email rejected
        with pytest.raises(ConflictError):
            invite_member_to_group(
                db, creator_id=creator_id, group_id=group_id, email="gb.m2@example.com"
            )

        # Rotating invite token invalidates the old link
        rotated = rotate_group_invite_token(db, creator_id=creator_id, group_id=group_id)
        assert rotated.invite_token is not None and rotated.invite_token != old_token
        with pytest.raises(NotFoundError):
            preview_group_invite(db, user_id=m2_id, invite_token=old_token)

        new_token = rotated.invite_token
        # m2 joins (upgrades pre-invited email slot), m3 joins via open slot -> 3/3 full
        g_m2 = join_group_by_token(db, user_id=m2_id, invite_token=new_token)
        assert g_m2.invited_count == 0
        assert g_m2.joined_count == 2

        g_m3 = join_group_by_token(db, user_id=m3_id, invite_token=new_token)
        assert g_m3.active_member_count == 3
        assert g_m3.remaining_member_slots == 0

        # Duplicate join by creator/m2 blocked
        with pytest.raises(ConflictError) as dup_exc:
            join_group_by_token(db, user_id=m2_id, invite_token=new_token)
        assert dup_exc.value.error_code == "ALREADY_GROUP_MEMBER"

        # Fourth user blocked by target_size=3
        with pytest.raises(ConflictError) as full_exc:
            join_group_by_token(db, user_id=m4_id, invite_token=new_token)
        assert full_exc.value.error_code == "GROUP_FULL"

    # Concurrent race on the exact same seat inside the group
    def race_claim(uid: UUID) -> str:
        with pg_session_factory() as db_local:
            try:
                claim_group_seat(
                    db_local,
                    user_id=uid,
                    group_id=group_id,
                    seat_id=target_seat_id,
                )
                return "claimed"
            except ConflictError as exc:
                return exc.error_code

    with ThreadPoolExecutor(max_workers=3) as pool:
        claim_results = list(pool.map(race_claim, [creator_id, m2_id, m3_id]))

    assert claim_results.count("claimed") == 1
    assert claim_results.count("SEAT_ALREADY_RESERVED") == 2

    with pg_session_factory() as db:
        detail = get_group_detail(db, user_id=creator_id, group_id=group_id)
        assert detail.claimed_count == 1
        assert _verify_reconciliation(db, event_id) == (4, 1, 0, 3)

        # Ensure winner confirms booking idempotently (distinguished from claimed hold)
        winner = next(m for m in detail.members if m.status == GroupMemberStatus.CLAIMED)
        winner_id = winner.user_id
        assert winner_id is not None

        b1, replay1 = confirm_group_member_seat(
            db, user_id=winner_id, group_id=group_id, idempotency_key="grp-confirm-1"
        )
        b2, replay2 = confirm_group_member_seat(
            db, user_id=winner_id, group_id=group_id, idempotency_key="grp-confirm-1"
        )
        assert replay1 is False and replay2 is True and b1.id == b2.id
        assert _verify_reconciliation(db, event_id) == (4, 0, 1, 3)

        # Remaining two members smart-claim adjacent seats and test release + re-claim
        losers = [uid for uid in [creator_id, m2_id, m3_id] if uid != winner_id]
        claim_group_seat(db, user_id=losers[0], group_id=group_id)
        released_state = release_group_seat_claim(db, user_id=losers[0], group_id=group_id)
        assert released_state.claimed_count == 0
        claim_group_seat(db, user_id=losers[0], group_id=group_id)
        claim_group_seat(db, user_id=losers[1], group_id=group_id)
        assert _verify_reconciliation(db, event_id) == (4, 2, 1, 1)

        # Book remaining 1 open seat so event is sold out, then have waiter join FairQueue
        h_last = create_hold(
            db, user_id=m4_id, event_id=event_id, seat_count=1, hold_duration_seconds=120
        )
        confirm_hold(db, user_id=m4_id, hold_id=h_last.id, idempotency_key="last-seat-k")
        assert _verify_reconciliation(db, event_id) == (4, 2, 2, 0)
        join_waitlist(db, user_id=waiter_id, event_id=event_id, seat_count=1)

        # Simulate group expiry -> expires claimed holds + triggers FairQueue promotion for waiter!
        future_time = datetime.now(timezone.utc) + timedelta(minutes=61)
        expired_n = expire_stale_holds(db, now=future_time)
        assert expired_n >= 2

        db.expire_all()
        grp_after_exp = db.get(GroupBooking, group_id)
        assert grp_after_exp is not None and grp_after_exp.status == GroupBookingStatus.EXPIRED
        wl_after = get_event_waitlist_summary(db, event_id=event_id, user_id=waiter_id)
        assert wl_after.my_entry is not None and wl_after.my_entry.status == WaitlistStatus.OFFERED
        # Waiter offered 1 hold, 2 confirmed bookings, 1 open
        assert _verify_reconciliation(db, event_id) == (4, 1, 2, 1)

        # Winner cancels their confirmed booking -> GroupMember marked CANCELLED, inventory freed
        cancel_booking(db, user_id=winner_id, booking_id=b1.id)
        cancelled_member = db.scalar(
            select(GroupMember).where(GroupMember.booking_id == b1.id)
        )
        assert (
            cancelled_member is not None
            and cancelled_member.status == GroupMemberStatus.CANCELLED
        )
        assert _verify_reconciliation(db, event_id) == (4, 1, 1, 2)


def test_organiser_insights_accuracy_filtering_isolation_and_recommendations(
    pg_session_factory: sessionmaker[Session],
) -> None:
    """Verify PostgreSQL metrics accuracy, isolation across organisers, date filtering, and recommendation facts vs estimates."""
    with pg_session_factory() as db:
        org_a = _seed_user(db, email="ins.orga@example.com", role=UserRole.ORGANISER)
        org_b = _seed_user(db, email="ins.orgb@example.com", role=UserRole.ORGANISER)
        att_1 = _seed_user(db, email="ins.att1@example.com")
        att_2 = _seed_user(db, email="ins.att2@example.com")

        now = datetime.now(timezone.utc)
        ev_a_hot = Event(
            organiser_id=org_a.id,
            title="AI Builders Night",
            description="High occupancy assigned event",
            venue="Auditorium 1",
            starts_at=now + timedelta(days=6),
            capacity=6,
            price_cents=5000,
            category="Technology",
            seating_mode="assigned",
            layout_rows=2,
            layout_cols=3,
            status=EventStatus.PUBLISHED,
        )
        ev_a_low = Event(
            organiser_id=org_a.id,
            title="Morning Ceramics",
            description="Low occupancy workshop",
            venue="Studio B",
            starts_at=now + timedelta(days=10),
            capacity=10,
            price_cents=2000,
            category="Workshop",
            seating_mode="general",
            status=EventStatus.PUBLISHED,
        )
        ev_b_priv = Event(
            organiser_id=org_b.id,
            title="Organiser B Private Gala",
            description="Should never appear in Organiser A insights",
            venue="Hall B",
            starts_at=now + timedelta(days=8),
            capacity=20,
            price_cents=10000,
            category="Business",
            seating_mode="general",
            status=EventStatus.PUBLISHED,
        )
        db.add_all([ev_a_hot, ev_a_low, ev_b_priv])
        db.commit()
        db.refresh(ev_a_hot)
        db.refresh(ev_a_low)
        db.refresh(ev_b_priv)
        ensure_event_seats_generated(db, ev_a_hot)
        db.commit()

        # Organiser B booking (must not leak into Organiser A)
        h_b = create_hold(
            db, user_id=att_1.id, event_id=ev_b_priv.id, seat_count=5, hold_duration_seconds=120
        )
        confirm_hold(db, user_id=att_1.id, hold_id=h_b.id, idempotency_key="ins-b-1")

        # Organiser A bookings: fill 6/6 on ev_a_hot -> 5 confirmed + 1 held (later cancelled/waitlist)
        h_a1 = create_hold(
            db, user_id=att_1.id, event_id=ev_a_hot.id, seat_count=5, hold_duration_seconds=120
        )
        b_a1, _ = confirm_hold(
            db, user_id=att_1.id, hold_id=h_a1.id, idempotency_key="ins-a-1"
        )
        h_a2 = create_hold(
            db, user_id=att_2.id, event_id=ev_a_hot.id, seat_count=1, hold_duration_seconds=120
        )
        b_a2, _ = confirm_hold(
            db, user_id=att_2.id, hold_id=h_a2.id, idempotency_key="ins-a-2"
        )
        # Join waitlist on ev_a_hot while full (0 left) -> att_1 joins 1 seat
        join_waitlist(db, user_id=att_1.id, event_id=ev_a_hot.id, seat_count=1)

        # Move b_a2 creation back 10 days to test date filtering
        b_a2_row = db.get(Booking, b_a2.id)
        assert b_a2_row is not None
        b_a2_row.created_at = now - timedelta(days=10)
        db.commit()

        # Check all-time insights for Organiser A
        ins_all = build_organiser_insights(db, organiser_id=org_a.id)
        assert ins_all.summary.total_events == 2
        assert ins_all.summary.total_capacity == 16
        assert ins_all.summary.booked_seats == 6
        assert ins_all.summary.available_seats == 10
        assert ins_all.summary.confirmed_revenue_cents == 6 * 5000
        assert ins_all.summary.live_occupancy_pct == 37.5
        assert len(ins_all.row_heatmap) == 2
        assert {c.category for c in ins_all.category_breakdown} == {"Technology", "Workshop"}
        assert ins_all.waitlist.waiting_count == 1
        assert all(ev.event_id != ev_b_priv.id for ev in ins_all.occupancy_heatmap)

        # Verify recommendations include capacity estimate on ev_a_hot (100% + waitlist) and low-occupancy alert on ev_a_low
        rec_cats = {r.category for r in ins_all.recommendations}
        assert "capacity_adjustment" in rec_cats
        assert "underperforming" in rec_cats
        cap_rec = next(r for r in ins_all.recommendations if r.category == "capacity_adjustment")
        assert cap_rec.is_estimate is True
        assert cap_rec.estimate_note is not None
        low_rec = next(r for r in ins_all.recommendations if r.category == "underperforming")
        assert low_rec.is_estimate is False

        # Cross-organiser event filter rejected
        with pytest.raises(ForbiddenError):
            build_organiser_insights(
                db, organiser_id=org_a.id, event_id=ev_b_priv.id
            )

        # Date-range filtering: only today -> excludes 10-day-old b_a2 booking!
        today_utc = now.astimezone(timezone.utc).date()
        ins_today = build_organiser_insights(
            db,
            organiser_id=org_a.id,
            start_date=today_utc,
            end_date=today_utc,
        )
        assert ins_today.summary.confirmed_seats_in_range == 5
        assert ins_today.summary.confirmed_revenue_cents == 5 * 5000

        # Cancel b_a1 (5 seats) -> triggers promotion for waiter (att_1, 1 seat), updates occupancy, cancellation rate & row heatmap
        cancel_booking(db, user_id=att_1.id, booking_id=b_a1.id)
        ins_after_cancel = build_organiser_insights(
            db, organiser_id=org_a.id, event_id=ev_a_hot.id
        )
        assert ins_after_cancel.summary.booked_seats == 1
        assert ins_after_cancel.summary.active_holds == 1  # FairQueue promoted offer!
        assert ins_after_cancel.summary.cancelled_seats_in_range == 5
        assert ins_after_cancel.summary.cancellation_rate_pct == 83.3  # 5 / (1 + 5)
        assert ins_after_cancel.waitlist.promoted_count == 1
        assert ins_after_cancel.waitlist.promotion_rate_pct == 100.0


def test_category_breakdown_date_range_current_and_historical(
    pg_session_factory: sessionmaker[Session],
) -> None:
    """Verify category_breakdown separates live inventory from current vs historical date-windowed metrics."""
    with pg_session_factory() as db:
        org = _seed_user(db, email="cat.range.org@example.com", role=UserRole.ORGANISER)
        att = _seed_user(db, email="cat.range.att@example.com")

        now = datetime.now(timezone.utc)
        ev_tech = Event(
            organiser_id=org.id,
            title="Tech Conf",
            description="Tech",
            venue="Hall T",
            starts_at=now + timedelta(days=10),
            capacity=10,
            price_cents=4000,
            category="Technology",
            seating_mode="general",
            status=EventStatus.PUBLISHED,
        )
        ev_art = Event(
            organiser_id=org.id,
            title="Ceramic Studio",
            description="Workshop",
            venue="Studio W",
            starts_at=now + timedelta(days=12),
            capacity=10,
            price_cents=2500,
            category="Workshop",
            seating_mode="general",
            status=EventStatus.PUBLISHED,
        )
        db.add_all([ev_tech, ev_art])
        db.commit()
        db.refresh(ev_tech)
        db.refresh(ev_art)

        # Historical Tech booking (12d ago) + historical Tech cancellation (created 12d ago, cancelled 10d ago)
        h_hist_ok = create_hold(
            db, user_id=att.id, event_id=ev_tech.id, seat_count=2, hold_duration_seconds=120
        )
        b_hist_ok, _ = confirm_hold(
            db, user_id=att.id, hold_id=h_hist_ok.id, idempotency_key="cat-hist-ok"
        )
        h_hist_cancel = create_hold(
            db, user_id=att.id, event_id=ev_tech.id, seat_count=2, hold_duration_seconds=120
        )
        b_hist_cancel, _ = confirm_hold(
            db, user_id=att.id, hold_id=h_hist_cancel.id, idempotency_key="cat-hist-cancel"
        )
        cancel_booking(db, user_id=att.id, booking_id=b_hist_cancel.id)

        # Current Tech (3 seats today) & Workshop (4 seats today)
        h_cur_tech = create_hold(
            db, user_id=att.id, event_id=ev_tech.id, seat_count=3, hold_duration_seconds=120
        )
        confirm_hold(db, user_id=att.id, hold_id=h_cur_tech.id, idempotency_key="cat-cur-tech")
        h_cur_art = create_hold(
            db, user_id=att.id, event_id=ev_art.id, seat_count=4, hold_duration_seconds=120
        )
        confirm_hold(db, user_id=att.id, hold_id=h_cur_art.id, idempotency_key="cat-cur-art")

        # Adjust timestamps for historical bookings/cancellation
        row_ok = db.get(Booking, b_hist_ok.id)
        row_can = db.get(Booking, b_hist_cancel.id)
        assert row_ok is not None and row_can is not None
        row_ok.created_at = now - timedelta(days=12)
        row_can.created_at = now - timedelta(days=12)
        row_can.cancelled_at = now - timedelta(days=10)
        db.commit()

        today_utc = now.astimezone(timezone.utc).date()
        hist_start = (now - timedelta(days=15)).astimezone(timezone.utc).date()
        hist_end = (now - timedelta(days=8)).astimezone(timezone.utc).date()

        # Historical window: Tech has 2 confirmed + 2 cancelled -> 50.0% cancellation rate, Workshop has 0
        ins_hist = build_organiser_insights(
            db, organiser_id=org.id, start_date=hist_start, end_date=hist_end
        )
        tech_hist = next(c for c in ins_hist.category_breakdown if c.category == "Technology")
        art_hist = next(c for c in ins_hist.category_breakdown if c.category == "Workshop")

        assert tech_hist.booked_seats == 5  # live inventory still 5/10
        assert tech_hist.confirmed_bookings_count == 1
        assert tech_hist.confirmed_seats_in_range == 2
        assert tech_hist.cancelled_bookings_count == 1
        assert tech_hist.cancelled_seats == 2
        assert tech_hist.cancellation_rate_pct == 50.0
        assert tech_hist.revenue_cents == 2 * 4000
        assert art_hist.confirmed_seats_in_range == 0
        assert art_hist.revenue_cents == 0

        # Current window: Today only -> Tech has 3 confirmed, 0 cancelled (0.0%), Workshop has 4 confirmed
        ins_cur = build_organiser_insights(
            db, organiser_id=org.id, start_date=today_utc, end_date=today_utc
        )
        tech_cur = next(c for c in ins_cur.category_breakdown if c.category == "Technology")
        art_cur = next(c for c in ins_cur.category_breakdown if c.category == "Workshop")

        assert tech_cur.booked_seats == 5  # live inventory preserved
        assert tech_cur.confirmed_seats_in_range == 3
        assert tech_cur.cancelled_seats == 0
        assert tech_cur.cancellation_rate_pct == 0.0
        assert tech_cur.revenue_cents == 3 * 4000
        assert art_cur.confirmed_seats_in_range == 4
        assert art_cur.revenue_cents == 4 * 2500

        # Sum across categories always matches summary metrics in range
        assert sum(c.confirmed_seats_in_range for c in ins_cur.category_breakdown) == ins_cur.summary.confirmed_seats_in_range
        assert sum(c.revenue_cents for c in ins_cur.category_breakdown) == ins_cur.summary.confirmed_revenue_cents


def test_completed_group_reopening_replacement_expiry_and_concurrent_cancels(
    pg_session_factory: sessionmaker[Session],
) -> None:
    """Verify COMPLETED groups reopen on cancellation only when eligible, allow replacements, and handle concurrent cancels."""
    with pg_session_factory() as db:
        org = _seed_user(db, email="gb.reopen.org@example.com", role=UserRole.ORGANISER)
        u1 = _seed_user(db, email="gb.reopen.u1@example.com")
        u2 = _seed_user(db, email="gb.reopen.u2@example.com")
        u3 = _seed_user(db, email="gb.reopen.u3@example.com")

        event = _seed_event(db, organiser_id=org.id, capacity=4)
        event_id = event.id
        u1_id, u2_id, u3_id = u1.id, u2.id, u3.id

        # 1. Create active 2-member group -> both claim & confirm -> COMPLETED
        grp = create_group_booking(
            db,
            user_id=u1_id,
            event_id=event_id,
            payload=GroupCreateRequest(name="Reopen Trio", target_size=2, expiry_minutes=60),
        )
        grp_id = grp.id
        token = grp.invite_token
        assert token is not None

        join_group_by_token(db, user_id=u2_id, invite_token=token)
        claim_group_seat(db, user_id=u1_id, group_id=grp_id)
        claim_group_seat(db, user_id=u2_id, group_id=grp_id)
        b1, _ = confirm_group_member_seat(
            db, user_id=u1_id, group_id=grp_id, idempotency_key="reopen-c1"
        )
        b2, _ = confirm_group_member_seat(
            db, user_id=u2_id, group_id=grp_id, idempotency_key="reopen-c2"
        )

        completed = get_group_detail(db, user_id=u1_id, group_id=grp_id)
        assert completed.status == GroupBookingStatus.COMPLETED
        assert completed.confirmed_count == 2

        # 2. u2 cancels booking -> COMPLETED transitions back to OPEN cleanly
        cancel_booking(db, user_id=u2_id, booking_id=b2.id)
        reopened = get_group_detail(db, user_id=u1_id, group_id=grp_id)
        assert reopened.status == GroupBookingStatus.OPEN
        assert reopened.confirmed_count == 1
        assert reopened.remaining_member_slots == 1
        assert _verify_reconciliation(db, event_id) == (4, 0, 1, 3)

        # 3. Replacement user u3 joins, claims, confirms -> group COMPLETED again
        join_group_by_token(db, user_id=u3_id, invite_token=token)
        claim_group_seat(db, user_id=u3_id, group_id=grp_id)
        b3, _ = confirm_group_member_seat(
            db, user_id=u3_id, group_id=grp_id, idempotency_key="reopen-c3"
        )
        recompleted = get_group_detail(db, user_id=u1_id, group_id=grp_id)
        assert recompleted.status == GroupBookingStatus.COMPLETED
        assert recompleted.confirmed_count == 2

        # 4. Separate permanently CANCELLED group with confirmed booking stays CANCELLED after member cancel
        grp_can = create_group_booking(
            db,
            user_id=u1_id,
            event_id=event_id,
            payload=GroupCreateRequest(name="Perm Cancelled", target_size=2, expiry_minutes=60),
        )
        claim_group_seat(db, user_id=u1_id, group_id=grp_can.id)
        b_perm, _ = confirm_group_member_seat(
            db, user_id=u1_id, group_id=grp_can.id, idempotency_key="perm-can-c1"
        )
        cancel_group_booking(db, creator_id=u1_id, group_id=grp_can.id)
        cancel_booking(db, user_id=u1_id, booking_id=b_perm.id)
        grp_can_after = db.get(GroupBooking, grp_can.id)
        assert grp_can_after is not None and grp_can_after.status == GroupBookingStatus.CANCELLED

        # 5. Completed group past expires_at does NOT reopen when member cancels
        grp_past = create_group_booking(
            db,
            user_id=u2_id,
            event_id=event_id,
            payload=GroupCreateRequest(name="Past Window", target_size=2, expiry_minutes=10),
        )
        join_group_by_token(db, user_id=u3_id, invite_token=grp_past.invite_token or "")
        claim_group_seat(db, user_id=u2_id, group_id=grp_past.id)
        claim_group_seat(db, user_id=u3_id, group_id=grp_past.id)
        confirm_group_member_seat(
            db, user_id=u2_id, group_id=grp_past.id, idempotency_key="past-c1"
        )
        b_past2, _ = confirm_group_member_seat(
            db, user_id=u3_id, group_id=grp_past.id, idempotency_key="past-c2"
        )
        past_row = db.get(GroupBooking, grp_past.id)
        assert past_row is not None and past_row.status == GroupBookingStatus.COMPLETED
        past_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=2)
        db.commit()
        cancel_booking(db, user_id=u3_id, booking_id=b_past2.id)
        db.expire_all()
        past_after = db.get(GroupBooking, grp_past.id)
        assert past_after is not None and past_after.status == GroupBookingStatus.COMPLETED

        b1_id, b3_id = b1.id, b3.id

    # 6. Concurrent cancellations of both confirmed members on the active COMPLETED group (`grp_id`)
    def concurrent_cancel(pair: tuple[UUID, UUID]) -> str:
        uid, bid = pair
        with pg_session_factory() as db_local:
            cancel_booking(db_local, user_id=uid, booking_id=bid)
            return "cancelled"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(concurrent_cancel, [(u1_id, b1_id), (u3_id, b3_id)]))

    assert results == ["cancelled", "cancelled"]

    with pg_session_factory() as db:
        final_grp = get_group_detail(db, user_id=u1_id, group_id=grp_id)
        assert final_grp.status == GroupBookingStatus.OPEN
        assert final_grp.confirmed_count == 0
        assert final_grp.active_member_count == 0
        assert final_grp.remaining_member_slots == 2
        # Only u2's 1 confirmed booking from `grp_past` remains active on `event_id`
        assert _verify_reconciliation(db, event_id) == (4, 0, 1, 3)

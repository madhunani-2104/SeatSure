import hashlib
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    GoneError,
    NotFoundError,
)
from app.models.booking import Booking, BookingStatus
from app.models.event import Event, EventStatus
from app.models.group import (
    GroupBooking,
    GroupBookingStatus,
    GroupMember,
    GroupMemberStatus,
)
from app.models.hold import HoldStatus, SeatHold
from app.models.idempotency import IdempotencyRecord
from app.models.seat import EventSeat, SeatAllocation, SeatAllocationStatus
from app.models.waitlist import WaitlistEntry, WaitlistStatus
from app.schemas.event import EventAvailability, EventUpdateRequest
from app.schemas.seat import EventSeatOut, SeatMapConfigureRequest
from app.services.seat_intelligence import (
    ensure_event_seats_generated,
    generate_seat_rows_for_event,
    pick_auto_seats_in_tx,
    suggest_seats,
)


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def compute_available_seats(
    capacity: int, active_holds: int, confirmed_bookings: int
) -> int:
    """Reconcile remaining capacity according to Guarantee G5."""
    return capacity - active_holds - confirmed_bookings


def compute_confirm_request_hash(user_id: UUID, hold_id: UUID) -> str:
    """Compute canonical SHA-256 fingerprint for a hold confirmation request."""
    payload = f"confirm_hold:{user_id}:{hold_id}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def lock_event_for_update(db: Session, event_id: UUID) -> Event:
    """Acquire a PostgreSQL row-level FOR UPDATE lock on an event row."""
    event = db.scalar(select(Event).where(Event.id == event_id).with_for_update())
    if event is None:
        raise NotFoundError("Event not found", error_code="EVENT_NOT_FOUND")
    return event


def expire_event_holds_in_tx(
    db: Session, event_id: UUID, now: datetime | None = None
) -> int:
    """Mark overdue active holds, seat allocations, and FairQueue offers expired inside an Event lock."""
    current_time = now or utc_now()
    expired_hold_ids = list(
        db.scalars(
            select(SeatHold.id).where(
                SeatHold.event_id == event_id,
                SeatHold.status == HoldStatus.ACTIVE,
                SeatHold.expires_at <= current_time,
            )
        ).all()
    )
    expired_count = 0
    if expired_hold_ids:
        result = db.execute(
            update(SeatHold)
            .where(
                SeatHold.id.in_(expired_hold_ids),
                SeatHold.status == HoldStatus.ACTIVE,
            )
            .values(status=HoldStatus.EXPIRED, updated_at=current_time)
        )
        expired_count = int(result.rowcount or 0)
        db.execute(
            update(SeatAllocation)
            .where(
                SeatAllocation.hold_id.in_(expired_hold_ids),
                SeatAllocation.status == SeatAllocationStatus.HELD,
            )
            .values(status=SeatAllocationStatus.EXPIRED, updated_at=current_time)
        )
        db.execute(
            update(WaitlistEntry)
            .where(
                WaitlistEntry.offered_hold_id.in_(expired_hold_ids),
                WaitlistEntry.status == WaitlistStatus.OFFERED,
            )
            .values(
                status=WaitlistStatus.EXPIRED,
                resolved_at=current_time,
                updated_at=current_time,
            )
        )
        db.execute(
            update(GroupMember)
            .where(
                GroupMember.hold_id.in_(expired_hold_ids),
                GroupMember.status == GroupMemberStatus.CLAIMED,
            )
            .values(status=GroupMemberStatus.EXPIRED, updated_at=current_time)
        )

    overdue_offers = db.execute(
        update(WaitlistEntry)
        .where(
            WaitlistEntry.event_id == event_id,
            WaitlistEntry.status == WaitlistStatus.OFFERED,
            WaitlistEntry.offer_expires_at <= current_time,
        )
        .values(
            status=WaitlistStatus.EXPIRED,
            resolved_at=current_time,
            updated_at=current_time,
        )
    )
    if isinstance(overdue_offers.rowcount, int) and overdue_offers.rowcount > 0:
        expired_count = max(expired_count, overdue_offers.rowcount)

    if isinstance(db, Session):
        overdue_group_ids = list(
            db.scalars(
                select(GroupBooking.id).where(
                    GroupBooking.event_id == event_id,
                    GroupBooking.status == GroupBookingStatus.OPEN,
                    GroupBooking.expires_at <= current_time,
                )
            ).all()
        )
        if overdue_group_ids:
            db.execute(
                update(GroupBooking)
                .where(
                    GroupBooking.id.in_(overdue_group_ids),
                    GroupBooking.status == GroupBookingStatus.OPEN,
                )
                .values(status=GroupBookingStatus.EXPIRED, updated_at=current_time)
            )
            group_hold_ids = list(
                db.scalars(
                    select(GroupMember.hold_id).where(
                        GroupMember.group_id.in_(overdue_group_ids),
                        GroupMember.hold_id.is_not(None),
                        GroupMember.status == GroupMemberStatus.CLAIMED,
                    )
                ).all()
            )
            db.execute(
                update(GroupMember)
                .where(
                    GroupMember.group_id.in_(overdue_group_ids),
                    GroupMember.status.in_(
                        [
                            GroupMemberStatus.INVITED,
                            GroupMemberStatus.JOINED,
                            GroupMemberStatus.CLAIMED,
                        ]
                    ),
                )
                .values(status=GroupMemberStatus.EXPIRED, updated_at=current_time)
            )
            if group_hold_ids:
                res = db.execute(
                    update(SeatHold)
                    .where(
                        SeatHold.id.in_(group_hold_ids),
                        SeatHold.status == HoldStatus.ACTIVE,
                    )
                    .values(status=HoldStatus.EXPIRED, updated_at=current_time)
                )
                expired_count += int(res.rowcount or 0)
                db.execute(
                    update(SeatAllocation)
                    .where(
                        SeatAllocation.hold_id.in_(group_hold_ids),
                        SeatAllocation.status == SeatAllocationStatus.HELD,
                    )
                    .values(status=SeatAllocationStatus.EXPIRED, updated_at=current_time)
                )
            expired_count = max(expired_count, len(overdue_group_ids))
    return expired_count


def promote_waitlist_in_tx(
    db: Session,
    event: Event,
    *,
    now: datetime,
    offer_window_seconds: int = 180,
) -> list[WaitlistEntry]:
    """Promote eligible FIFO FairQueue entries into priority timed holds inside a locked Event tx."""
    if not isinstance(db, Session) or event.status != EventStatus.PUBLISHED:
        return []

    availability = get_event_availability(db, event, now=now)
    remaining = availability.available_seats
    if remaining <= 0:
        return []

    waiting_entries = list(
        db.scalars(
            select(WaitlistEntry)
            .where(
                WaitlistEntry.event_id == event.id,
                WaitlistEntry.status == WaitlistStatus.WAITING,
            )
            .order_by(WaitlistEntry.created_at.asc(), WaitlistEntry.id.asc())
            .with_for_update()
        ).all()
    )
    if not waiting_entries:
        return []

    open_pool: list[EventSeat] = []
    if event.seating_mode == "assigned":
        all_seats = list(
            db.scalars(
                select(EventSeat)
                .where(EventSeat.event_id == event.id)
                .order_by(EventSeat.row_index.asc(), EventSeat.seat_number.asc())
            ).all()
        )
        active_seat_ids = set(
            db.scalars(
                select(SeatAllocation.seat_id).where(
                    SeatAllocation.event_id == event.id,
                    SeatAllocation.status.in_(
                        [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                    ),
                )
            ).all()
        )
        open_pool = [
            s for s in all_seats if not s.is_disabled and s.id not in active_seat_ids
        ]

    promoted: list[WaitlistEntry] = []
    offer_expires = now + timedelta(seconds=offer_window_seconds)

    for entry in waiting_entries:
        if remaining <= 0:
            break
        if entry.seat_count > remaining:
            continue

        chosen_seats: list[EventSeat] = []
        if event.seating_mode == "assigned":
            candidates = (
                [
                    s
                    for s in open_pool
                    if s.section.lower() == entry.preferred_section.lower()
                ]
                if entry.preferred_section
                else list(open_pool)
            )
            if len(candidates) < entry.seat_count:
                continue

            fake_outs = [
                EventSeatOut(
                    id=s.id,
                    event_id=s.event_id,
                    section=s.section,
                    row_label=s.row_label,
                    row_index=s.row_index,
                    seat_number=s.seat_number,
                    seat_label=s.seat_label,
                    quality_score=s.quality_score,
                    is_disabled=False,
                    status="available",
                )
                for s in candidates
            ]
            suggestions, _ = suggest_seats(
                fake_outs,
                requested_count=entry.seat_count,
                max_sellable_available=len(candidates),
            )
            by_id = {s.id: s for s in candidates}
            if suggestions:
                chosen_seats = [
                    by_id[sid] for sid in suggestions[0].seat_ids if sid in by_id
                ]
            if len(chosen_seats) != entry.seat_count:
                ranked = sorted(
                    candidates,
                    key=lambda s: (s.quality_score, -s.row_index),
                    reverse=True,
                )
                chosen_seats = ranked[: entry.seat_count]

        hold = SeatHold(
            event_id=event.id,
            user_id=entry.user_id,
            seat_count=entry.seat_count,
            status=HoldStatus.ACTIVE,
            expires_at=offer_expires,
            created_at=now,
            updated_at=now,
        )
        db.add(hold)
        db.flush()

        for seat in chosen_seats:
            db.add(
                SeatAllocation(
                    event_id=event.id,
                    seat_id=seat.id,
                    hold_id=hold.id,
                    status=SeatAllocationStatus.HELD,
                    created_at=now,
                    updated_at=now,
                )
            )
        chosen_ids = {s.id for s in chosen_seats}
        if chosen_ids:
            open_pool = [s for s in open_pool if s.id not in chosen_ids]

        entry.status = WaitlistStatus.OFFERED
        entry.offered_hold_id = hold.id
        entry.offer_expires_at = offer_expires
        entry.promoted_at = now
        entry.updated_at = now
        remaining -= entry.seat_count
        promoted.append(entry)

    return promoted


def get_events_availability_map(
    db: Session,
    events: Sequence[Event],
    now: datetime | None = None,
) -> dict[UUID, EventAvailability]:
    """Batch-calculate live event availability across multiple events in O(1) SQL queries."""
    if not events:
        return {}

    current_time = now or utc_now()
    event_ids = [ev.id for ev in events]

    held_rows = db.execute(
        select(
            SeatHold.event_id,
            func.coalesce(func.sum(SeatHold.seat_count), 0),
        )
        .where(
            SeatHold.event_id.in_(event_ids),
            SeatHold.status == HoldStatus.ACTIVE,
            SeatHold.expires_at > current_time,
        )
        .group_by(SeatHold.event_id)
    ).all()
    held_map: dict[UUID, int] = {row[0]: int(row[1] or 0) for row in held_rows}

    booked_rows = db.execute(
        select(
            Booking.event_id,
            func.coalesce(func.sum(Booking.seat_count), 0),
        )
        .where(
            Booking.event_id.in_(event_ids),
            Booking.status == BookingStatus.CONFIRMED,
        )
        .group_by(Booking.event_id)
    ).all()
    booked_map: dict[UUID, int] = {row[0]: int(row[1] or 0) for row in booked_rows}

    result: dict[UUID, EventAvailability] = {}
    for ev in events:
        active_int = held_map.get(ev.id, 0)
        confirmed_int = booked_map.get(ev.id, 0)
        result[ev.id] = EventAvailability(
            capacity=ev.capacity,
            active_holds=active_int,
            confirmed_bookings=confirmed_int,
            available_seats=compute_available_seats(
                ev.capacity, active_int, confirmed_int
            ),
        )
    return result


def get_event_availability(
    db: Session, event: Event, now: datetime | None = None
) -> EventAvailability:
    """Calculate live event availability excluding expired holds (G2, G5)."""
    current_time = now or utc_now()
    active_holds = db.scalar(
        select(func.coalesce(func.sum(SeatHold.seat_count), 0)).where(
            SeatHold.event_id == event.id,
            SeatHold.status == HoldStatus.ACTIVE,
            SeatHold.expires_at > current_time,
        )
    )
    confirmed_bookings = db.scalar(
        select(func.coalesce(func.sum(Booking.seat_count), 0)).where(
            Booking.event_id == event.id,
            Booking.status == BookingStatus.CONFIRMED,
        )
    )
    active_int = int(active_holds or 0)
    confirmed_int = int(confirmed_bookings or 0)
    return EventAvailability(
        capacity=event.capacity,
        active_holds=active_int,
        confirmed_bookings=confirmed_int,
        available_seats=compute_available_seats(
            event.capacity, active_int, confirmed_int
        ),
    )


def create_hold(
    db: Session,
    *,
    user_id: UUID,
    event_id: UUID,
    seat_count: int | None = None,
    hold_duration_seconds: int,
    seat_ids: list[UUID] | None = None,
    auto_pick_seats: bool = False,
) -> SeatHold:
    """Atomically reserve 1..N seats (optionally specific EventSeat IDs) under row locks (G1, G2, G5)."""
    if seat_ids is not None:
        if len(set(seat_ids)) != len(seat_ids):
            raise ConflictError(
                "Duplicate seat IDs are not allowed",
                error_code="DUPLICATE_SEAT_IDS",
            )
        resolved_count = len(seat_ids)
        if seat_count is not None and seat_count != resolved_count:
            raise ConflictError(
                "seat_count must match the number of selected seats",
                error_code="SEAT_COUNT_MISMATCH",
            )
    else:
        resolved_count = seat_count or 0

    if resolved_count < 1 or resolved_count > 50:
        raise ConflictError(
            "Seat count must be between 1 and 50",
            error_code="INVALID_SEATS",
        )

    try:
        event = lock_event_for_update(db, event_id)
        if event.status != EventStatus.PUBLISHED:
            raise ConflictError(
                "Cannot hold seats for a cancelled event",
                error_code="EVENT_CANCELLED",
            )

        now = utc_now()
        expired_count = expire_event_holds_in_tx(db, event.id, now=now)
        if expired_count > 0:
            promote_waitlist_in_tx(
                db,
                event,
                now=now,
                offer_window_seconds=get_settings().waitlist_offer_window_seconds,
            )
        availability = get_event_availability(db, event, now=now)

        if resolved_count > availability.available_seats:
            raise ConflictError(
                f"Only {availability.available_seats} seat(s) available for this event",
                error_code="INSUFFICIENT_SEATS",
            )

        chosen_seats: list[EventSeat] = []
        if seat_ids is not None:
            if event.seating_mode != "assigned":
                raise ConflictError(
                    "This event uses General Admission seating and does not accept specific seat IDs",
                    error_code="SEAT_SELECTION_UNSUPPORTED",
                )
            sorted_ids = sorted(seat_ids)
            locked_seats = list(
                db.scalars(
                    select(EventSeat)
                    .where(
                        EventSeat.event_id == event.id,
                        EventSeat.id.in_(sorted_ids),
                    )
                    .order_by(EventSeat.id.asc())
                    .with_for_update()
                ).all()
            )
            if len(locked_seats) != len(sorted_ids):
                raise NotFoundError(
                    "One or more selected seats do not exist for this event",
                    error_code="SEAT_NOT_FOUND",
                )
            disabled = [s.seat_label for s in locked_seats if s.is_disabled]
            if disabled:
                raise ConflictError(
                    f"Seat(s) {', '.join(disabled)} are disabled and cannot be reserved",
                    error_code="SEAT_DISABLED",
                )
            conflicting_allocs = list(
                db.scalars(
                    select(SeatAllocation)
                    .where(
                        SeatAllocation.seat_id.in_(sorted_ids),
                        SeatAllocation.status.in_(
                            [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                        ),
                    )
                ).all()
            )
            if conflicting_allocs:
                label_by_id = {s.id: s.seat_label for s in locked_seats}
                taken = sorted(
                    label_by_id.get(a.seat_id, str(a.seat_id))
                    for a in conflicting_allocs
                )
                raise ConflictError(
                    f"Seat(s) {', '.join(taken)} are no longer available",
                    error_code="SEAT_ALREADY_RESERVED",
                )
            seat_map_by_id = {s.id: s for s in locked_seats}
            chosen_seats = [seat_map_by_id[sid] for sid in seat_ids]
        elif event.seating_mode == "assigned":
            ensure_event_seats_generated(db, event)
            chosen_seats = pick_auto_seats_in_tx(
                db, event, resolved_count, now=now
            )

        hold = SeatHold(
            event_id=event.id,
            user_id=user_id,
            seat_count=resolved_count,
            status=HoldStatus.ACTIVE,
            expires_at=now + timedelta(seconds=hold_duration_seconds),
        )
        db.add(hold)
        db.flush()

        for seat in chosen_seats:
            db.add(
                SeatAllocation(
                    event_id=event.id,
                    seat_id=seat.id,
                    hold_id=hold.id,
                    status=SeatAllocationStatus.HELD,
                    created_at=now,
                    updated_at=now,
                )
            )

        db.commit()
        db.refresh(hold)
        return hold
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "One or more selected seats were just reserved by another attendee",
            error_code="SEAT_ALREADY_RESERVED",
        ) from exc
    except Exception:
        db.rollback()
        raise


def _resolve_existing_idempotency(
    db: Session,
    *,
    user_id: UUID,
    idempotency_key: str,
    request_hash: str,
) -> Booking | None:
    """Return existing booking for matching idempotency record or raise on key reuse conflict."""
    record = db.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.user_id == user_id,
            IdempotencyRecord.idempotency_key == idempotency_key,
        )
    )
    if record is None:
        return None
    if record.request_hash != request_hash:
        raise ConflictError(
            "Idempotency-Key cannot be reused for a different request",
            error_code="IDEMPOTENCY_KEY_REUSED",
        )
    booking = db.get(Booking, record.booking_id)
    if booking is None:
        raise NotFoundError("Recorded booking not found", error_code="BOOKING_NOT_FOUND")
    return booking


def confirm_hold(
    db: Session,
    *,
    user_id: UUID,
    hold_id: UUID,
    idempotency_key: str,
) -> tuple[Booking, bool]:
    """Confirm an active hold into a booking using consistent locking and idempotency (G1-G5)."""
    cleaned_key = idempotency_key.strip()
    if not cleaned_key or len(cleaned_key) > 128:
        raise ConflictError(
            "Idempotency-Key header must be between 1 and 128 characters",
            error_code="INVALID_IDEMPOTENCY_KEY",
        )

    request_hash = compute_confirm_request_hash(user_id, hold_id)

    existing_booking = _resolve_existing_idempotency(
        db,
        user_id=user_id,
        idempotency_key=cleaned_key,
        request_hash=request_hash,
    )
    if existing_booking is not None:
        return existing_booking, True

    hold_meta = db.scalar(select(SeatHold).where(SeatHold.id == hold_id))
    if hold_meta is None:
        raise NotFoundError("Seat hold not found", error_code="HOLD_NOT_FOUND")
    hold_event_id = hold_meta.event_id

    try:
        # Canonical lock order: Event first, then SeatHold.
        event = lock_event_for_update(db, hold_event_id)

        # Re-check idempotency after acquiring the event lock to handle concurrent retries.
        existing_booking = _resolve_existing_idempotency(
            db,
            user_id=user_id,
            idempotency_key=cleaned_key,
            request_hash=request_hash,
        )
        if existing_booking is not None:
            db.commit()
            return existing_booking, True

        hold = db.scalar(
            select(SeatHold).where(SeatHold.id == hold_id).with_for_update()
        )
        if hold is None:
            raise NotFoundError("Seat hold not found", error_code="HOLD_NOT_FOUND")

        if hold.user_id != user_id:
            raise ForbiddenError(
                "You do not own this seat hold", error_code="NOT_HOLD_OWNER"
            )

        now = utc_now()
        if hold.status == HoldStatus.ACTIVE and hold.expires_at <= now:
            hold.status = HoldStatus.EXPIRED
            hold.updated_at = now
            db.execute(
                update(SeatAllocation)
                .where(
                    SeatAllocation.hold_id == hold.id,
                    SeatAllocation.status == SeatAllocationStatus.HELD,
                )
                .values(status=SeatAllocationStatus.EXPIRED, updated_at=now)
            )
            offer_res = db.execute(
                update(WaitlistEntry)
                .where(
                    WaitlistEntry.offered_hold_id == hold.id,
                    WaitlistEntry.status == WaitlistStatus.OFFERED,
                )
                .values(
                    status=WaitlistStatus.EXPIRED,
                    resolved_at=now,
                    updated_at=now,
                )
            )
            if isinstance(offer_res.rowcount, int) and offer_res.rowcount > 0:
                db.flush()
                promote_waitlist_in_tx(
                    db,
                    event,
                    now=now,
                    offer_window_seconds=get_settings().waitlist_offer_window_seconds,
                )
            db.commit()
            raise GoneError(
                "Seat hold has expired and seats have been released",
                error_code="HOLD_EXPIRED",
            )

        if hold.status == HoldStatus.CONFIRMED:
            raise ConflictError(
                "Seat hold has already been confirmed",
                error_code="HOLD_ALREADY_CONFIRMED",
            )

        if hold.status != HoldStatus.ACTIVE:
            raise ConflictError(
                f"Seat hold cannot be confirmed from status '{hold.status.value}'",
                error_code="INVALID_HOLD_STATE",
            )

        if event.status != EventStatus.PUBLISHED:
            raise ConflictError(
                "Cannot confirm hold for a cancelled event",
                error_code="EVENT_CANCELLED",
            )

        hold.status = HoldStatus.CONFIRMED
        hold.updated_at = now

        booking = Booking(
            event_id=event.id,
            user_id=user_id,
            hold_id=hold.id,
            seat_count=hold.seat_count,
            status=BookingStatus.CONFIRMED,
            idempotency_key=cleaned_key,
        )
        db.add(booking)
        db.flush()

        db.execute(
            update(SeatAllocation)
            .where(
                SeatAllocation.hold_id == hold.id,
                SeatAllocation.status == SeatAllocationStatus.HELD,
            )
            .values(
                status=SeatAllocationStatus.BOOKED,
                booking_id=booking.id,
                updated_at=now,
            )
        )
        db.execute(
            update(WaitlistEntry)
            .where(
                WaitlistEntry.offered_hold_id == hold.id,
                WaitlistEntry.status == WaitlistStatus.OFFERED,
            )
            .values(
                status=WaitlistStatus.ACCEPTED,
                resolved_at=now,
                updated_at=now,
            )
        )
        db.execute(
            update(GroupMember)
            .where(
                GroupMember.hold_id == hold.id,
                GroupMember.status == GroupMemberStatus.CLAIMED,
            )
            .values(
                status=GroupMemberStatus.CONFIRMED,
                booking_id=booking.id,
                confirmed_at=now,
                updated_at=now,
            )
        )
        if isinstance(db, Session):
            confirmed_group_ids = list(
                db.scalars(
                    select(GroupMember.group_id).where(
                        GroupMember.hold_id == hold.id,
                        GroupMember.booking_id == booking.id,
                    )
                ).all()
            )
            for gid in confirmed_group_ids:
                grp = db.get(GroupBooking, gid)
                if grp is not None and grp.status == GroupBookingStatus.OPEN:
                    confirmed_cnt = int(
                        db.scalar(
                            select(func.count(GroupMember.id)).where(
                                GroupMember.group_id == gid,
                                GroupMember.status == GroupMemberStatus.CONFIRMED,
                            )
                        )
                        or 0
                    )
                    if confirmed_cnt >= grp.target_size:
                        grp.status = GroupBookingStatus.COMPLETED
                        grp.updated_at = now

        idempotency_record = IdempotencyRecord(
            user_id=user_id,
            idempotency_key=cleaned_key,
            operation="confirm_hold",
            request_hash=request_hash,
            booking_id=booking.id,
            resource_type="booking",
            resource_id=booking.id,
            response_status=201,
        )
        db.add(idempotency_record)
        db.commit()
        db.refresh(booking)
        return booking, False
    except IntegrityError:
        # Handles cross-event concurrent reuse of the same (user_id, idempotency_key).
        db.rollback()
        existing_booking = _resolve_existing_idempotency(
            db,
            user_id=user_id,
            idempotency_key=cleaned_key,
            request_hash=request_hash,
        )
        if existing_booking is not None:
            return existing_booking, True
        raise ConflictError(
            "Confirmation conflicted with an existing booking or idempotency record",
            error_code="CONFIRMATION_CONFLICT",
        )
    except Exception:
        db.rollback()
        raise


def release_hold(
    db: Session, *, user_id: UUID, hold_id: UUID
) -> SeatHold:
    """Release an active hold owned by the user under consistent Event->Hold lock order (G4, G5)."""
    hold_meta = db.scalar(select(SeatHold).where(SeatHold.id == hold_id))
    if hold_meta is None:
        raise NotFoundError("Seat hold not found", error_code="HOLD_NOT_FOUND")

    try:
        event = lock_event_for_update(db, hold_meta.event_id)
        hold = db.scalar(
            select(SeatHold).where(SeatHold.id == hold_id).with_for_update()
        )
        if hold is None:
            raise NotFoundError("Seat hold not found", error_code="HOLD_NOT_FOUND")

        if hold.user_id != user_id:
            raise ForbiddenError(
                "You do not own this seat hold", error_code="NOT_HOLD_OWNER"
            )

        now = utc_now()
        if hold.status == HoldStatus.ACTIVE and hold.expires_at <= now:
            hold.status = HoldStatus.EXPIRED
            hold.updated_at = now
            db.execute(
                update(SeatAllocation)
                .where(
                    SeatAllocation.hold_id == hold.id,
                    SeatAllocation.status == SeatAllocationStatus.HELD,
                )
                .values(status=SeatAllocationStatus.EXPIRED, updated_at=now)
            )
            offer_res = db.execute(
                update(WaitlistEntry)
                .where(
                    WaitlistEntry.offered_hold_id == hold.id,
                    WaitlistEntry.status == WaitlistStatus.OFFERED,
                )
                .values(
                    status=WaitlistStatus.EXPIRED,
                    resolved_at=now,
                    updated_at=now,
                )
            )
            if isinstance(offer_res.rowcount, int) and offer_res.rowcount > 0:
                db.flush()
                promote_waitlist_in_tx(
                    db,
                    event,
                    now=now,
                    offer_window_seconds=get_settings().waitlist_offer_window_seconds,
                )
            db.commit()
            raise GoneError(
                "Seat hold has already expired",
                error_code="HOLD_EXPIRED",
            )

        if hold.status != HoldStatus.ACTIVE:
            raise ConflictError(
                f"Seat hold cannot be cancelled from status '{hold.status.value}'",
                error_code="INVALID_HOLD_STATE",
            )

        hold.status = HoldStatus.RELEASED
        hold.updated_at = now
        db.execute(
            update(SeatAllocation)
            .where(
                SeatAllocation.hold_id == hold.id,
                SeatAllocation.status == SeatAllocationStatus.HELD,
            )
            .values(status=SeatAllocationStatus.RELEASED, updated_at=now)
        )
        db.execute(
            update(WaitlistEntry)
            .where(
                WaitlistEntry.offered_hold_id == hold.id,
                WaitlistEntry.status == WaitlistStatus.OFFERED,
            )
            .values(
                status=WaitlistStatus.CANCELLED,
                resolved_at=now,
                updated_at=now,
            )
        )
        db.execute(
            update(GroupMember)
            .where(
                GroupMember.hold_id == hold.id,
                GroupMember.status == GroupMemberStatus.CLAIMED,
            )
            .values(
                status=GroupMemberStatus.JOINED,
                hold_id=None,
                claimed_at=None,
                updated_at=now,
            )
        )
        db.flush()
        promote_waitlist_in_tx(
            db,
            event,
            now=now,
            offer_window_seconds=get_settings().waitlist_offer_window_seconds,
        )
        db.commit()
        db.refresh(hold)
        return hold
    except Exception:
        db.rollback()
        raise


def cancel_booking(
    db: Session, *, user_id: UUID, booking_id: UUID
) -> Booking:
    """Cancel a confirmed booking owned by the user under Event->Booking lock order (G4, G5)."""
    booking_meta = db.scalar(select(Booking).where(Booking.id == booking_id))
    if booking_meta is None:
        raise NotFoundError("Booking not found", error_code="BOOKING_NOT_FOUND")

    try:
        event = lock_event_for_update(db, booking_meta.event_id)
        booking = db.scalar(
            select(Booking).where(Booking.id == booking_id).with_for_update()
        )
        if booking is None:
            raise NotFoundError("Booking not found", error_code="BOOKING_NOT_FOUND")

        if booking.user_id != user_id:
            raise ForbiddenError(
                "You do not own this booking", error_code="NOT_BOOKING_OWNER"
            )

        if booking.status != BookingStatus.CONFIRMED:
            raise ConflictError(
                "Booking is already cancelled",
                error_code="BOOKING_ALREADY_CANCELLED",
            )

        now = utc_now()
        booking.status = BookingStatus.CANCELLED
        booking.cancelled_at = now
        booking.updated_at = now
        db.execute(
            update(SeatAllocation)
            .where(
                SeatAllocation.booking_id == booking.id,
                SeatAllocation.status == SeatAllocationStatus.BOOKED,
            )
            .values(status=SeatAllocationStatus.CANCELLED, updated_at=now)
        )
        db.execute(
            update(GroupMember)
            .where(
                GroupMember.booking_id == booking.id,
                GroupMember.status == GroupMemberStatus.CONFIRMED,
            )
            .values(status=GroupMemberStatus.CANCELLED, updated_at=now)
        )
        db.flush()

        if isinstance(db, Session):
            affected_group_ids = list(
                db.scalars(
                    select(GroupMember.group_id)
                    .where(
                        GroupMember.booking_id == booking.id,
                        GroupMember.status == GroupMemberStatus.CANCELLED,
                    )
                    .distinct()
                ).all()
            )
            if affected_group_ids:
                availability_after_cancel = get_event_availability(db, event, now=now)
                locked_groups = list(
                    db.scalars(
                        select(GroupBooking)
                        .where(GroupBooking.id.in_(affected_group_ids))
                        .order_by(GroupBooking.id.asc())
                        .with_for_update()
                    ).all()
                )
                for grp in locked_groups:
                    # Reopen only COMPLETED groups within active window & capacity; never reopen EXPIRED/CANCELLED.
                    if grp.status != GroupBookingStatus.COMPLETED:
                        continue
                    if event.status != EventStatus.PUBLISHED or grp.expires_at <= now:
                        continue
                    if availability_after_cancel.available_seats < 1:
                        continue
                    members = list(
                        db.scalars(
                            select(GroupMember).where(GroupMember.group_id == grp.id)
                        ).all()
                    )
                    confirmed_cnt = sum(
                        1 for m in members if m.status == GroupMemberStatus.CONFIRMED
                    )
                    active_cnt = sum(
                        1
                        for m in members
                        if m.status
                        in {
                            GroupMemberStatus.INVITED,
                            GroupMemberStatus.JOINED,
                            GroupMemberStatus.CLAIMED,
                            GroupMemberStatus.CONFIRMED,
                        }
                    )
                    if confirmed_cnt < grp.target_size and active_cnt < grp.target_size:
                        grp.status = GroupBookingStatus.OPEN
                        grp.updated_at = now

        promote_waitlist_in_tx(
            db,
            event,
            now=now,
            offer_window_seconds=get_settings().waitlist_offer_window_seconds,
        )
        db.commit()
        db.refresh(booking)
        return booking
    except Exception:
        db.rollback()
        raise


def update_event(
    db: Session,
    *,
    organiser_id: UUID,
    event_id: UUID,
    payload: EventUpdateRequest,
) -> Event:
    """Update an organiser's event while protecting committed capacity under row lock."""
    try:
        event = lock_event_for_update(db, event_id)
        if event.organiser_id != organiser_id:
            raise ForbiddenError(
                "Only the event organiser can modify this event",
                error_code="NOT_EVENT_ORGANISER",
            )

        now = utc_now()
        expire_event_holds_in_tx(db, event.id, now=now)

        if payload.capacity is not None:
            availability = get_event_availability(db, event, now=now)
            committed = availability.active_holds + availability.confirmed_bookings
            if payload.capacity < committed:
                raise ConflictError(
                    f"Capacity cannot be reduced below {committed} currently held/booked seat(s)",
                    error_code="CAPACITY_BELOW_COMMITTED",
                )
            event.capacity = payload.capacity

        if payload.title is not None:
            event.title = payload.title.strip()
        if payload.description is not None:
            event.description = payload.description.strip()
        if payload.venue is not None:
            event.venue = payload.venue.strip()
        if payload.starts_at is not None:
            event.starts_at = payload.starts_at
        if payload.price_cents is not None:
            event.price_cents = payload.price_cents
        if payload.category is not None:
            event.category = payload.category
        if payload.seating_mode is not None:
            event.seating_mode = payload.seating_mode
        if payload.layout_rows is not None:
            event.layout_rows = payload.layout_rows
        if payload.layout_cols is not None:
            event.layout_cols = payload.layout_cols
        if payload.status is not None:
            event.status = payload.status

        if event.seating_mode == "assigned":
            has_seats = db.scalar(
                select(EventSeat.id).where(EventSeat.event_id == event.id).limit(1)
            )
            if has_seats is None:
                ensure_event_seats_generated(
                    db,
                    event,
                    layout_rows=payload.layout_rows,
                    layout_cols=payload.layout_cols,
                )

        event.updated_at = now
        if payload.capacity is not None and event.status == EventStatus.PUBLISHED:
            db.flush()
            promote_waitlist_in_tx(
                db,
                event,
                now=now,
                offer_window_seconds=get_settings().waitlist_offer_window_seconds,
            )
        db.commit()
        db.refresh(event)
        return event
    except Exception:
        db.rollback()
        raise


def configure_event_seat_map(
    db: Session,
    *,
    organiser_id: UUID,
    event_id: UUID,
    payload: SeatMapConfigureRequest,
) -> Event:
    """Configure or regenerate an event's seat layout when no seat allocations are active."""
    try:
        event = lock_event_for_update(db, event_id)
        if event.organiser_id != organiser_id:
            raise ForbiddenError(
                "Only the event organiser can configure this seat map",
                error_code="NOT_EVENT_ORGANISER",
            )

        now = utc_now()
        expire_event_holds_in_tx(db, event.id, now=now)

        active_seat_allocs = db.scalar(
            select(func.count(SeatAllocation.id)).where(
                SeatAllocation.event_id == event.id,
                SeatAllocation.status.in_(
                    [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                ),
            )
        )
        if int(active_seat_allocs or 0) > 0:
            raise ConflictError(
                "Cannot rebuild the seat map while seats are actively held or booked; toggle individual open seats instead.",
                error_code="SEAT_MAP_IN_USE",
            )

        existing_seats = list(
            db.scalars(select(EventSeat).where(EventSeat.event_id == event.id)).all()
        )
        for s in existing_seats:
            db.delete(s)
        db.flush()

        if payload.seating_mode == "general":
            event.seating_mode = "general"
            event.layout_rows = None
            event.layout_cols = None
        else:
            event.seating_mode = "assigned"
            rows, cols, new_seats = generate_seat_rows_for_event(
                event,
                layout_rows=payload.layout_rows,
                layout_cols=payload.layout_cols,
                disabled_labels=set(payload.disabled_seat_labels),
            )
            enabled_count = sum(1 for s in new_seats if not s.is_disabled)
            availability = get_event_availability(db, event, now=now)
            committed = availability.active_holds + availability.confirmed_bookings
            if enabled_count < committed:
                raise ConflictError(
                    f"Enabled seats ({enabled_count}) cannot be less than {committed} committed seat(s).",
                    error_code="CAPACITY_BELOW_COMMITTED",
                )
            event.capacity = enabled_count
            event.layout_rows = rows
            event.layout_cols = cols
            db.add_all(new_seats)

        event.updated_at = now
        db.commit()
        db.refresh(event)
        return event
    except Exception:
        db.rollback()
        raise


def toggle_event_seat_disabled(
    db: Session,
    *,
    organiser_id: UUID,
    event_id: UUID,
    seat_id: UUID,
    is_disabled: bool,
) -> EventSeat:
    """Enable or disable a single open seat while keeping G5 capacity synchronized."""
    try:
        event = lock_event_for_update(db, event_id)
        if event.organiser_id != organiser_id:
            raise ForbiddenError(
                "Only the event organiser can modify seats on this event",
                error_code="NOT_EVENT_ORGANISER",
            )

        now = utc_now()
        expire_event_holds_in_tx(db, event.id, now=now)

        seat = db.scalar(
            select(EventSeat)
            .where(EventSeat.id == seat_id, EventSeat.event_id == event.id)
            .with_for_update()
        )
        if seat is None:
            raise NotFoundError("Seat not found for this event", error_code="SEAT_NOT_FOUND")

        if seat.is_disabled == is_disabled:
            db.commit()
            return seat

        if is_disabled:
            in_use = db.scalar(
                select(SeatAllocation.id).where(
                    SeatAllocation.seat_id == seat.id,
                    SeatAllocation.status.in_(
                        [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                    ),
                )
            )
            if in_use is not None:
                raise ConflictError(
                    f"Seat {seat.seat_label} is currently held or booked and cannot be disabled.",
                    error_code="SEAT_ALREADY_RESERVED",
                )
            availability = get_event_availability(db, event, now=now)
            committed = availability.active_holds + availability.confirmed_bookings
            if event.capacity - 1 < committed:
                raise ConflictError(
                    "Disabling this seat would reduce sellable capacity below active holds/bookings.",
                    error_code="CAPACITY_BELOW_COMMITTED",
                )
            seat.is_disabled = True
            event.capacity -= 1
        else:
            seat.is_disabled = False
            event.capacity += 1
            if event.status == EventStatus.PUBLISHED:
                db.flush()
                promote_waitlist_in_tx(
                    db,
                    event,
                    now=now,
                    offer_window_seconds=get_settings().waitlist_offer_window_seconds,
                )

        event.updated_at = now
        db.commit()
        db.refresh(seat)
        return seat
    except Exception:
        db.rollback()
        raise


def expire_stale_holds(db: Session, now: datetime | None = None) -> int:
    """Expire overdue holds & FairQueue offers per event and promote next eligible waiters (G2)."""
    current_time = now or utc_now()
    hold_event_ids = set(
        db.scalars(
            select(SeatHold.event_id)
            .where(
                SeatHold.status == HoldStatus.ACTIVE,
                SeatHold.expires_at <= current_time,
            )
            .distinct()
        ).all()
    )
    offer_event_ids = set(
        db.scalars(
            select(WaitlistEntry.event_id)
            .where(
                WaitlistEntry.status == WaitlistStatus.OFFERED,
                WaitlistEntry.offer_expires_at <= current_time,
            )
            .distinct()
        ).all()
    )
    group_event_ids = set(
        db.scalars(
            select(GroupBooking.event_id)
            .where(
                GroupBooking.status == GroupBookingStatus.OPEN,
                GroupBooking.expires_at <= current_time,
            )
            .distinct()
        ).all()
    )
    event_ids = sorted(hold_event_ids | offer_event_ids | group_event_ids)
    db.commit()

    offer_window = get_settings().waitlist_offer_window_seconds
    total_expired = 0
    for event_id in event_ids:
        try:
            event = lock_event_for_update(db, event_id)
            expired_here = expire_event_holds_in_tx(db, event_id, now=current_time)
            total_expired += expired_here
            if expired_here > 0:
                promote_waitlist_in_tx(
                    db,
                    event,
                    now=current_time,
                    offer_window_seconds=offer_window,
                )
            db.commit()
        except Exception:
            db.rollback()
            raise
    return total_expired

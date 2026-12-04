import hashlib
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    GoneError,
    NotFoundError,
)
from app.models.booking import Booking, BookingStatus
from app.models.event import Event, EventStatus
from app.models.hold import HoldStatus, SeatHold
from app.models.idempotency import IdempotencyRecord
from app.schemas.event import EventAvailability, EventUpdateRequest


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
    """Mark overdue active holds for a locked event as expired within the active transaction."""
    current_time = now or utc_now()
    result = db.execute(
        update(SeatHold)
        .where(
            SeatHold.event_id == event_id,
            SeatHold.status == HoldStatus.ACTIVE,
            SeatHold.expires_at <= current_time,
        )
        .values(status=HoldStatus.EXPIRED, updated_at=current_time)
    )
    return int(result.rowcount or 0)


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
    seat_count: int,
    hold_duration_seconds: int,
) -> SeatHold:
    """Atomically reserve 1..N seats for an event under a PostgreSQL row lock (G1, G2, G5)."""
    if seat_count < 1:
        raise ConflictError("Seat count must be at least 1", error_code="INVALID_SEATS")

    try:
        event = lock_event_for_update(db, event_id)
        if event.status != EventStatus.PUBLISHED:
            raise ConflictError(
                "Cannot hold seats for a cancelled event",
                error_code="EVENT_CANCELLED",
            )

        now = utc_now()
        expire_event_holds_in_tx(db, event.id, now=now)
        availability = get_event_availability(db, event, now=now)

        if seat_count > availability.available_seats:
            raise ConflictError(
                f"Only {availability.available_seats} seat(s) available for this event",
                error_code="INSUFFICIENT_SEATS",
            )

        hold = SeatHold(
            event_id=event.id,
            user_id=user_id,
            seat_count=seat_count,
            status=HoldStatus.ACTIVE,
            expires_at=now + timedelta(seconds=hold_duration_seconds),
        )
        db.add(hold)
        db.commit()
        db.refresh(hold)
        return hold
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

        idempotency_record = IdempotencyRecord(
            user_id=user_id,
            idempotency_key=cleaned_key,
            operation="confirm_hold",
            request_hash=request_hash,
            booking_id=booking.id,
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
        lock_event_for_update(db, hold_meta.event_id)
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
        lock_event_for_update(db, booking_meta.event_id)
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
        if payload.status is not None:
            event.status = payload.status

        event.updated_at = now
        db.commit()
        db.refresh(event)
        return event
    except Exception:
        db.rollback()
        raise


def expire_stale_holds(db: Session, now: datetime | None = None) -> int:
    """Expire overdue holds per event using the canonical Event->SeatHold lock order (G2)."""
    current_time = now or utc_now()
    event_ids = list(
        db.scalars(
            select(SeatHold.event_id)
            .where(
                SeatHold.status == HoldStatus.ACTIVE,
                SeatHold.expires_at <= current_time,
            )
            .distinct()
            .order_by(SeatHold.event_id.asc())
        ).all()
    )
    db.commit()

    total_expired = 0
    for event_id in event_ids:
        try:
            lock_event_for_update(db, event_id)
            total_expired += expire_event_holds_in_tx(db, event_id, now=current_time)
            db.commit()
        except Exception:
            db.rollback()
            raise
    return total_expired

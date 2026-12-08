from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.booking import Booking
from app.models.event import Event
from app.models.hold import HoldStatus, SeatHold
from app.models.seat import EventSeat, SeatAllocation, SeatAllocationStatus
from app.models.waitlist import WaitlistEntry, WaitlistStatus
from app.schemas.booking import BookingOut
from app.schemas.event import EventAvailability, EventOut
from app.schemas.hold import HoldOut
from app.schemas.waitlist import WaitlistEntryOut
from app.services.categories import infer_event_category
from app.services.inventory import (
    get_event_availability,
    get_events_availability_map,
    utc_now,
)


def resolve_hold_status(hold: SeatHold, now: datetime) -> HoldStatus:
    """Return effective hold status treating overdue active holds as expired."""
    if hold.status == HoldStatus.ACTIVE and hold.expires_at <= now:
        return HoldStatus.EXPIRED
    return hold.status


def load_waitlist_counts_map(
    db: Session, event_ids: Sequence[UUID]
) -> dict[UUID, tuple[int, int, int]]:
    """Batch-load (waiting_count, offered_count, promoted_total) per event."""
    if not event_ids:
        return {}
    rows = db.execute(
        select(
            WaitlistEntry.event_id,
            WaitlistEntry.status,
            func.count(WaitlistEntry.id),
        )
        .where(WaitlistEntry.event_id.in_(list(event_ids)))
        .group_by(WaitlistEntry.event_id, WaitlistEntry.status)
    ).all()
    grouped: dict[UUID, dict[WaitlistStatus, int]] = {}
    for ev_id, w_status, cnt in rows:
        grouped.setdefault(ev_id, {})[w_status] = int(cnt or 0)
    result: dict[UUID, tuple[int, int, int]] = {}
    for ev_id in event_ids:
        c = grouped.get(ev_id, {})
        waiting = c.get(WaitlistStatus.WAITING, 0)
        offered = c.get(WaitlistStatus.OFFERED, 0)
        promoted = offered + c.get(WaitlistStatus.ACCEPTED, 0) + c.get(WaitlistStatus.EXPIRED, 0)
        result[ev_id] = (waiting, offered, promoted)
    return result


def to_event_out(
    event: Event,
    availability: EventAvailability,
    *,
    waitlist_counts: tuple[int, int, int] = (0, 0, 0),
) -> EventOut:
    """Serialize an Event ORM model with precomputed live availability and waitlist counts."""
    resolved_category = event.category or infer_event_category(
        event.title, event.description, event.venue
    )
    resolved_mode = event.seating_mode or "general"
    return EventOut(
        id=event.id,
        organiser_id=event.organiser_id,
        organiser_name=event.organiser.full_name if event.organiser else None,
        title=event.title,
        description=event.description,
        venue=event.venue,
        starts_at=event.starts_at,
        capacity=event.capacity,
        price_cents=event.price_cents,
        category=resolved_category,
        seating_mode=resolved_mode,
        layout_rows=event.layout_rows,
        layout_cols=event.layout_cols,
        status=event.status,
        created_at=event.created_at,
        availability=availability,
        waitlist_waiting_count=waitlist_counts[0],
        waitlist_offered_count=waitlist_counts[1],
        waitlist_promoted_count=waitlist_counts[2],
    )


def serialize_event(
    db: Session,
    event: Event,
    *,
    now: datetime | None = None,
) -> EventOut:
    """Serialize a single Event with live database availability and waitlist counts."""
    availability = get_event_availability(db, event, now=now)
    wl_map = load_waitlist_counts_map(db, [event.id])
    return to_event_out(
        event, availability, waitlist_counts=wl_map.get(event.id, (0, 0, 0))
    )


def serialize_events(
    db: Session,
    events: Sequence[Event],
    *,
    now: datetime | None = None,
) -> list[EventOut]:
    """Serialize a batch of events using constant-count batched SQL queries."""
    if not events:
        return []
    availability_map = get_events_availability_map(db, events, now=now)
    wl_map = load_waitlist_counts_map(db, [ev.id for ev in events])
    return [
        to_event_out(
            event,
            availability_map[event.id],
            waitlist_counts=wl_map.get(event.id, (0, 0, 0)),
        )
        for event in events
    ]


def load_hold_seats_map(
    db: Session, hold_ids: Sequence[UUID]
) -> dict[UUID, list[tuple[UUID, str]]]:
    """Batch-load seat (id, label) pairs per hold ordered by row and seat number."""
    if not hold_ids:
        return {}
    rows = db.execute(
        select(
            SeatAllocation.hold_id,
            EventSeat.id,
            EventSeat.seat_label,
        )
        .join(EventSeat, EventSeat.id == SeatAllocation.seat_id)
        .where(
            SeatAllocation.hold_id.in_(list(hold_ids)),
            SeatAllocation.status.in_(
                [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
            ),
        )
        .order_by(EventSeat.row_index.asc(), EventSeat.seat_number.asc())
    ).all()
    mapping: dict[UUID, list[tuple[UUID, str]]] = {}
    for h_id, s_id, s_label in rows:
        mapping.setdefault(h_id, []).append((s_id, s_label))
    return mapping


def load_booking_seats_map(
    db: Session, booking_ids: Sequence[UUID]
) -> dict[UUID, list[str]]:
    """Batch-load seat labels per booking ordered by row and seat number."""
    if not booking_ids:
        return {}
    rows = db.execute(
        select(SeatAllocation.booking_id, EventSeat.seat_label)
        .join(EventSeat, EventSeat.id == SeatAllocation.seat_id)
        .where(
            SeatAllocation.booking_id.in_(list(booking_ids)),
            SeatAllocation.status != SeatAllocationStatus.RELEASED,
        )
        .order_by(EventSeat.row_index.asc(), EventSeat.seat_number.asc())
    ).all()
    mapping: dict[UUID, list[str]] = {}
    for b_id, s_label in rows:
        if b_id is not None:
            mapping.setdefault(b_id, []).append(s_label)
    return mapping


def to_hold_out(
    hold: SeatHold,
    *,
    event: Event | None = None,
    now: datetime | None = None,
    seats: list[tuple[UUID, str]] | None = None,
) -> HoldOut:
    """Serialize a SeatHold ORM model with normalized overdue expiration status."""
    current_time = now or utc_now()
    resolved_event = event if event is not None else hold.event
    seat_pairs = seats or []
    return HoldOut(
        id=hold.id,
        event_id=hold.event_id,
        event_title=resolved_event.title if resolved_event else None,
        event_venue=resolved_event.venue if resolved_event else None,
        event_starts_at=resolved_event.starts_at if resolved_event else None,
        event_price_cents=resolved_event.price_cents if resolved_event else None,
        user_id=hold.user_id,
        seat_count=hold.seat_count,
        seat_ids=[p[0] for p in seat_pairs],
        seat_labels=[p[1] for p in seat_pairs],
        status=resolve_hold_status(hold, current_time),
        expires_at=hold.expires_at,
        created_at=hold.created_at,
        server_time=current_time,
    )


def to_booking_out(
    booking: Booking,
    *,
    event: Event | None = None,
    idempotent_replay: bool = False,
    seat_labels: list[str] | None = None,
) -> BookingOut:
    """Serialize a Booking ORM model with optional replay flag and assigned seat labels."""
    resolved_event = event if event is not None else booking.event
    return BookingOut(
        id=booking.id,
        event_id=booking.event_id,
        event_title=resolved_event.title if resolved_event else None,
        event_venue=resolved_event.venue if resolved_event else None,
        event_starts_at=resolved_event.starts_at if resolved_event else None,
        event_price_cents=resolved_event.price_cents if resolved_event else None,
        user_id=booking.user_id,
        hold_id=booking.hold_id,
        seat_count=booking.seat_count,
        seat_labels=seat_labels if seat_labels is not None else [],
        status=booking.status,
        idempotency_key=booking.idempotency_key,
        created_at=booking.created_at,
        cancelled_at=booking.cancelled_at,
        idempotent_replay=idempotent_replay,
    )


def to_waitlist_entry_out(
    entry: WaitlistEntry,
    *,
    now: datetime,
    queue_position: int | None = None,
    total_waiting: int = 0,
    offered_seat_labels: list[str] | None = None,
) -> WaitlistEntryOut:
    """Serialize a FairQueue WaitlistEntry with live queue rank and offer deadline."""
    ev = entry.event
    effective_status = (
        WaitlistStatus.EXPIRED
        if entry.status == WaitlistStatus.OFFERED
        and entry.offer_expires_at is not None
        and entry.offer_expires_at <= now
        else entry.status
    )
    return WaitlistEntryOut(
        id=entry.id,
        event_id=entry.event_id,
        event_title=ev.title if ev else None,
        event_venue=ev.venue if ev else None,
        event_starts_at=ev.starts_at if ev else None,
        event_price_cents=ev.price_cents if ev else None,
        user_id=entry.user_id,
        seat_count=entry.seat_count,
        preferred_section=entry.preferred_section,
        status=effective_status,
        queue_position=queue_position if effective_status == WaitlistStatus.WAITING else None,
        people_ahead=(
            max(0, queue_position - 1)
            if queue_position is not None and effective_status == WaitlistStatus.WAITING
            else None
        ),
        total_waiting=total_waiting,
        offered_hold_id=entry.offered_hold_id,
        offered_seat_labels=offered_seat_labels if offered_seat_labels is not None else [],
        offer_expires_at=entry.offer_expires_at,
        promoted_at=entry.promoted_at,
        resolved_at=entry.resolved_at,
        created_at=entry.created_at,
        server_time=now,
    )

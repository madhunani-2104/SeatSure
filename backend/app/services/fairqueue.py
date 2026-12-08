from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    GoneError,
    NotFoundError,
)
from app.models.event import Event, EventStatus
from app.models.hold import HoldStatus, SeatHold
from app.models.seat import EventSeat, SeatAllocation, SeatAllocationStatus
from app.models.waitlist import WaitlistEntry, WaitlistStatus
from app.schemas.booking import BookingOut
from app.schemas.waitlist import EventWaitlistSummaryOut, WaitlistEntryOut
from app.services import inventory
from app.services.seat_intelligence import ensure_event_seats_generated, pick_auto_seats_in_tx
from app.services.serializers import (
    load_booking_seats_map,
    load_hold_seats_map,
    to_booking_out,
    to_waitlist_entry_out,
)


def _list_event_sections(db: Session, event: Event) -> list[str]:
    if event.seating_mode != "assigned":
        return []
    rows = list(
        db.execute(
            select(EventSeat.section, func.min(EventSeat.row_index))
            .where(EventSeat.event_id == event.id)
            .group_by(EventSeat.section)
            .order_by(func.min(EventSeat.row_index).asc())
        ).all()
    )
    return [row[0] for row in rows]


def _open_seats_in_section_count(
    db: Session, event_id: UUID, section_name: str
) -> int:
    all_section_seats = list(
        db.scalars(
            select(EventSeat.id).where(
                EventSeat.event_id == event_id,
                func.lower(EventSeat.section) == section_name.lower(),
                EventSeat.is_disabled.is_(False),
            )
        ).all()
    )
    if not all_section_seats:
        return 0
    taken = set(
        db.scalars(
            select(SeatAllocation.seat_id).where(
                SeatAllocation.event_id == event_id,
                SeatAllocation.seat_id.in_(all_section_seats),
                SeatAllocation.status.in_(
                    [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                ),
            )
        ).all()
    )
    return len(all_section_seats) - len(taken)


def join_waitlist(
    db: Session,
    *,
    user_id: UUID,
    event_id: UUID,
    seat_count: int,
    preferred_section: str | None = None,
) -> WaitlistEntryOut:
    """Add an authenticated user to an event's FairQueue waiting list under Event lock."""
    if seat_count < 1 or seat_count > 50:
        raise ConflictError(
            "Requested seat count must be between 1 and 50",
            error_code="INVALID_SEATS",
        )

    settings = get_settings()
    try:
        event = inventory.lock_event_for_update(db, event_id)
        if event.status != EventStatus.PUBLISHED:
            raise ConflictError(
                "Cannot join waiting list for a cancelled event",
                error_code="EVENT_CANCELLED",
            )

        now = inventory.utc_now()
        expired = inventory.expire_event_holds_in_tx(db, event.id, now=now)
        if expired > 0:
            inventory.promote_waitlist_in_tx(
                db,
                event,
                now=now,
                offer_window_seconds=settings.waitlist_offer_window_seconds,
            )

        availability = inventory.get_event_availability(db, event, now=now)
        resolved_section: str | None = None
        if preferred_section is not None:
            if event.seating_mode != "assigned":
                raise ConflictError(
                    "Preferred section is only supported on Interactive Seat Map events",
                    error_code="SECTION_UNSUPPORTED",
                )
            sections = _list_event_sections(db, event)
            match = next(
                (s for s in sections if s.lower() == preferred_section.strip().lower()),
                None,
            )
            if match is None:
                raise ConflictError(
                    f"Unknown section '{preferred_section}' for this event",
                    error_code="INVALID_SECTION",
                )
            resolved_section = match
            open_in_section = _open_seats_in_section_count(db, event.id, match)
            if availability.available_seats >= seat_count and open_in_section >= seat_count:
                raise ConflictError(
                    f"{open_in_section} seat(s) are currently open in {match}; reserve them directly.",
                    error_code="SEATS_AVAILABLE_DIRECTLY",
                )
        else:
            if availability.available_seats >= seat_count:
                raise ConflictError(
                    f"{availability.available_seats} seat(s) are currently available; reserve them directly.",
                    error_code="SEATS_AVAILABLE_DIRECTLY",
                )

        existing = db.scalar(
            select(WaitlistEntry).where(
                WaitlistEntry.event_id == event.id,
                WaitlistEntry.user_id == user_id,
                WaitlistEntry.status.in_(
                    [WaitlistStatus.WAITING, WaitlistStatus.OFFERED]
                ),
            )
        )
        if existing is not None:
            raise ConflictError(
                "You already have an active FairQueue waitlist entry for this event",
                error_code="ALREADY_ON_WAITLIST",
            )

        entry = WaitlistEntry(
            event_id=event.id,
            user_id=user_id,
            seat_count=seat_count,
            preferred_section=resolved_section,
            status=WaitlistStatus.WAITING,
            created_at=now,
            updated_at=now,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        entry.event = event
        return serialize_waitlist_entry(db, entry, now=now)
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "You already have an active FairQueue waitlist entry for this event",
            error_code="ALREADY_ON_WAITLIST",
        ) from exc
    except Exception:
        db.rollback()
        raise


def leave_or_decline_waitlist(
    db: Session,
    *,
    user_id: UUID,
    entry_id: UUID,
    offer_window_seconds: int | None = None,
) -> WaitlistEntryOut:
    """Leave a waiting entry or decline an active offer, freeing seats for the next FIFO user."""
    entry_meta = db.scalar(select(WaitlistEntry).where(WaitlistEntry.id == entry_id))
    if entry_meta is None:
        raise NotFoundError("Waitlist entry not found", error_code="WAITLIST_NOT_FOUND")

    settings = get_settings()
    window = (
        offer_window_seconds
        if offer_window_seconds is not None
        else settings.waitlist_offer_window_seconds
    )

    try:
        event = inventory.lock_event_for_update(db, entry_meta.event_id)
        now = inventory.utc_now()
        inventory.expire_event_holds_in_tx(db, event.id, now=now)

        entry = db.scalar(
            select(WaitlistEntry).where(WaitlistEntry.id == entry_id).with_for_update()
        )
        if entry is None:
            raise NotFoundError("Waitlist entry not found", error_code="WAITLIST_NOT_FOUND")
        if entry.user_id != user_id:
            raise ForbiddenError(
                "You do not own this waitlist entry",
                error_code="NOT_WAITLIST_OWNER",
            )

        if entry.status == WaitlistStatus.EXPIRED:
            db.commit()
            raise GoneError(
                "This FairQueue offer has already expired",
                error_code="OFFER_EXPIRED",
            )
        if entry.status not in (WaitlistStatus.WAITING, WaitlistStatus.OFFERED):
            raise ConflictError(
                f"Waitlist entry cannot be cancelled from status '{entry.status.value}'",
                error_code="INVALID_WAITLIST_STATE",
            )

        was_offered = entry.status == WaitlistStatus.OFFERED
        if was_offered and entry.offered_hold_id is not None:
            hold = db.scalar(
                select(SeatHold)
                .where(SeatHold.id == entry.offered_hold_id)
                .with_for_update()
            )
            if hold is not None and hold.status == HoldStatus.ACTIVE:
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

        entry.status = WaitlistStatus.CANCELLED
        entry.resolved_at = now
        entry.updated_at = now

        if was_offered:
            db.flush()
            inventory.promote_waitlist_in_tx(
                db, event, now=now, offer_window_seconds=window
            )

        db.commit()
        db.refresh(entry)
        entry.event = event
        return serialize_waitlist_entry(db, entry, now=now)
    except Exception:
        db.rollback()
        raise


def accept_waitlist_offer(
    db: Session,
    *,
    user_id: UUID,
    entry_id: UUID,
    idempotency_key: str,
) -> tuple[BookingOut, bool]:
    """Explicitly accept a FairQueue offer by confirming its priority SeatHold idempotently."""
    entry = db.scalar(select(WaitlistEntry).where(WaitlistEntry.id == entry_id))
    if entry is None:
        raise NotFoundError("Waitlist entry not found", error_code="WAITLIST_NOT_FOUND")
    if entry.user_id != user_id:
        raise ForbiddenError(
            "You do not own this waitlist entry",
            error_code="NOT_WAITLIST_OWNER",
        )
    if entry.status == WaitlistStatus.WAITING:
        raise ConflictError(
            "Your waitlist entry has not received a seat offer yet",
            error_code="WAITLIST_NOT_OFFERED",
        )
    if entry.status == WaitlistStatus.CANCELLED:
        raise ConflictError(
            "This waitlist entry was cancelled",
            error_code="INVALID_WAITLIST_STATE",
        )
    if entry.status == WaitlistStatus.EXPIRED:
        raise GoneError(
            "This FairQueue offer has expired",
            error_code="OFFER_EXPIRED",
        )
    if entry.offered_hold_id is None:
        raise ConflictError(
            "No offered hold is linked to this waitlist entry",
            error_code="INVALID_WAITLIST_STATE",
        )

    booking, is_replay = inventory.confirm_hold(
        db,
        user_id=user_id,
        hold_id=entry.offered_hold_id,
        idempotency_key=idempotency_key,
    )
    event = db.get(Event, booking.event_id)
    seat_labels = load_booking_seats_map(db, [booking.id]).get(booking.id, [])
    return (
        to_booking_out(
            booking,
            event=event,
            idempotent_replay=is_replay,
            seat_labels=seat_labels,
        ),
        is_replay,
    )


def _compute_queue_positions(
    db: Session, entries: list[WaitlistEntry], *, now: datetime
) -> tuple[dict[UUID, int], dict[UUID, int]]:
    waiting_entries = [
        e for e in entries if e.status == WaitlistStatus.WAITING
    ]
    if not waiting_entries:
        return {}, {}

    event_ids = list({e.event_id for e in waiting_entries})
    all_waiting = list(
        db.scalars(
            select(WaitlistEntry)
            .where(
                WaitlistEntry.event_id.in_(event_ids),
                WaitlistEntry.status == WaitlistStatus.WAITING,
            )
            .order_by(WaitlistEntry.created_at.asc(), WaitlistEntry.id.asc())
        ).all()
    )

    pos_by_entry: dict[UUID, int] = {}
    total_by_event: dict[UUID, int] = {}
    counters: dict[UUID, int] = {}
    for w in all_waiting:
        counters[w.event_id] = counters.get(w.event_id, 0) + 1
        pos_by_entry[w.id] = counters[w.event_id]
        total_by_event[w.event_id] = counters[w.event_id]
    return pos_by_entry, total_by_event


def serialize_waitlist_entry(
    db: Session,
    entry: WaitlistEntry,
    *,
    now: datetime | None = None,
) -> WaitlistEntryOut:
    return serialize_waitlist_entries(db, [entry], now=now)[0]


def serialize_waitlist_entries(
    db: Session,
    entries: list[WaitlistEntry],
    *,
    now: datetime | None = None,
) -> list[WaitlistEntryOut]:
    if not entries:
        return []
    current_time = now or inventory.utc_now()
    pos_by_entry, total_by_event = _compute_queue_positions(
        db, entries, now=current_time
    )
    hold_ids = [
        e.offered_hold_id
        for e in entries
        if e.offered_hold_id is not None
    ]
    hold_seats_map = load_hold_seats_map(db, hold_ids)
    result: list[WaitlistEntryOut] = []
    for entry in entries:
        pos = pos_by_entry.get(entry.id)
        seat_pairs = (
            hold_seats_map.get(entry.offered_hold_id, [])
            if entry.offered_hold_id is not None
            else []
        )
        result.append(
            to_waitlist_entry_out(
                entry,
                now=current_time,
                queue_position=pos,
                total_waiting=total_by_event.get(entry.event_id, 0),
                offered_seat_labels=[p[1] for p in seat_pairs],
            )
        )
    return result


def get_event_waitlist_summary(
    db: Session,
    *,
    event_id: UUID,
    user_id: UUID,
) -> EventWaitlistSummaryOut:
    event = db.get(Event, event_id)
    if event is None:
        raise NotFoundError("Event not found", error_code="EVENT_NOT_FOUND")

    now = inventory.utc_now()
    rows = list(
        db.execute(
            select(WaitlistEntry.status, func.count(WaitlistEntry.id))
            .where(WaitlistEntry.event_id == event_id)
            .group_by(WaitlistEntry.status)
        ).all()
    )
    counts: dict[WaitlistStatus, int] = {row[0]: int(row[1] or 0) for row in rows}
    waiting_count = counts.get(WaitlistStatus.WAITING, 0)
    offered_count = counts.get(WaitlistStatus.OFFERED, 0)
    accepted_count = counts.get(WaitlistStatus.ACCEPTED, 0)
    expired_count = counts.get(WaitlistStatus.EXPIRED, 0)
    promoted_count = offered_count + accepted_count + expired_count

    my_active = db.scalar(
        select(WaitlistEntry)
        .options(joinedload(WaitlistEntry.event))
        .where(
            WaitlistEntry.event_id == event_id,
            WaitlistEntry.user_id == user_id,
            WaitlistEntry.status.in_(
                [WaitlistStatus.WAITING, WaitlistStatus.OFFERED]
            ),
        )
    )
    my_out = serialize_waitlist_entry(db, my_active, now=now) if my_active else None
    sections = _list_event_sections(db, event)

    return EventWaitlistSummaryOut(
        event_id=event_id,
        waiting_count=waiting_count,
        offered_count=offered_count,
        promoted_count=promoted_count,
        available_sections=sections,
        my_entry=my_out,
        server_time=now,
    )


def list_my_waitlist_entries(
    db: Session, *, user_id: UUID
) -> list[WaitlistEntryOut]:
    now = inventory.utc_now()
    entries = list(
        db.scalars(
            select(WaitlistEntry)
            .options(joinedload(WaitlistEntry.event))
            .where(WaitlistEntry.user_id == user_id)
            .order_by(WaitlistEntry.created_at.desc())
        ).all()
    )
    return serialize_waitlist_entries(db, entries, now=now)

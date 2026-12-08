from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_organiser
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.models.booking import Booking
from app.models.event import Event, EventStatus
from app.models.hold import SeatHold
from app.models.user import User
from app.models.waitlist import WaitlistEntry
from app.schemas.event import (
    EventCreateRequest,
    EventOut,
    EventUpdateRequest,
    OrganiserActivityItem,
)
from app.schemas.group import GroupBookingOut, GroupCreateRequest
from app.schemas.hold import HoldCreateRequest, HoldOut
from app.schemas.insights import OrganiserInsightsResponse
from app.schemas.seat import (
    EventSeatMapResponse,
    EventSeatOut,
    SeatMapConfigureRequest,
    SeatToggleDisabledRequest,
)
from app.schemas.waitlist import (
    EventWaitlistSummaryOut,
    WaitlistEntryOut,
    WaitlistJoinRequest,
)
from app.services.categories import normalize_category
from app.services.fairqueue import get_event_waitlist_summary, join_waitlist
from app.services.group_bookings import create_group_booking
from app.services.insights import build_organiser_insights
from app.services.inventory import (
    configure_event_seat_map,
    create_hold,
    get_event_availability,
    lock_event_for_update,
    toggle_event_seat_disabled,
    update_event,
    utc_now,
)
from app.services.seat_intelligence import (
    build_event_seat_map_response,
    ensure_event_seats_generated,
)
from app.services.serializers import (
    load_hold_seats_map,
    resolve_hold_status,
    serialize_event,
    serialize_events,
    to_hold_out,
)

router = APIRouter(prefix="/events", tags=["Events"])


@router.get("", response_model=list[EventOut])
def list_events(
    include_cancelled: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[EventOut]:
    """List events with live seat availability for authenticated users."""
    stmt = (
        select(Event)
        .options(joinedload(Event.organiser))
        .order_by(Event.starts_at.asc())
    )
    if not include_cancelled:
        stmt = stmt.where(Event.status == EventStatus.PUBLISHED)
    events = list(db.scalars(stmt).all())
    return serialize_events(db, events)


@router.get("/mine", response_model=list[EventOut])
def list_my_events(
    db: Session = Depends(get_db),
    organiser: User = Depends(require_organiser),
) -> list[EventOut]:
    """List all events created by the authenticated organiser."""
    events = list(
        db.scalars(
            select(Event)
            .options(joinedload(Event.organiser))
            .where(Event.organiser_id == organiser.id)
            .order_by(Event.starts_at.asc())
        ).all()
    )
    return serialize_events(db, events)


@router.get("/mine/activity", response_model=list[OrganiserActivityItem])
def list_my_event_activity(
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    organiser: User = Depends(require_organiser),
) -> list[OrganiserActivityItem]:
    """Return recent hold and booking activity across the organiser's own events."""
    now = utc_now()
    my_events = list(
        db.scalars(select(Event).where(Event.organiser_id == organiser.id)).all()
    )
    if not my_events:
        return []

    event_titles = {ev.id: ev.title for ev in my_events}
    event_ids = list(event_titles.keys())

    recent_bookings = list(
        db.scalars(
            select(Booking)
            .where(Booking.event_id.in_(event_ids))
            .order_by(Booking.updated_at.desc())
            .limit(limit)
        ).all()
    )
    recent_holds = list(
        db.scalars(
            select(SeatHold)
            .where(SeatHold.event_id.in_(event_ids))
            .order_by(SeatHold.updated_at.desc())
            .limit(limit)
        ).all()
    )
    recent_waitlist = list(
        db.scalars(
            select(WaitlistEntry)
            .where(WaitlistEntry.event_id.in_(event_ids))
            .order_by(WaitlistEntry.updated_at.desc())
            .limit(limit)
        ).all()
    )

    items: list[OrganiserActivityItem] = []
    for b in recent_bookings:
        items.append(
            OrganiserActivityItem(
                id=b.id,
                event_id=b.event_id,
                event_title=event_titles.get(b.event_id, "Event"),
                record_type="booking",
                status=b.status.value,
                seat_count=b.seat_count,
                timestamp=b.cancelled_at or b.created_at,
            )
        )
    for h in recent_holds:
        effective_status = resolve_hold_status(h, now)
        items.append(
            OrganiserActivityItem(
                id=h.id,
                event_id=h.event_id,
                event_title=event_titles.get(h.event_id, "Event"),
                record_type="hold",
                status=effective_status.value,
                seat_count=h.seat_count,
                timestamp=h.updated_at,
            )
        )
    for w in recent_waitlist:
        items.append(
            OrganiserActivityItem(
                id=w.id,
                event_id=w.event_id,
                event_title=event_titles.get(w.event_id, "Event"),
                record_type="waitlist",
                status=w.status.value,
                seat_count=w.seat_count,
                timestamp=w.updated_at,
            )
        )

    items.sort(key=lambda item: item.timestamp, reverse=True)
    return items[:limit]


@router.get("/mine/insights", response_model=OrganiserInsightsResponse)
def get_my_event_insights(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    event_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    organiser: User = Depends(require_organiser),
) -> OrganiserInsightsResponse:
    """Compute real PostgreSQL analytics, heatmaps, and evidence-backed recommendations for an organiser."""
    return build_organiser_insights(
        db,
        organiser_id=organiser.id,
        start_date=start_date,
        end_date=end_date,
        event_id=event_id,
    )


@router.get("/{event_id}", response_model=EventOut)
def get_event_detail(
    event_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> EventOut:
    """Return full details and live seat availability for a single event."""
    event = db.scalar(
        select(Event).options(joinedload(Event.organiser)).where(Event.id == event_id)
    )
    if event is None:
        raise NotFoundError("Event not found", error_code="EVENT_NOT_FOUND")
    return serialize_event(db, event)


@router.get("/{event_id}/seats", response_model=EventSeatMapResponse)
def get_event_seat_map(
    event_id: UUID,
    count: int = Query(default=2, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EventSeatMapResponse:
    """Return live seat-map states and Smart Seat Suggestions for an event."""
    event = db.get(Event, event_id)
    if event is None:
        raise NotFoundError("Event not found", error_code="EVENT_NOT_FOUND")
    now = utc_now()
    availability = get_event_availability(db, event, now=now)
    return build_event_seat_map_response(
        db,
        event,
        availability,
        requested_count=count,
        current_user_id=current_user.id,
        now=now,
    )


@router.put("/{event_id}/seat-map", response_model=EventSeatMapResponse)
def configure_seat_map(
    event_id: UUID,
    payload: SeatMapConfigureRequest,
    db: Session = Depends(get_db),
    organiser: User = Depends(require_organiser),
) -> EventSeatMapResponse:
    """Configure or regenerate an organiser event's seating mode and grid dimensions."""
    event = configure_event_seat_map(
        db,
        organiser_id=organiser.id,
        event_id=event_id,
        payload=payload,
    )
    now = utc_now()
    availability = get_event_availability(db, event, now=now)
    return build_event_seat_map_response(
        db,
        event,
        availability,
        requested_count=2,
        current_user_id=organiser.id,
        now=now,
    )


@router.patch("/{event_id}/seats/{seat_id}", response_model=EventSeatOut)
def patch_event_seat(
    event_id: UUID,
    seat_id: UUID,
    payload: SeatToggleDisabledRequest,
    db: Session = Depends(get_db),
    organiser: User = Depends(require_organiser),
) -> EventSeatOut:
    """Enable or disable a single open seat on an organiser's event."""
    seat = toggle_event_seat_disabled(
        db,
        organiser_id=organiser.id,
        event_id=event_id,
        seat_id=seat_id,
        is_disabled=payload.is_disabled,
    )
    return EventSeatOut(
        id=seat.id,
        event_id=seat.event_id,
        section=seat.section,
        row_label=seat.row_label,
        row_index=seat.row_index,
        seat_number=seat.seat_number,
        seat_label=seat.seat_label,
        quality_score=seat.quality_score,
        is_disabled=seat.is_disabled,
        status="disabled" if seat.is_disabled else "available",
    )


@router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreateRequest,
    db: Session = Depends(get_db),
    organiser: User = Depends(require_organiser),
) -> EventOut:
    """Create a new ticketed event (organisers only)."""
    event = Event(
        organiser_id=organiser.id,
        title=payload.title,
        description=payload.description,
        venue=payload.venue,
        starts_at=payload.starts_at,
        capacity=payload.capacity,
        price_cents=payload.price_cents,
        category=normalize_category(
            payload.category,
            title=payload.title,
            description=payload.description,
            venue=payload.venue,
        ),
        seating_mode=payload.seating_mode,
        layout_rows=payload.layout_rows,
        layout_cols=payload.layout_cols,
        status=EventStatus.PUBLISHED,
    )
    db.add(event)
    db.flush()
    if event.seating_mode == "assigned":
        ensure_event_seats_generated(
            db,
            event,
            layout_rows=payload.layout_rows,
            layout_cols=payload.layout_cols,
        )
    db.commit()
    db.refresh(event)
    event.organiser = organiser
    return serialize_event(db, event)


@router.patch("/{event_id}", response_model=EventOut)
def patch_event(
    event_id: UUID,
    payload: EventUpdateRequest,
    db: Session = Depends(get_db),
    organiser: User = Depends(require_organiser),
) -> EventOut:
    """Update or cancel an event owned by the authenticated organiser."""
    event = update_event(
        db,
        organiser_id=organiser.id,
        event_id=event_id,
        payload=payload,
    )
    event.organiser = organiser
    return serialize_event(db, event)


@router.post(
    "/{event_id}/holds",
    response_model=HoldOut,
    status_code=status.HTTP_201_CREATED,
)
def hold_event_seats(
    event_id: UUID,
    payload: HoldCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> HoldOut:
    """Create a timed seat hold (1..N seats) for an event."""
    settings = get_settings()
    hold = create_hold(
        db,
        user_id=current_user.id,
        event_id=event_id,
        seat_count=payload.seat_count,
        hold_duration_seconds=settings.hold_duration_seconds,
        seat_ids=payload.seat_ids,
        auto_pick_seats=payload.auto_pick_seats,
    )
    event = db.get(Event, hold.event_id)
    seats_map = load_hold_seats_map(db, [hold.id])
    return to_hold_out(hold, event=event, seats=seats_map.get(hold.id))


@router.get("/{event_id}/waitlist/status", response_model=EventWaitlistSummaryOut)
def event_waitlist_status(
    event_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EventWaitlistSummaryOut:
    """Return FairQueue queue counts and the authenticated user's active entry for an event."""
    return get_event_waitlist_summary(
        db,
        event_id=event_id,
        user_id=current_user.id,
    )


@router.post(
    "/{event_id}/waitlist",
    response_model=WaitlistEntryOut,
    status_code=status.HTTP_201_CREATED,
)
def join_event_waitlist(
    event_id: UUID,
    payload: WaitlistJoinRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WaitlistEntryOut:
    """Join an event's FairQueue waiting list when requested availability is exhausted."""
    return join_waitlist(
        db,
        user_id=current_user.id,
        event_id=event_id,
        seat_count=payload.seat_count,
        preferred_section=payload.preferred_section,
    )


@router.post(
    "/{event_id}/groups",
    response_model=GroupBookingOut,
    status_code=status.HTTP_201_CREATED,
)
def create_event_group_booking(
    event_id: UUID,
    payload: GroupCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupBookingOut:
    """Create a collaborative group booking for an event."""
    return create_group_booking(
        db,
        user_id=current_user.id,
        event_id=event_id,
        payload=payload,
    )

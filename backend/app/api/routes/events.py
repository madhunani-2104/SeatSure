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
from app.models.hold import HoldStatus, SeatHold
from app.models.user import User
from app.schemas.event import (
    EventCreateRequest,
    EventOut,
    EventUpdateRequest,
    OrganiserActivityItem,
)
from app.schemas.hold import HoldCreateRequest, HoldOut
from app.services.inventory import (
    create_hold,
    get_event_availability,
    update_event,
    utc_now,
)

router = APIRouter(prefix="/events", tags=["Events"])


def _serialize_event(db: Session, event: Event) -> EventOut:
    availability = get_event_availability(db, event)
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
        status=event.status,
        created_at=event.created_at,
        availability=availability,
    )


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
    return [_serialize_event(db, event) for event in events]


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
    return [_serialize_event(db, event) for event in events]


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
        effective_status = (
            HoldStatus.EXPIRED
            if h.status == HoldStatus.ACTIVE and h.expires_at <= now
            else h.status
        )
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

    items.sort(key=lambda item: item.timestamp, reverse=True)
    return items[:limit]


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
    return _serialize_event(db, event)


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
        status=EventStatus.PUBLISHED,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    event.organiser = organiser
    return _serialize_event(db, event)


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
    return _serialize_event(db, event)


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
    )
    event = db.get(Event, hold.event_id)
    return HoldOut(
        id=hold.id,
        event_id=hold.event_id,
        event_title=event.title if event else None,
        event_venue=event.venue if event else None,
        event_starts_at=event.starts_at if event else None,
        event_price_cents=event.price_cents if event else None,
        user_id=hold.user_id,
        seat_count=hold.seat_count,
        status=hold.status,
        expires_at=hold.expires_at,
        created_at=hold.created_at,
        server_time=utc_now(),
    )

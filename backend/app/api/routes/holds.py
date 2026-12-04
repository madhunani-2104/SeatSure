from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.event import Event
from app.models.user import User
from app.schemas.booking import BookingOut
from app.schemas.hold import HoldOut
from app.services.inventory import confirm_hold, release_hold, utc_now

router = APIRouter(prefix="/holds", tags=["Seat Holds"])


@router.post("/{hold_id}/confirm", response_model=BookingOut)
def confirm_seat_hold(
    hold_id: UUID,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=128),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BookingOut:
    """Confirm an owned active hold into a booking using an Idempotency-Key."""
    booking, is_replay = confirm_hold(
        db,
        user_id=current_user.id,
        hold_id=hold_id,
        idempotency_key=idempotency_key,
    )
    response.status_code = status.HTTP_200_OK if is_replay else status.HTTP_201_CREATED
    event = db.get(Event, booking.event_id)
    return BookingOut(
        id=booking.id,
        event_id=booking.event_id,
        event_title=event.title if event else None,
        event_venue=event.venue if event else None,
        event_starts_at=event.starts_at if event else None,
        event_price_cents=event.price_cents if event else None,
        user_id=booking.user_id,
        hold_id=booking.hold_id,
        seat_count=booking.seat_count,
        status=booking.status,
        idempotency_key=booking.idempotency_key,
        created_at=booking.created_at,
        cancelled_at=booking.cancelled_at,
        idempotent_replay=is_replay,
    )


@router.delete("/{hold_id}", response_model=HoldOut)
def cancel_seat_hold(
    hold_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> HoldOut:
    """Release an owned active seat hold and restore seat availability."""
    hold = release_hold(db, user_id=current_user.id, hold_id=hold_id)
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

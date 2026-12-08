from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.event import Event
from app.models.user import User
from app.schemas.booking import BookingOut
from app.schemas.hold import HoldOut
from app.services.inventory import confirm_hold, release_hold
from app.services.serializers import (
    load_booking_seats_map,
    load_hold_seats_map,
    to_booking_out,
    to_hold_out,
)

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
    booking_seats = load_booking_seats_map(db, [booking.id]).get(booking.id, [])
    return to_booking_out(
        booking,
        event=event,
        idempotent_replay=is_replay,
        seat_labels=booking_seats,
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
    return to_hold_out(hold, event=event)

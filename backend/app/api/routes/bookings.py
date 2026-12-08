from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.booking import Booking
from app.models.event import Event
from app.models.hold import SeatHold
from app.models.user import User
from app.schemas.booking import BookingOut, MyBookingsResponse
from app.services.inventory import cancel_booking, utc_now
from app.services.serializers import (
    load_booking_seats_map,
    load_hold_seats_map,
    to_booking_out,
    to_hold_out,
)

router = APIRouter(prefix="/bookings", tags=["Bookings"])


@router.get("/me", response_model=MyBookingsResponse)
def list_my_bookings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MyBookingsResponse:
    """Return the authenticated user's seat holds and bookings."""
    now = utc_now()
    holds = list(
        db.scalars(
            select(SeatHold)
            .options(joinedload(SeatHold.event))
            .where(SeatHold.user_id == current_user.id)
            .order_by(SeatHold.created_at.desc())
        ).all()
    )
    bookings = list(
        db.scalars(
            select(Booking)
            .options(joinedload(Booking.event))
            .where(Booking.user_id == current_user.id)
            .order_by(Booking.created_at.desc())
        ).all()
    )

    hold_seats_map = load_hold_seats_map(db, [h.id for h in holds])
    booking_seats_map = load_booking_seats_map(db, [b.id for b in bookings])

    hold_items = [
        to_hold_out(hold, now=now, seats=hold_seats_map.get(hold.id))
        for hold in holds
    ]
    booking_items = [
        to_booking_out(b, seat_labels=booking_seats_map.get(b.id, []))
        for b in bookings
    ]

    return MyBookingsResponse(holds=hold_items, bookings=booking_items, server_time=now)


@router.post("/{booking_id}/cancel", response_model=BookingOut)
def cancel_my_booking(
    booking_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BookingOut:
    """Cancel an owned confirmed booking and restore event seat availability."""
    booking = cancel_booking(db, user_id=current_user.id, booking_id=booking_id)
    event = db.get(Event, booking.event_id)
    booking_seats = load_booking_seats_map(db, [booking.id]).get(booking.id, [])
    return to_booking_out(booking, event=event, seat_labels=booking_seats)

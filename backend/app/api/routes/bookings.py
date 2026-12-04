from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.booking import Booking
from app.models.event import Event
from app.models.hold import HoldStatus, SeatHold
from app.models.user import User
from app.schemas.booking import BookingOut, MyBookingsResponse
from app.schemas.hold import HoldOut
from app.services.inventory import cancel_booking, utc_now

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

    hold_items: list[HoldOut] = []
    for hold in holds:
        effective_status = (
            HoldStatus.EXPIRED
            if hold.status == HoldStatus.ACTIVE and hold.expires_at <= now
            else hold.status
        )
        hold_items.append(
            HoldOut(
                id=hold.id,
                event_id=hold.event_id,
                event_title=hold.event.title if hold.event else None,
                event_venue=hold.event.venue if hold.event else None,
                event_starts_at=hold.event.starts_at if hold.event else None,
                event_price_cents=hold.event.price_cents if hold.event else None,
                user_id=hold.user_id,
                seat_count=hold.seat_count,
                status=effective_status,
                expires_at=hold.expires_at,
                created_at=hold.created_at,
                server_time=now,
            )
        )

    booking_items = [
        BookingOut(
            id=b.id,
            event_id=b.event_id,
            event_title=b.event.title if b.event else None,
            event_venue=b.event.venue if b.event else None,
            event_starts_at=b.event.starts_at if b.event else None,
            event_price_cents=b.event.price_cents if b.event else None,
            user_id=b.user_id,
            hold_id=b.hold_id,
            seat_count=b.seat_count,
            status=b.status,
            idempotency_key=b.idempotency_key,
            created_at=b.created_at,
            cancelled_at=b.cancelled_at,
            idempotent_replay=False,
        )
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
        idempotent_replay=False,
    )

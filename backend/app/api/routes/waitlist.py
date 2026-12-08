from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.booking import BookingOut
from app.schemas.waitlist import WaitlistEntryOut
from app.services.fairqueue import (
    accept_waitlist_offer,
    leave_or_decline_waitlist,
    list_my_waitlist_entries,
)

router = APIRouter(prefix="/waitlist", tags=["FairQueue Waitlist"])


@router.get("/me", response_model=list[WaitlistEntryOut])
def get_my_waitlist(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[WaitlistEntryOut]:
    """List the authenticated user's FairQueue waiting list entries and active offers."""
    return list_my_waitlist_entries(db, user_id=current_user.id)


@router.post("/{entry_id}/accept", response_model=BookingOut)
def accept_offer(
    entry_id: UUID,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=128),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BookingOut:
    """Explicitly accept a FairQueue seat offer and confirm booking idempotently."""
    booking_out, is_replay = accept_waitlist_offer(
        db,
        user_id=current_user.id,
        entry_id=entry_id,
        idempotency_key=idempotency_key,
    )
    response.status_code = status.HTTP_200_OK if is_replay else status.HTTP_201_CREATED
    return booking_out


@router.post("/{entry_id}/decline", response_model=WaitlistEntryOut)
def decline_offer(
    entry_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WaitlistEntryOut:
    """Decline a FairQueue offer, releasing offered seats and promoting the next FIFO user."""
    return leave_or_decline_waitlist(db, user_id=current_user.id, entry_id=entry_id)


@router.delete("/{entry_id}", response_model=WaitlistEntryOut)
def leave_waitlist_entry(
    entry_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WaitlistEntryOut:
    """Leave a FairQueue waiting list entry cleanly."""
    return leave_or_decline_waitlist(db, user_id=current_user.id, entry_id=entry_id)

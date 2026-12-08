from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.booking import BookingOut
from app.schemas.group import (
    GroupBookingOut,
    GroupClaimSeatRequest,
    GroupInvitePreviewOut,
    GroupInviteRequest,
)
from app.services.group_bookings import (
    cancel_group_booking,
    claim_group_seat,
    confirm_group_member_seat,
    get_group_detail,
    invite_member_to_group,
    join_group_by_token,
    list_my_groups,
    preview_group_invite,
    release_group_seat_claim,
    remove_group_member,
    rotate_group_invite_token,
)

router = APIRouter(prefix="/groups", tags=["Group Bookings"])


@router.get("/mine", response_model=list[GroupBookingOut])
def get_my_groups(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[GroupBookingOut]:
    """List group bookings created by or joined by the authenticated user."""
    return list_my_groups(db, user_id=current_user.id)


@router.get("/invite/{invite_token}", response_model=GroupInvitePreviewOut)
def preview_invite_link(
    invite_token: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupInvitePreviewOut:
    """Preview an invitation token's event, seat availability, and eligibility."""
    return preview_group_invite(db, user_id=current_user.id, invite_token=invite_token)


@router.post("/join/{invite_token}", response_model=GroupBookingOut)
def join_via_invite(
    invite_token: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupBookingOut:
    """Join a collaborative group booking via invitation token."""
    return join_group_by_token(db, user_id=current_user.id, invite_token=invite_token)


@router.get("/{group_id}", response_model=GroupBookingOut)
def get_group(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupBookingOut:
    """Retrieve group members, seat claim progress, and status."""
    return get_group_detail(db, user_id=current_user.id, group_id=group_id)


@router.post("/{group_id}/invites", response_model=GroupBookingOut)
def invite_to_group(
    group_id: UUID,
    payload: GroupInviteRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupBookingOut:
    """Add an invited member email slot (creator only)."""
    return invite_member_to_group(
        db,
        creator_id=current_user.id,
        group_id=group_id,
        email=str(payload.email),
    )


@router.post("/{group_id}/rotate-token", response_model=GroupBookingOut)
def rotate_invite_token(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupBookingOut:
    """Generate a new invitation token, invalidating the previous share link (creator only)."""
    return rotate_group_invite_token(
        db, creator_id=current_user.id, group_id=group_id
    )


@router.post("/{group_id}/claim", response_model=GroupBookingOut)
def claim_seat_in_group(
    group_id: UUID,
    payload: GroupClaimSeatRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupBookingOut:
    """Claim one seat within the group (specific seat or smart group-adjacent pick)."""
    return claim_group_seat(
        db,
        user_id=current_user.id,
        group_id=group_id,
        seat_id=payload.seat_id if payload else None,
    )


@router.delete("/{group_id}/claim", response_model=GroupBookingOut)
def release_claim_in_group(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupBookingOut:
    """Release an unconfirmed seat claim back into event inventory."""
    return release_group_seat_claim(db, user_id=current_user.id, group_id=group_id)


@router.post("/{group_id}/confirm", response_model=BookingOut)
def confirm_member_seat_in_group(
    group_id: UUID,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=128),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BookingOut:
    """Convert the caller's claimed seat hold into a confirmed individual booking."""
    booking_out, is_replay = confirm_group_member_seat(
        db,
        user_id=current_user.id,
        group_id=group_id,
        idempotency_key=idempotency_key,
    )
    response.status_code = status.HTTP_200_OK if is_replay else status.HTTP_201_CREATED
    return booking_out


@router.delete("/{group_id}/leave", response_model=GroupBookingOut)
def leave_group(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupBookingOut:
    """Leave a group booking voluntarily, releasing any unconfirmed seat hold."""
    return remove_group_member(
        db, actor_id=current_user.id, group_id=group_id, member_id=None
    )


@router.delete("/{group_id}/members/{member_id}", response_model=GroupBookingOut)
def kick_group_member(
    group_id: UUID,
    member_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupBookingOut:
    """Remove an unconfirmed or pending member from a group (creator only)."""
    return remove_group_member(
        db, actor_id=current_user.id, group_id=group_id, member_id=member_id
    )


@router.post("/{group_id}/cancel", response_model=GroupBookingOut)
def cancel_group(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupBookingOut:
    """Cancel an open group booking and release all unconfirmed holds (creator only)."""
    return cancel_group_booking(db, creator_id=current_user.id, group_id=group_id)

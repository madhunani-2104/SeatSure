from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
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
from app.models.group import (
    GroupBooking,
    GroupBookingStatus,
    GroupMember,
    GroupMemberStatus,
)
from app.models.hold import HoldStatus, SeatHold
from app.models.seat import EventSeat, SeatAllocation, SeatAllocationStatus
from app.models.user import User
from app.schemas.booking import BookingOut
from app.schemas.group import (
    GroupBookingOut,
    GroupCreateRequest,
    GroupInvitePreviewOut,
    GroupMemberOut,
)
from app.services import inventory
from app.services.seat_intelligence import ensure_event_seats_generated, pick_auto_seats_in_tx
from app.services.serializers import (
    load_booking_seats_map,
    load_hold_seats_map,
    to_booking_out,
)

ACTIVE_GROUP_MEMBER_STATUSES = {
    GroupMemberStatus.INVITED,
    GroupMemberStatus.JOINED,
    GroupMemberStatus.CLAIMED,
    GroupMemberStatus.CONFIRMED,
}

JOINED_OR_HIGHER_STATUSES = {
    GroupMemberStatus.JOINED,
    GroupMemberStatus.CLAIMED,
    GroupMemberStatus.CONFIRMED,
}


def generate_invite_token() -> str:
    """Generate a high-entropy, URL-safe unguessable invitation token."""
    return secrets.token_urlsafe(32)


def _expire_group_in_memory_check(group: GroupBooking, now: datetime) -> GroupBookingStatus:
    if group.status == GroupBookingStatus.OPEN and group.expires_at <= now:
        return GroupBookingStatus.EXPIRED
    return group.status


def _serialize_group(
    db: Session,
    group: GroupBooking,
    *,
    viewer_id: UUID,
    now: datetime | None = None,
) -> GroupBookingOut:
    current_time = now or inventory.utc_now()
    event = group.event
    availability = inventory.get_event_availability(db, event, now=current_time)

    members = list(group.members)
    hold_ids = [m.hold_id for m in members if m.hold_id is not None]
    booking_ids = [m.booking_id for m in members if m.booking_id is not None]
    hold_seats_map = load_hold_seats_map(db, hold_ids)
    booking_seats_map = load_booking_seats_map(db, booking_ids)

    group_status = _expire_group_in_memory_check(group, current_time)
    member_outs: list[GroupMemberOut] = []
    invited_count = 0
    joined_count = 0
    claimed_count = 0
    confirmed_count = 0
    expired_count = 0
    active_count = 0
    my_member_out: GroupMemberOut | None = None

    for m in members:
        effective_status = m.status
        if group_status == GroupBookingStatus.EXPIRED and m.status in {
            GroupMemberStatus.INVITED,
            GroupMemberStatus.JOINED,
            GroupMemberStatus.CLAIMED,
        }:
            effective_status = GroupMemberStatus.EXPIRED
        elif (
            m.status == GroupMemberStatus.CLAIMED
            and m.hold is not None
            and (m.hold.status == HoldStatus.EXPIRED or m.hold.expires_at <= current_time)
        ):
            effective_status = GroupMemberStatus.EXPIRED

        if effective_status == GroupMemberStatus.INVITED:
            invited_count += 1
            active_count += 1
        elif effective_status == GroupMemberStatus.JOINED:
            joined_count += 1
            active_count += 1
        elif effective_status == GroupMemberStatus.CLAIMED:
            claimed_count += 1
            active_count += 1
        elif effective_status == GroupMemberStatus.CONFIRMED:
            confirmed_count += 1
            active_count += 1
        elif effective_status == GroupMemberStatus.EXPIRED:
            expired_count += 1

        seat_labels: list[str] = []
        if m.booking_id and m.booking_id in booking_seats_map:
            seat_labels = list(booking_seats_map[m.booking_id])
        elif m.hold_id and m.hold_id in hold_seats_map:
            seat_labels = [pair[1] for pair in hold_seats_map[m.hold_id]]

        m_out = GroupMemberOut(
            id=m.id,
            group_id=m.group_id,
            user_id=m.user_id,
            user_name=m.user.full_name if m.user else None,
            invited_email=m.invited_email,
            status=effective_status,
            hold_id=m.hold_id,
            booking_id=m.booking_id,
            seat_labels=seat_labels,
            hold_expires_at=m.hold.expires_at if m.hold else None,
            joined_at=m.joined_at,
            claimed_at=m.claimed_at,
            confirmed_at=m.confirmed_at,
            created_at=m.created_at,
        )
        member_outs.append(m_out)
        if m.user_id == viewer_id and effective_status != GroupMemberStatus.CANCELLED:
            my_member_out = m_out

    is_creator = group.creator_id == viewer_id
    can_view_token = is_creator or (
        my_member_out is not None
        and my_member_out.status in ACTIVE_GROUP_MEMBER_STATUSES
    )
    remaining_slots = max(group.target_size - active_count, 0)

    return GroupBookingOut(
        id=group.id,
        event_id=group.event_id,
        event_title=event.title if event else None,
        event_venue=event.venue if event else None,
        event_starts_at=event.starts_at if event else None,
        event_price_cents=event.price_cents if event else None,
        event_seating_mode=event.seating_mode if event else None,
        creator_id=group.creator_id,
        creator_name=group.creator.full_name if group.creator else None,
        name=group.name,
        target_size=group.target_size,
        invite_token=group.invite_token if can_view_token else None,
        status=group_status,
        expires_at=group.expires_at,
        created_at=group.created_at,
        server_time=current_time,
        active_member_count=active_count,
        invited_count=invited_count,
        joined_count=joined_count,
        claimed_count=claimed_count,
        confirmed_count=confirmed_count,
        expired_count=expired_count,
        remaining_member_slots=remaining_slots,
        event_available_seats=availability.available_seats,
        is_creator=is_creator,
        my_member=my_member_out,
        members=member_outs,
    )


def _load_group_full(db: Session, group_id: UUID) -> GroupBooking:
    group = db.scalar(
        select(GroupBooking)
        .options(
            joinedload(GroupBooking.event),
            joinedload(GroupBooking.creator),
            joinedload(GroupBooking.members).joinedload(GroupMember.user),
            joinedload(GroupBooking.members).joinedload(GroupMember.hold),
        )
        .where(GroupBooking.id == group_id)
    )
    if group is None:
        raise NotFoundError("Group booking not found", error_code="GROUP_NOT_FOUND")
    return group


def _pick_group_adjacent_seat(
    db: Session,
    *,
    event: Event,
    group_id: UUID,
    now: datetime,
) -> EventSeat:
    """Select an available EventSeat adjacent to existing group members, or center-ranked."""
    ensure_event_seats_generated(db, event)

    peer_hold_ids = list(
        db.scalars(
            select(GroupMember.hold_id).where(
                GroupMember.group_id == group_id,
                GroupMember.status == GroupMemberStatus.CLAIMED,
                GroupMember.hold_id.is_not(None),
            )
        ).all()
    )
    peer_booking_ids = list(
        db.scalars(
            select(GroupMember.booking_id).where(
                GroupMember.group_id == group_id,
                GroupMember.status == GroupMemberStatus.CONFIRMED,
                GroupMember.booking_id.is_not(None),
            )
        ).all()
    )

    peer_seats: list[EventSeat] = []
    if peer_hold_ids or peer_booking_ids:
        alloc_stmt = select(SeatAllocation).options(joinedload(SeatAllocation.seat))
        filters = []
        if peer_hold_ids:
            filters.append(SeatAllocation.hold_id.in_(peer_hold_ids))
        if peer_booking_ids:
            filters.append(SeatAllocation.booking_id.in_(peer_booking_ids))
        from sqlalchemy import or_

        peer_allocs = list(
            db.scalars(
                alloc_stmt.where(
                    SeatAllocation.event_id == event.id,
                    SeatAllocation.status.in_(
                        [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                    ),
                    or_(*filters),
                )
            ).all()
        )
        peer_seats = [a.seat for a in peer_allocs if a.seat is not None]

    if not peer_seats:
        return pick_auto_seats_in_tx(db, event, 1, now=now)[0]

    all_seats = list(
        db.scalars(
            select(EventSeat)
            .where(EventSeat.event_id == event.id)
            .order_by(EventSeat.row_index.asc(), EventSeat.seat_number.asc())
        ).all()
    )
    active_seat_ids = set(
        db.scalars(
            select(SeatAllocation.seat_id).where(
                SeatAllocation.event_id == event.id,
                SeatAllocation.status.in_(
                    [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                ),
            )
        ).all()
    )
    open_seats = [
        s for s in all_seats if not s.is_disabled and s.id not in active_seat_ids
    ]
    if not open_seats:
        raise ConflictError(
            "No open assignable seats remain for this event.",
            error_code="INSUFFICIENT_SEATS",
        )

    def _distance_score(candidate: EventSeat) -> tuple[int, int, int]:
        best_dist = min(
            abs(candidate.row_index - p.row_index) * 10
            + abs(candidate.seat_number - p.seat_number)
            for p in peer_seats
        )
        return (best_dist, -candidate.quality_score, candidate.row_index)

    open_seats.sort(key=_distance_score)
    return open_seats[0]


def create_group_booking(
    db: Session,
    *,
    user_id: UUID,
    event_id: UUID,
    payload: GroupCreateRequest,
) -> GroupBookingOut:
    """Create a collaborative group reservation and add the creator as the first member."""
    try:
        event = inventory.lock_event_for_update(db, event_id)
        if event.status != EventStatus.PUBLISHED:
            raise ConflictError(
                "Cannot create a group booking for a cancelled event",
                error_code="EVENT_CANCELLED",
            )

        now = inventory.utc_now()
        inventory.expire_event_holds_in_tx(db, event.id, now=now)
        availability = inventory.get_event_availability(db, event, now=now)

        if availability.available_seats < payload.target_size:
            raise ConflictError(
                f"Only {availability.available_seats} seat(s) remain available; cannot create a group of {payload.target_size}.",
                error_code="INSUFFICIENT_SEATS",
            )

        creator = db.get(User, user_id)
        if creator is None:
            raise NotFoundError("User not found", error_code="USER_NOT_FOUND")

        unique_emails: list[str] = []
        seen_emails = {creator.email.lower()}
        for raw_email in payload.invite_emails:
            cleaned = str(raw_email).strip().lower()
            if cleaned and cleaned not in seen_emails:
                seen_emails.add(cleaned)
                unique_emails.append(cleaned)

        if 1 + len(unique_emails) > payload.target_size:
            raise ConflictError(
                f"Initial invites ({len(unique_emails)}) plus creator exceed target size ({payload.target_size}).",
                error_code="GROUP_CAPACITY_EXCEEDED",
            )

        group = GroupBooking(
            event_id=event.id,
            creator_id=creator.id,
            name=payload.name,
            target_size=payload.target_size,
            invite_token=generate_invite_token(),
            status=GroupBookingStatus.OPEN,
            expires_at=now + timedelta(minutes=payload.expiry_minutes),
        )
        db.add(group)
        db.flush()

        db.add(
            GroupMember(
                group_id=group.id,
                user_id=creator.id,
                invited_email=creator.email.lower(),
                status=GroupMemberStatus.JOINED,
                joined_at=now,
            )
        )
        for invite_email in unique_emails:
            db.add(
                GroupMember(
                    group_id=group.id,
                    user_id=None,
                    invited_email=invite_email,
                    status=GroupMemberStatus.INVITED,
                )
            )

        db.commit()
        loaded = _load_group_full(db, group.id)
        return _serialize_group(db, loaded, viewer_id=user_id, now=inventory.utc_now())
    except Exception:
        db.rollback()
        raise


def list_my_groups(db: Session, *, user_id: UUID) -> list[GroupBookingOut]:
    """List groups created by or containing the authenticated user."""
    now = inventory.utc_now()
    member_group_ids = set(
        db.scalars(
            select(GroupMember.group_id).where(
                GroupMember.user_id == user_id,
                GroupMember.status != GroupMemberStatus.CANCELLED,
            )
        ).all()
    )
    created_group_ids = set(
        db.scalars(
            select(GroupBooking.id).where(GroupBooking.creator_id == user_id)
        ).all()
    )
    all_ids = list(member_group_ids | created_group_ids)
    if not all_ids:
        return []

    groups = list(
        db.scalars(
            select(GroupBooking)
            .options(
                joinedload(GroupBooking.event),
                joinedload(GroupBooking.creator),
                joinedload(GroupBooking.members).joinedload(GroupMember.user),
                joinedload(GroupBooking.members).joinedload(GroupMember.hold),
            )
            .where(GroupBooking.id.in_(all_ids))
            .order_by(GroupBooking.created_at.desc())
        )
        .unique()
        .all()
    )
    return [_serialize_group(db, grp, viewer_id=user_id, now=now) for grp in groups]


def get_group_detail(
    db: Session, *, user_id: UUID, group_id: UUID
) -> GroupBookingOut:
    """Return full details for a group if caller is creator or a member."""
    group = _load_group_full(db, group_id)
    is_member = any(m.user_id == user_id for m in group.members)
    if group.creator_id != user_id and not is_member:
        raise ForbiddenError(
            "You do not have access to this group booking",
            error_code="NOT_GROUP_MEMBER",
        )
    return _serialize_group(db, group, viewer_id=user_id)


def preview_group_invite(
    db: Session, *, user_id: UUID, invite_token: str
) -> GroupInvitePreviewOut:
    """Preview group details from an invite link without mutating state."""
    group = db.scalar(
        select(GroupBooking)
        .options(
            joinedload(GroupBooking.event),
            joinedload(GroupBooking.creator),
            joinedload(GroupBooking.members),
        )
        .where(GroupBooking.invite_token == invite_token.strip())
    )
    if group is None:
        raise NotFoundError(
            "Group invitation link is invalid or has rotated",
            error_code="GROUP_INVITE_INVALID",
        )

    now = inventory.utc_now()
    user = db.get(User, user_id)
    availability = inventory.get_event_availability(db, group.event, now=now)
    effective_status = _expire_group_in_memory_check(group, now)

    active_count = sum(
        1 for m in group.members if m.status in ACTIVE_GROUP_MEMBER_STATUSES
    )
    already_member = any(
        m.user_id == user_id and m.status in JOINED_OR_HIGHER_STATUSES
        for m in group.members
    )
    has_email_invite = bool(
        user
        and any(
            m.status == GroupMemberStatus.INVITED
            and m.invited_email == user.email.lower()
            for m in group.members
        )
    )
    remaining_slots = max(group.target_size - active_count, 0)

    eligible = True
    reason: str | None = None
    if group.event.status != EventStatus.PUBLISHED:
        eligible = False
        reason = "This event has been cancelled by the organiser."
    elif effective_status == GroupBookingStatus.EXPIRED:
        eligible = False
        reason = "This group booking window has expired."
    elif effective_status == GroupBookingStatus.CANCELLED:
        eligible = False
        reason = "This group booking was cancelled by its creator."
    elif effective_status == GroupBookingStatus.COMPLETED:
        eligible = False
        reason = "This group booking has already completed."
    elif already_member:
        eligible = True
        reason = None
    elif not has_email_invite and remaining_slots <= 0:
        eligible = False
        reason = "This group has reached its maximum size."
    elif availability.available_seats <= 0:
        eligible = False
        reason = "No open seats remain for this event."

    return GroupInvitePreviewOut(
        group_id=group.id,
        name=group.name,
        event_id=group.event_id,
        event_title=group.event.title,
        event_venue=group.event.venue,
        event_starts_at=group.event.starts_at,
        event_price_cents=group.event.price_cents,
        event_seating_mode=group.event.seating_mode,
        creator_name=group.creator.full_name,
        target_size=group.target_size,
        active_member_count=active_count,
        remaining_member_slots=remaining_slots,
        event_available_seats=availability.available_seats,
        status=effective_status,
        expires_at=group.expires_at,
        server_time=now,
        already_member=already_member,
        eligible=eligible,
        ineligible_reason=reason,
    )


def join_group_by_token(
    db: Session, *, user_id: UUID, invite_token: str
) -> GroupBookingOut:
    """Join a group booking using a valid invitation token."""
    meta = db.scalar(
        select(GroupBooking).where(GroupBooking.invite_token == invite_token.strip())
    )
    if meta is None:
        raise NotFoundError(
            "Group invitation link is invalid or has rotated",
            error_code="GROUP_INVITE_INVALID",
        )

    try:
        event = inventory.lock_event_for_update(db, meta.event_id)
        now = inventory.utc_now()
        inventory.expire_event_holds_in_tx(db, event.id, now=now)

        group = db.scalar(
            select(GroupBooking)
            .where(GroupBooking.id == meta.id)
            .with_for_update()
        )
        if group is None:
            raise NotFoundError(
                "Group invitation link is invalid", error_code="GROUP_INVITE_INVALID"
            )

        if event.status != EventStatus.PUBLISHED:
            raise ConflictError(
                "Cannot join a group for a cancelled event",
                error_code="EVENT_CANCELLED",
            )
        if group.status == GroupBookingStatus.EXPIRED or group.expires_at <= now:
            raise GoneError(
                "This group invitation has expired", error_code="GROUP_EXPIRED"
            )
        if group.status == GroupBookingStatus.CANCELLED:
            raise ConflictError(
                "This group booking has been cancelled",
                error_code="GROUP_CANCELLED",
            )
        if group.status == GroupBookingStatus.COMPLETED:
            raise ConflictError(
                "This group booking is already completed",
                error_code="GROUP_COMPLETED",
            )

        user = db.get(User, user_id)
        if user is None:
            raise NotFoundError("User not found", error_code="USER_NOT_FOUND")

        members = list(
            db.scalars(
                select(GroupMember)
                .where(GroupMember.group_id == group.id)
                .with_for_update()
            ).all()
        )
        existing_user = next(
            (
                m
                for m in members
                if m.user_id == user.id and m.status in JOINED_OR_HIGHER_STATUSES
            ),
            None,
        )
        if existing_user is not None:
            raise ConflictError(
                "You are already a member of this group booking",
                error_code="ALREADY_GROUP_MEMBER",
            )

        availability = inventory.get_event_availability(db, event, now=now)
        if availability.available_seats < 1:
            raise ConflictError(
                "No seats remain available for this event",
                error_code="INSUFFICIENT_SEATS",
            )

        invited_match = next(
            (
                m
                for m in members
                if m.status == GroupMemberStatus.INVITED
                and m.invited_email == user.email.lower()
            ),
            None,
        )
        if invited_match is not None:
            invited_match.user_id = user.id
            invited_match.status = GroupMemberStatus.JOINED
            invited_match.joined_at = now
            invited_match.updated_at = now
        else:
            active_slots = sum(
                1 for m in members if m.status in ACTIVE_GROUP_MEMBER_STATUSES
            )
            if active_slots >= group.target_size:
                raise ConflictError(
                    "This group booking has reached its maximum size",
                    error_code="GROUP_FULL",
                )
            db.add(
                GroupMember(
                    group_id=group.id,
                    user_id=user.id,
                    invited_email=user.email.lower(),
                    status=GroupMemberStatus.JOINED,
                    joined_at=now,
                )
            )

        db.commit()
        loaded = _load_group_full(db, group.id)
        return _serialize_group(db, loaded, viewer_id=user_id, now=inventory.utc_now())
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "You are already a member of this group booking",
            error_code="ALREADY_GROUP_MEMBER",
        ) from exc
    except Exception:
        db.rollback()
        raise


def invite_member_to_group(
    db: Session, *, creator_id: UUID, group_id: UUID, email: str
) -> GroupBookingOut:
    """Invite an attendee by email to occupy a pending slot in the group."""
    cleaned_email = email.strip().lower()
    meta = db.scalar(select(GroupBooking).where(GroupBooking.id == group_id))
    if meta is None:
        raise NotFoundError("Group booking not found", error_code="GROUP_NOT_FOUND")

    try:
        event = inventory.lock_event_for_update(db, meta.event_id)
        now = inventory.utc_now()
        inventory.expire_event_holds_in_tx(db, event.id, now=now)

        group = db.scalar(
            select(GroupBooking).where(GroupBooking.id == group_id).with_for_update()
        )
        if group is None:
            raise NotFoundError("Group booking not found", error_code="GROUP_NOT_FOUND")
        if group.creator_id != creator_id:
            raise ForbiddenError(
                "Only the group creator can send member invites",
                error_code="NOT_GROUP_CREATOR",
            )
        if group.status == GroupBookingStatus.EXPIRED or group.expires_at <= now:
            raise GoneError("Group booking has expired", error_code="GROUP_EXPIRED")
        if group.status != GroupBookingStatus.OPEN:
            raise ConflictError(
                f"Cannot invite members to a group with status '{group.status.value}'",
                error_code="INVALID_GROUP_STATE",
            )

        members = list(
            db.scalars(
                select(GroupMember)
                .where(GroupMember.group_id == group.id)
                .with_for_update()
            ).all()
        )
        active_members = [m for m in members if m.status in ACTIVE_GROUP_MEMBER_STATUSES]
        if len(active_members) >= group.target_size:
            raise ConflictError(
                "Group has reached its maximum size", error_code="GROUP_FULL"
            )

        active_user_ids = [m.user_id for m in active_members if m.user_id is not None]
        active_emails = set(
            e.lower()
            for e in db.scalars(
                select(User.email).where(User.id.in_(active_user_ids))
            ).all()
        ) if active_user_ids else set()

        for m in active_members:
            if m.invited_email == cleaned_email:
                raise ConflictError(
                    "This email is already invited or an active member of the group",
                    error_code="ALREADY_GROUP_MEMBER",
                )
        if cleaned_email in active_emails:
            raise ConflictError(
                "This email is already an active member of the group",
                error_code="ALREADY_GROUP_MEMBER",
            )

        db.add(
            GroupMember(
                group_id=group.id,
                user_id=None,
                invited_email=cleaned_email,
                status=GroupMemberStatus.INVITED,
            )
        )
        db.commit()
        loaded = _load_group_full(db, group.id)
        return _serialize_group(db, loaded, viewer_id=creator_id, now=inventory.utc_now())
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "This email is already invited to the group",
            error_code="ALREADY_GROUP_MEMBER",
        ) from exc
    except Exception:
        db.rollback()
        raise


def claim_group_seat(
    db: Session,
    *,
    user_id: UUID,
    group_id: UUID,
    seat_id: UUID | None = None,
) -> GroupBookingOut:
    """Atomically claim one seat (held under group expiration window) for an active member."""
    meta = db.scalar(select(GroupBooking).where(GroupBooking.id == group_id))
    if meta is None:
        raise NotFoundError("Group booking not found", error_code="GROUP_NOT_FOUND")

    try:
        event = inventory.lock_event_for_update(db, meta.event_id)
        now = inventory.utc_now()
        inventory.expire_event_holds_in_tx(db, event.id, now=now)

        group = db.scalar(
            select(GroupBooking).where(GroupBooking.id == group_id).with_for_update()
        )
        if group is None:
            raise NotFoundError("Group booking not found", error_code="GROUP_NOT_FOUND")
        if event.status != EventStatus.PUBLISHED:
            raise ConflictError(
                "Cannot claim seats for a cancelled event",
                error_code="EVENT_CANCELLED",
            )
        if group.status == GroupBookingStatus.EXPIRED or group.expires_at <= now:
            raise GoneError("Group booking has expired", error_code="GROUP_EXPIRED")
        if group.status != GroupBookingStatus.OPEN:
            raise ConflictError(
                f"Group booking is '{group.status.value}' and no longer accepts claims",
                error_code="INVALID_GROUP_STATE",
            )

        member = db.scalar(
            select(GroupMember)
            .where(
                GroupMember.group_id == group.id,
                GroupMember.user_id == user_id,
                GroupMember.status.in_(list(JOINED_OR_HIGHER_STATUSES)),
            )
            .with_for_update()
        )
        if member is None:
            raise ForbiddenError(
                "Only joined members of this group can claim a seat",
                error_code="NOT_GROUP_MEMBER",
            )
        if member.status in {GroupMemberStatus.CLAIMED, GroupMemberStatus.CONFIRMED}:
            raise ConflictError(
                "You have already claimed or confirmed your seat in this group",
                error_code="MEMBER_ALREADY_CLAIMED",
            )

        availability = inventory.get_event_availability(db, event, now=now)
        if availability.available_seats < 1:
            raise ConflictError(
                "No open seats remain for this event",
                error_code="INSUFFICIENT_SEATS",
            )

        chosen_seat: EventSeat | None = None
        if seat_id is not None:
            if event.seating_mode != "assigned":
                raise ConflictError(
                    "This event uses General Admission seating and does not accept specific seat IDs",
                    error_code="SEAT_SELECTION_UNSUPPORTED",
                )
            chosen_seat = db.scalar(
                select(EventSeat)
                .where(EventSeat.event_id == event.id, EventSeat.id == seat_id)
                .with_for_update()
            )
            if chosen_seat is None:
                raise NotFoundError(
                    "Selected seat does not exist for this event",
                    error_code="SEAT_NOT_FOUND",
                )
            if chosen_seat.is_disabled:
                raise ConflictError(
                    f"Seat {chosen_seat.seat_label} is disabled",
                    error_code="SEAT_DISABLED",
                )
            existing_alloc = db.scalar(
                select(SeatAllocation).where(
                    SeatAllocation.seat_id == chosen_seat.id,
                    SeatAllocation.status.in_(
                        [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                    ),
                )
            )
            if existing_alloc is not None:
                raise ConflictError(
                    f"Seat {chosen_seat.seat_label} is no longer available",
                    error_code="SEAT_ALREADY_RESERVED",
                )
        elif event.seating_mode == "assigned":
            chosen_seat = _pick_group_adjacent_seat(
                db, event=event, group_id=group.id, now=now
            )

        hold = SeatHold(
            event_id=event.id,
            user_id=user_id,
            seat_count=1,
            status=HoldStatus.ACTIVE,
            expires_at=group.expires_at,
        )
        db.add(hold)
        db.flush()

        if chosen_seat is not None:
            db.add(
                SeatAllocation(
                    event_id=event.id,
                    seat_id=chosen_seat.id,
                    hold_id=hold.id,
                    status=SeatAllocationStatus.HELD,
                    created_at=now,
                    updated_at=now,
                )
            )

        member.status = GroupMemberStatus.CLAIMED
        member.hold_id = hold.id
        member.claimed_at = now
        member.updated_at = now
        db.commit()

        loaded = _load_group_full(db, group.id)
        return _serialize_group(db, loaded, viewer_id=user_id, now=inventory.utc_now())
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "Selected seat was just claimed by another attendee",
            error_code="SEAT_ALREADY_RESERVED",
        ) from exc
    except Exception:
        db.rollback()
        raise


def release_group_seat_claim(
    db: Session, *, user_id: UUID, group_id: UUID
) -> GroupBookingOut:
    """Release an unconfirmed seat claim back to inventory and return member to joined."""
    meta = db.scalar(select(GroupBooking).where(GroupBooking.id == group_id))
    if meta is None:
        raise NotFoundError("Group booking not found", error_code="GROUP_NOT_FOUND")

    try:
        event = inventory.lock_event_for_update(db, meta.event_id)
        now = inventory.utc_now()
        inventory.expire_event_holds_in_tx(db, event.id, now=now)

        group = db.scalar(
            select(GroupBooking).where(GroupBooking.id == group_id).with_for_update()
        )
        if group is None:
            raise NotFoundError("Group booking not found", error_code="GROUP_NOT_FOUND")

        member = db.scalar(
            select(GroupMember)
            .where(
                GroupMember.group_id == group.id,
                GroupMember.user_id == user_id,
                GroupMember.status == GroupMemberStatus.CLAIMED,
            )
            .with_for_update()
        )
        if member is None:
            raise ConflictError(
                "You do not have an active unconfirmed seat claim to release",
                error_code="NO_ACTIVE_CLAIM",
            )

        if member.hold_id is not None:
            hold = db.scalar(
                select(SeatHold)
                .where(SeatHold.id == member.hold_id)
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

        member.status = GroupMemberStatus.JOINED
        member.hold_id = None
        member.claimed_at = None
        member.updated_at = now
        db.flush()

        inventory.promote_waitlist_in_tx(
            db,
            event,
            now=now,
            offer_window_seconds=get_settings().waitlist_offer_window_seconds,
        )
        db.commit()

        loaded = _load_group_full(db, group.id)
        return _serialize_group(db, loaded, viewer_id=user_id, now=inventory.utc_now())
    except Exception:
        db.rollback()
        raise


def confirm_group_member_seat(
    db: Session,
    *,
    user_id: UUID,
    group_id: UUID,
    idempotency_key: str,
) -> tuple[BookingOut, bool]:
    """Confirm the authenticated group member's claimed seat hold into a confirmed booking."""
    member = db.scalar(
        select(GroupMember).where(
            GroupMember.group_id == group_id,
            GroupMember.user_id == user_id,
            GroupMember.status.in_(
                [GroupMemberStatus.CLAIMED, GroupMemberStatus.CONFIRMED]
            ),
        )
    )
    if member is None or member.hold_id is None:
        raise ConflictError(
            "Claim a seat in the group before confirming your booking",
            error_code="NO_ACTIVE_CLAIM",
        )

    booking, is_replay = inventory.confirm_hold(
        db,
        user_id=user_id,
        hold_id=member.hold_id,
        idempotency_key=idempotency_key,
    )
    event = db.get(Event, booking.event_id)
    seats_map = load_booking_seats_map(db, [booking.id])
    return (
        to_booking_out(
            booking,
            event=event,
            idempotent_replay=is_replay,
            seat_labels=seats_map.get(booking.id),
        ),
        is_replay,
    )


def remove_group_member(
    db: Session,
    *,
    actor_id: UUID,
    group_id: UUID,
    member_id: UUID | None = None,
) -> GroupBookingOut:
    """Allow a member to leave voluntarily or the group creator to remove an unconfirmed member."""
    meta = db.scalar(select(GroupBooking).where(GroupBooking.id == group_id))
    if meta is None:
        raise NotFoundError("Group booking not found", error_code="GROUP_NOT_FOUND")

    try:
        event = inventory.lock_event_for_update(db, meta.event_id)
        now = inventory.utc_now()
        inventory.expire_event_holds_in_tx(db, event.id, now=now)

        group = db.scalar(
            select(GroupBooking).where(GroupBooking.id == group_id).with_for_update()
        )
        if group is None:
            raise NotFoundError("Group booking not found", error_code="GROUP_NOT_FOUND")

        if member_id is not None:
            if group.creator_id != actor_id:
                raise ForbiddenError(
                    "Only the group creator can remove other members",
                    error_code="NOT_GROUP_CREATOR",
                )
            target = db.scalar(
                select(GroupMember)
                .where(
                    GroupMember.id == member_id,
                    GroupMember.group_id == group.id,
                    GroupMember.status.in_(list(ACTIVE_GROUP_MEMBER_STATUSES)),
                )
                .with_for_update()
            )
            if target is None:
                raise NotFoundError(
                    "Active group member not found", error_code="GROUP_MEMBER_NOT_FOUND"
                )
            if target.user_id == group.creator_id:
                raise ConflictError(
                    "Use Cancel Group to close your own group reservation",
                    error_code="CANNOT_REMOVE_CREATOR",
                )
        else:
            target = db.scalar(
                select(GroupMember)
                .where(
                    GroupMember.group_id == group.id,
                    GroupMember.user_id == actor_id,
                    GroupMember.status.in_(list(ACTIVE_GROUP_MEMBER_STATUSES)),
                )
                .with_for_update()
            )
            if target is None:
                raise ForbiddenError(
                    "You are not an active member of this group",
                    error_code="NOT_GROUP_MEMBER",
                )
            if group.creator_id == actor_id:
                raise ConflictError(
                    "Group creators cannot leave without cancelling the group",
                    error_code="CANNOT_REMOVE_CREATOR",
                )

        if target.status == GroupMemberStatus.CONFIRMED:
            raise ConflictError(
                "Confirmed member bookings must be cancelled individually from My Bookings",
                error_code="MEMBER_ALREADY_CONFIRMED",
            )

        released_seat = False
        if target.hold_id is not None and target.status == GroupMemberStatus.CLAIMED:
            hold = db.scalar(
                select(SeatHold)
                .where(SeatHold.id == target.hold_id)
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
                released_seat = True

        target.status = GroupMemberStatus.CANCELLED
        target.updated_at = now
        if released_seat:
            db.flush()
            inventory.promote_waitlist_in_tx(
                db,
                event,
                now=now,
                offer_window_seconds=get_settings().waitlist_offer_window_seconds,
            )
        db.commit()

        loaded = _load_group_full(db, group.id)
        return _serialize_group(db, loaded, viewer_id=actor_id, now=inventory.utc_now())
    except Exception:
        db.rollback()
        raise


def cancel_group_booking(
    db: Session, *, creator_id: UUID, group_id: UUID
) -> GroupBookingOut:
    """Cancel an open group booking and release all unconfirmed group seat claims."""
    meta = db.scalar(select(GroupBooking).where(GroupBooking.id == group_id))
    if meta is None:
        raise NotFoundError("Group booking not found", error_code="GROUP_NOT_FOUND")

    try:
        event = inventory.lock_event_for_update(db, meta.event_id)
        now = inventory.utc_now()
        inventory.expire_event_holds_in_tx(db, event.id, now=now)

        group = db.scalar(
            select(GroupBooking).where(GroupBooking.id == group_id).with_for_update()
        )
        if group is None:
            raise NotFoundError("Group booking not found", error_code="GROUP_NOT_FOUND")
        if group.creator_id != creator_id:
            raise ForbiddenError(
                "Only the group creator can cancel this group booking",
                error_code="NOT_GROUP_CREATOR",
            )
        if group.status == GroupBookingStatus.CANCELLED:
            raise ConflictError(
                "Group booking is already cancelled",
                error_code="GROUP_ALREADY_CANCELLED",
            )

        members = list(
            db.scalars(
                select(GroupMember)
                .where(GroupMember.group_id == group.id)
                .with_for_update()
            ).all()
        )
        hold_ids_to_release = [
            m.hold_id
            for m in members
            if m.hold_id is not None and m.status == GroupMemberStatus.CLAIMED
        ]

        if hold_ids_to_release:
            db.execute(
                update(SeatHold)
                .where(
                    SeatHold.id.in_(hold_ids_to_release),
                    SeatHold.status == HoldStatus.ACTIVE,
                )
                .values(status=HoldStatus.RELEASED, updated_at=now)
            )
            db.execute(
                update(SeatAllocation)
                .where(
                    SeatAllocation.hold_id.in_(hold_ids_to_release),
                    SeatAllocation.status == SeatAllocationStatus.HELD,
                )
                .values(status=SeatAllocationStatus.RELEASED, updated_at=now)
            )

        for m in members:
            if m.status in {
                GroupMemberStatus.INVITED,
                GroupMemberStatus.JOINED,
                GroupMemberStatus.CLAIMED,
            }:
                m.status = GroupMemberStatus.CANCELLED
                m.updated_at = now

        group.status = GroupBookingStatus.CANCELLED
        group.updated_at = now
        db.flush()

        if hold_ids_to_release:
            inventory.promote_waitlist_in_tx(
                db,
                event,
                now=now,
                offer_window_seconds=get_settings().waitlist_offer_window_seconds,
            )

        db.commit()
        loaded = _load_group_full(db, group.id)
        return _serialize_group(db, loaded, viewer_id=creator_id, now=inventory.utc_now())
    except Exception:
        db.rollback()
        raise


def rotate_group_invite_token(
    db: Session, *, creator_id: UUID, group_id: UUID
) -> GroupBookingOut:
    """Rotate a group's invitation token so previously shared links become invalid."""
    group = db.scalar(select(GroupBooking).where(GroupBooking.id == group_id))
    if group is None:
        raise NotFoundError("Group booking not found", error_code="GROUP_NOT_FOUND")
    if group.creator_id != creator_id:
        raise ForbiddenError(
            "Only the group creator can rotate invitation links",
            error_code="NOT_GROUP_CREATOR",
        )
    if group.status != GroupBookingStatus.OPEN:
        raise ConflictError(
            "Only open groups can rotate invitation links",
            error_code="INVALID_GROUP_STATE",
        )

    group.invite_token = generate_invite_token()
    group.updated_at = inventory.utc_now()
    db.commit()

    loaded = _load_group_full(db, group.id)
    return _serialize_group(db, loaded, viewer_id=creator_id, now=inventory.utc_now())

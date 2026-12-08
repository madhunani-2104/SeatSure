from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.group import GroupBookingStatus, GroupMemberStatus


class GroupCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    target_size: int = Field(default=4, ge=2, le=20)
    expiry_minutes: int = Field(default=60, ge=5, le=1440)
    invite_emails: list[EmailStr] = Field(default_factory=list, max_length=19)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Group name must be at least 2 characters")
        return cleaned


class GroupInviteRequest(BaseModel):
    email: EmailStr


class GroupClaimSeatRequest(BaseModel):
    seat_id: UUID | None = None


class GroupMemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    group_id: UUID
    user_id: UUID | None = None
    user_name: str | None = None
    invited_email: str | None = None
    status: GroupMemberStatus
    hold_id: UUID | None = None
    booking_id: UUID | None = None
    seat_labels: list[str] = Field(default_factory=list)
    hold_expires_at: datetime | None = None
    joined_at: datetime | None = None
    claimed_at: datetime | None = None
    confirmed_at: datetime | None = None
    created_at: datetime


class GroupBookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_id: UUID
    event_title: str | None = None
    event_venue: str | None = None
    event_starts_at: datetime | None = None
    event_price_cents: int | None = None
    event_seating_mode: str | None = None
    creator_id: UUID
    creator_name: str | None = None
    name: str
    target_size: int
    invite_token: str | None = None
    status: GroupBookingStatus
    expires_at: datetime
    created_at: datetime
    server_time: datetime
    active_member_count: int = 0
    invited_count: int = 0
    joined_count: int = 0
    claimed_count: int = 0
    confirmed_count: int = 0
    expired_count: int = 0
    remaining_member_slots: int = 0
    event_available_seats: int = 0
    is_creator: bool = False
    my_member: GroupMemberOut | None = None
    members: list[GroupMemberOut] = Field(default_factory=list)


class GroupInvitePreviewOut(BaseModel):
    group_id: UUID
    name: str
    event_id: UUID
    event_title: str
    event_venue: str
    event_starts_at: datetime
    event_price_cents: int
    event_seating_mode: str
    creator_name: str
    target_size: int
    active_member_count: int
    remaining_member_slots: int
    event_available_seats: int
    status: GroupBookingStatus
    expires_at: datetime
    server_time: datetime
    already_member: bool = False
    eligible: bool = True
    ineligible_reason: str | None = None

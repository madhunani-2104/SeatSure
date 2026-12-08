from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.waitlist import WaitlistStatus


class WaitlistJoinRequest(BaseModel):
    seat_count: int = Field(default=1, ge=1, le=50)
    preferred_section: str | None = Field(default=None, min_length=2, max_length=40)

    @field_validator("preferred_section")
    @classmethod
    def clean_section(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class WaitlistEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_id: UUID
    event_title: str | None = None
    event_venue: str | None = None
    event_starts_at: datetime | None = None
    event_price_cents: int | None = None
    user_id: UUID
    seat_count: int
    preferred_section: str | None = None
    status: WaitlistStatus
    queue_position: int | None = None
    people_ahead: int | None = None
    total_waiting: int = 0
    offered_hold_id: UUID | None = None
    offered_seat_labels: list[str] = Field(default_factory=list)
    offer_expires_at: datetime | None = None
    promoted_at: datetime | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    server_time: datetime


class EventWaitlistSummaryOut(BaseModel):
    event_id: UUID
    waiting_count: int = 0
    offered_count: int = 0
    promoted_count: int = 0
    available_sections: list[str] = Field(default_factory=list)
    my_entry: WaitlistEntryOut | None = None
    server_time: datetime

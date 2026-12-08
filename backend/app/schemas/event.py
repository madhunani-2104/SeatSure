from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.event import EventStatus

SeatingMode = Literal["general", "assigned"]


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class EventCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=4000)
    venue: str = Field(min_length=2, max_length=255)
    starts_at: datetime
    capacity: int = Field(gt=0, le=100_000)
    price_cents: int = Field(default=0, ge=0, le=100_000_000)
    category: str | None = Field(default=None, min_length=2, max_length=64)
    seating_mode: SeatingMode = "general"
    layout_rows: int | None = Field(default=None, ge=1, le=50)
    layout_cols: int | None = Field(default=None, ge=1, le=30)

    @field_validator("title", "venue")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank")
        return cleaned

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        return value.strip()

    @field_validator("category")
    @classmethod
    def strip_category(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("starts_at")
    @classmethod
    def normalize_starts_at(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class EventUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    venue: str | None = Field(default=None, min_length=2, max_length=255)
    starts_at: datetime | None = None
    capacity: int | None = Field(default=None, gt=0, le=100_000)
    price_cents: int | None = Field(default=None, ge=0, le=100_000_000)
    category: str | None = Field(default=None, min_length=2, max_length=64)
    seating_mode: SeatingMode | None = None
    layout_rows: int | None = Field(default=None, ge=1, le=50)
    layout_cols: int | None = Field(default=None, ge=1, le=30)
    status: EventStatus | None = None

    @field_validator("category")
    @classmethod
    def strip_category(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("starts_at")
    @classmethod
    def normalize_starts_at(cls, value: datetime | None) -> datetime | None:
        return _ensure_utc(value) if value is not None else None


class EventAvailability(BaseModel):
    capacity: int
    active_holds: int
    confirmed_bookings: int
    available_seats: int


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organiser_id: UUID
    organiser_name: str | None = None
    title: str
    description: str
    venue: str
    starts_at: datetime
    capacity: int
    price_cents: int
    category: str = "Community"
    seating_mode: SeatingMode = "general"
    layout_rows: int | None = None
    layout_cols: int | None = None
    status: EventStatus
    created_at: datetime
    availability: EventAvailability
    waitlist_waiting_count: int = 0
    waitlist_offered_count: int = 0
    waitlist_promoted_count: int = 0


class OrganiserActivityItem(BaseModel):
    id: UUID
    event_id: UUID
    event_title: str
    record_type: str
    status: str
    seat_count: int
    timestamp: datetime

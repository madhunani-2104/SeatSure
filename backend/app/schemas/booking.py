from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.booking import BookingStatus
from app.schemas.hold import HoldOut


class BookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_id: UUID
    event_title: str | None = None
    event_venue: str | None = None
    event_starts_at: datetime | None = None
    event_price_cents: int | None = None
    user_id: UUID
    hold_id: UUID
    seat_count: int
    seat_labels: list[str] = Field(default_factory=list)
    status: BookingStatus
    idempotency_key: str
    created_at: datetime
    cancelled_at: datetime | None = None
    idempotent_replay: bool = False


class MyBookingsResponse(BaseModel):
    holds: list[HoldOut]
    bookings: list[BookingOut]
    server_time: datetime

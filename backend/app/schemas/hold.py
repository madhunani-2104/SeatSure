from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.hold import HoldStatus


class HoldCreateRequest(BaseModel):
    seat_count: int = Field(ge=1, le=50)


class HoldOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_id: UUID
    event_title: str | None = None
    event_venue: str | None = None
    event_starts_at: datetime | None = None
    event_price_cents: int | None = None
    user_id: UUID
    seat_count: int
    status: HoldStatus
    expires_at: datetime
    created_at: datetime
    server_time: datetime

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.hold import HoldStatus


class HoldCreateRequest(BaseModel):
    seat_count: int | None = Field(default=None, ge=1, le=50)
    seat_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=50)
    auto_pick_seats: bool = False

    @model_validator(mode="after")
    def validate_seat_request(self) -> "HoldCreateRequest":
        if self.seat_ids is not None:
            if len(set(self.seat_ids)) != len(self.seat_ids):
                raise ValueError("Duplicate seat_ids are not allowed")
            if self.seat_count is not None and self.seat_count != len(self.seat_ids):
                raise ValueError("seat_count must match the number of provided seat_ids")
            self.seat_count = len(self.seat_ids)
        elif self.seat_count is None:
            raise ValueError("Either seat_count or seat_ids must be provided")
        return self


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
    seat_ids: list[UUID] = Field(default_factory=list)
    seat_labels: list[str] = Field(default_factory=list)
    status: HoldStatus
    expires_at: datetime
    created_at: datetime
    server_time: datetime

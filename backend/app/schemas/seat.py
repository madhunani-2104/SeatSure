from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

SeatState = Literal["available", "held", "booked", "disabled"]
SuggestionKind = Literal["best_adjacent", "alternative_adjacent", "split_cluster", "best_available"]


class EventSeatOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_id: UUID
    section: str
    row_label: str
    row_index: int
    seat_number: int
    seat_label: str
    quality_score: float
    is_disabled: bool
    status: SeatState
    held_by_current_user: bool = False
    booked_by_current_user: bool = False
    hold_expires_at: datetime | None = None


class SeatSuggestionOut(BaseModel):
    kind: SuggestionKind
    label: str
    reason: str
    is_adjacent: bool
    average_score: float
    seat_ids: list[UUID]
    seat_labels: list[str]
    seats: list[EventSeatOut] = Field(default_factory=list)


class EventSeatMapSummary(BaseModel):
    total_physical_seats: int
    enabled_seats: int
    available_seats: int
    held_seats: int
    booked_seats: int
    disabled_seats: int
    unassigned_held_seats: int = 0
    unassigned_booked_seats: int = 0


class EventSeatMapResponse(BaseModel):
    event_id: UUID
    seating_mode: Literal["general", "assigned"]
    layout_rows: int | None = None
    layout_cols: int | None = None
    summary: EventSeatMapSummary
    seats: list[EventSeatOut] = Field(default_factory=list)
    suggestions: list[SeatSuggestionOut] = Field(default_factory=list)
    suggestion_note: str | None = None
    server_time: datetime


class SeatMapConfigureRequest(BaseModel):
    seating_mode: Literal["general", "assigned"] = "assigned"
    layout_rows: int | None = Field(default=None, ge=1, le=50)
    layout_cols: int | None = Field(default=None, ge=1, le=30)
    disabled_seat_labels: list[str] = Field(default_factory=list, max_length=500)

    @field_validator("disabled_seat_labels")
    @classmethod
    def clean_labels(cls, labels: list[str]) -> list[str]:
        return [lbl.strip().upper() for lbl in labels if lbl.strip()]


class SeatToggleDisabledRequest(BaseModel):
    is_disabled: bool

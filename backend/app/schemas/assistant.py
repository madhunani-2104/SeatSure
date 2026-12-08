from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.booking import BookingOut
from app.schemas.event import EventOut
from app.schemas.group import GroupBookingOut
from app.schemas.hold import HoldOut
from app.schemas.seat import SeatSuggestionOut
from app.schemas.waitlist import WaitlistEntryOut


class AssistantConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=500)


class AssistantQueryRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    current_event_id: UUID | None = None
    conversation_history: list[AssistantConversationMessage] = Field(
        default_factory=list, max_length=12
    )


class AssistantAction(BaseModel):
    label: str
    kind: Literal["navigate", "confirm_hold_intent", "cancel_booking_intent"]
    target_path: str
    event_id: UUID | None = None
    booking_id: UUID | None = None
    seat_count: int | None = None


class AssistantQueryResponse(BaseModel):
    reply: str
    mode: Literal["rule-based", "openrouter"] = "rule-based"
    llm_connected: bool = False
    model_label: str = "Rule-Based Assistant (Live PostgreSQL Data)"
    limitation_note: str = (
        "No external LLM API key is configured; responses use deterministic rule-based matching against live PostgreSQL data."
    )
    events: list[EventOut] = Field(default_factory=list)
    holds: list[HoldOut] = Field(default_factory=list)
    bookings: list[BookingOut] = Field(default_factory=list)
    seat_suggestions: list[SeatSuggestionOut] = Field(default_factory=list)
    waitlist_entries: list[WaitlistEntryOut] = Field(default_factory=list)
    groups: list[GroupBookingOut] = Field(default_factory=list)
    actions: list[AssistantAction] = Field(default_factory=list)
    server_time: datetime

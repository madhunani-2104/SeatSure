import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class EventStatus(str, enum.Enum):
    PUBLISHED = "published"
    CANCELLED = "cancelled"


class Event(Base):
    """Ticketed event with fixed seat capacity serialized via row-level locks."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("capacity > 0", name="ck_events_capacity_positive"),
        CheckConstraint("price_cents >= 0", name="ck_events_price_non_negative"),
        CheckConstraint(
            "seating_mode IN ('general', 'assigned')",
            name="ck_events_seating_mode",
        ),
        Index("ix_events_status_starts_at", "status", "starts_at"),
        Index("ix_events_category", "category"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organiser_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    venue: Mapped[str] = mapped_column(String(255), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    category: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Community", server_default="Community"
    )
    seating_mode: Mapped[str] = mapped_column(
        String(24), nullable=False, default="general", server_default="general"
    )
    layout_rows: Mapped[int | None] = mapped_column(Integer, nullable=True)
    layout_cols: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[EventStatus] = mapped_column(
        Enum(
            EventStatus,
            name="event_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=EventStatus.PUBLISHED,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    organiser = relationship("User", back_populates="organised_events")
    holds = relationship("SeatHold", back_populates="event")
    bookings = relationship("Booking", back_populates="event")
    seats = relationship("EventSeat", back_populates="event")
    seat_allocations = relationship("SeatAllocation", back_populates="event")
    waitlist_entries = relationship("WaitlistEntry", back_populates="event")
    group_bookings = relationship("GroupBooking", back_populates="event")

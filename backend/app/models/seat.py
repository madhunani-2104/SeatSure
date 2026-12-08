import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class SeatAllocationStatus(str, enum.Enum):
    HELD = "held"
    BOOKED = "booked"
    RELEASED = "released"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class EventSeat(Base):
    """Physical/logical seat slot belonging to an assigned-seating event."""

    __tablename__ = "event_seats"
    __table_args__ = (
        CheckConstraint("row_index >= 0", name="ck_event_seats_row_index_non_negative"),
        CheckConstraint("seat_number > 0", name="ck_event_seats_seat_number_positive"),
        UniqueConstraint("event_id", "seat_label", name="uq_event_seats_event_label"),
        UniqueConstraint(
            "event_id",
            "row_index",
            "seat_number",
            name="uq_event_seats_event_coords",
        ),
        Index("ix_event_seats_event_row_num", "event_id", "row_index", "seat_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
    )
    section: Mapped[str] = mapped_column(
        String(40), nullable=False, default="Main", server_default="Main"
    )
    row_label: Mapped[str] = mapped_column(String(8), nullable=False)
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    seat_number: Mapped[int] = mapped_column(Integer, nullable=False)
    seat_label: Mapped[str] = mapped_column(String(24), nullable=False)
    quality_score: Mapped[float] = mapped_column(
        Float, nullable=False, default=50.0, server_default="50"
    )
    is_disabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    event = relationship("Event", back_populates="seats")
    allocations = relationship(
        "SeatAllocation", back_populates="seat", cascade="all, delete-orphan"
    )


class SeatAllocation(Base):
    """Reservation lifecycle record linking a hold/booking to a specific EventSeat."""

    __tablename__ = "seat_allocations"
    __table_args__ = (
        Index(
            "uq_seat_allocations_active_seat",
            "seat_id",
            unique=True,
            postgresql_where=text("status IN ('held', 'booked')"),
            sqlite_where=text("status IN ('held', 'booked')"),
        ),
        Index("ix_seat_allocations_event_status", "event_id", "status"),
        Index("ix_seat_allocations_hold_id", "hold_id"),
        Index("ix_seat_allocations_booking_id", "booking_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
    )
    seat_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("event_seats.id", ondelete="CASCADE"),
        nullable=False,
    )
    hold_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seat_holds.id", ondelete="CASCADE"),
        nullable=False,
    )
    booking_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bookings.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[SeatAllocationStatus] = mapped_column(
        Enum(
            SeatAllocationStatus,
            name="seat_allocation_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=SeatAllocationStatus.HELD,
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

    event = relationship("Event", back_populates="seat_allocations")
    seat = relationship("EventSeat", back_populates="allocations")
    hold = relationship("SeatHold", back_populates="seat_allocations")
    booking = relationship("Booking", back_populates="seat_allocations")

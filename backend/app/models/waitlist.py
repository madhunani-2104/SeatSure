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
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class WaitlistStatus(str, enum.Enum):
    WAITING = "waiting"
    OFFERED = "offered"
    ACCEPTED = "accepted"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class WaitlistEntry(Base):
    """FairQueue waiting list entry with strict FIFO promotion and timed offer lifecycle."""

    __tablename__ = "waitlist_entries"
    __table_args__ = (
        CheckConstraint(
            "seat_count > 0 AND seat_count <= 50",
            name="ck_waitlist_entries_seat_count_range",
        ),
        Index(
            "uq_waitlist_active_user_event",
            "event_id",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('waiting', 'offered')"),
            sqlite_where=text("status IN ('waiting', 'offered')"),
        ),
        Index(
            "ix_waitlist_event_status_created",
            "event_id",
            "status",
            "created_at",
        ),
        Index(
            "ix_waitlist_user_status_created",
            "user_id",
            "status",
            "created_at",
        ),
        Index(
            "ix_waitlist_offered_expires",
            "status",
            "offer_expires_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    seat_count: Mapped[int] = mapped_column(Integer, nullable=False)
    preferred_section: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[WaitlistStatus] = mapped_column(
        Enum(
            WaitlistStatus,
            name="waitlist_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=WaitlistStatus.WAITING,
    )
    offered_hold_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seat_holds.id", ondelete="SET NULL"),
        nullable=True,
    )
    offer_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    promoted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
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

    event = relationship("Event", back_populates="waitlist_entries")
    user = relationship("User", back_populates="waitlist_entries")
    offered_hold = relationship("SeatHold")

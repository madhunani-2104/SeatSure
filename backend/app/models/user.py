import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class UserRole(str, enum.Enum):
    ATTENDEE = "attendee"
    ORGANISER = "organiser"


class User(Base):
    """Registered platform user (attendee or event organiser)."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=UserRole.ATTENDEE,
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

    organised_events = relationship(
        "Event", back_populates="organiser", cascade="save-update, merge"
    )
    holds = relationship("SeatHold", back_populates="user")
    bookings = relationship("Booking", back_populates="user")
    idempotency_records = relationship("IdempotencyRecord", back_populates="user")
    waitlist_entries = relationship("WaitlistEntry", back_populates="user")
    created_groups = relationship("GroupBooking", back_populates="creator")
    group_memberships = relationship("GroupMember", back_populates="user")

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
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class GroupBookingStatus(str, enum.Enum):
    OPEN = "open"
    COMPLETED = "completed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class GroupMemberStatus(str, enum.Enum):
    INVITED = "invited"
    JOINED = "joined"
    CLAIMED = "claimed"
    CONFIRMED = "confirmed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class GroupBooking(Base):
    """Collaborative group reservation workspace with unguessable invitation token."""

    __tablename__ = "group_bookings"
    __table_args__ = (
        CheckConstraint(
            "target_size >= 2 AND target_size <= 20",
            name="ck_group_bookings_target_size_range",
        ),
        UniqueConstraint("invite_token", name="uq_group_bookings_invite_token"),
        Index("ix_group_bookings_event_status_expires", "event_id", "status", "expires_at"),
        Index("ix_group_bookings_creator_created", "creator_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
    )
    creator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    target_size: Mapped[int] = mapped_column(Integer, nullable=False)
    invite_token: Mapped[str] = mapped_column(String(96), nullable=False)
    status: Mapped[GroupBookingStatus] = mapped_column(
        Enum(
            GroupBookingStatus,
            name="group_booking_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=GroupBookingStatus.OPEN,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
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

    event = relationship("Event", back_populates="group_bookings")
    creator = relationship("User", back_populates="created_groups")
    members = relationship(
        "GroupMember",
        back_populates="group",
        order_by="GroupMember.created_at.asc()",
    )


class GroupMember(Base):
    """Individual participant or invitee inside a GroupBooking."""

    __tablename__ = "group_members"
    __table_args__ = (
        Index("ix_group_members_group_status", "group_id", "status"),
        Index("ix_group_members_user_status", "user_id", "status"),
        Index("ix_group_members_hold", "hold_id"),
        Index("ix_group_members_booking", "booking_id"),
        Index(
            "uq_group_member_active_user",
            "group_id",
            "user_id",
            unique=True,
            postgresql_where=text(
                "user_id IS NOT NULL AND status IN ('invited', 'joined', 'claimed', 'confirmed')"
            ),
        ),
        Index(
            "uq_group_member_active_email",
            "group_id",
            "invited_email",
            unique=True,
            postgresql_where=text(
                "invited_email IS NOT NULL AND status IN ('invited', 'joined', 'claimed', 'confirmed')"
            ),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_bookings.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
    )
    invited_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[GroupMemberStatus] = mapped_column(
        Enum(
            GroupMemberStatus,
            name="group_member_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=GroupMemberStatus.JOINED,
    )
    hold_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seat_holds.id", ondelete="SET NULL"),
        nullable=True,
    )
    booking_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bookings.id", ondelete="SET NULL"),
        nullable=True,
    )
    joined_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    claimed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(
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

    group = relationship("GroupBooking", back_populates="members")
    user = relationship("User", back_populates="group_memberships")
    hold = relationship("SeatHold")
    booking = relationship("Booking")

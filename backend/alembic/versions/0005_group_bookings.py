"""Phase 4: Add collaborative GroupBooking and GroupMember tables.

Revision ID: 0005_group_bookings
Revises: 0004_fairqueue_waitlist
Create Date: 2026-12-07 22:06:00+05:30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0005_group_bookings"
down_revision: Union[str, None] = "0004_fairqueue_waitlist"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

group_booking_status_enum = postgresql.ENUM(
    "open",
    "completed",
    "expired",
    "cancelled",
    name="group_booking_status",
    create_type=False,
)

group_member_status_enum = postgresql.ENUM(
    "invited",
    "joined",
    "claimed",
    "confirmed",
    "expired",
    "cancelled",
    name="group_member_status",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM(
        "open",
        "completed",
        "expired",
        "cancelled",
        name="group_booking_status",
    ).create(bind, checkfirst=True)
    postgresql.ENUM(
        "invited",
        "joined",
        "claimed",
        "confirmed",
        "expired",
        "cancelled",
        name="group_member_status",
    ).create(bind, checkfirst=True)

    op.create_table(
        "group_bookings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "creator_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("target_size", sa.Integer(), nullable=False),
        sa.Column("invite_token", sa.String(length=96), nullable=False),
        sa.Column(
            "status",
            group_booking_status_enum,
            nullable=False,
            server_default="open",
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "target_size >= 2 AND target_size <= 20",
            name="ck_group_bookings_target_size_range",
        ),
        sa.UniqueConstraint("invite_token", name="uq_group_bookings_invite_token"),
    )
    op.create_index(
        "ix_group_bookings_event_status_expires",
        "group_bookings",
        ["event_id", "status", "expires_at"],
    )
    op.create_index(
        "ix_group_bookings_creator_created",
        "group_bookings",
        ["creator_id", "created_at"],
    )

    op.create_table(
        "group_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "group_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("group_bookings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("invited_email", sa.String(length=255), nullable=True),
        sa.Column(
            "status",
            group_member_status_enum,
            nullable=False,
            server_default="joined",
        ),
        sa.Column(
            "hold_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("seat_holds.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "booking_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("bookings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_group_members_group_status",
        "group_members",
        ["group_id", "status"],
    )
    op.create_index(
        "ix_group_members_user_status",
        "group_members",
        ["user_id", "status"],
    )
    op.create_index("ix_group_members_hold", "group_members", ["hold_id"])
    op.create_index("ix_group_members_booking", "group_members", ["booking_id"])
    op.create_index(
        "uq_group_member_active_user",
        "group_members",
        ["group_id", "user_id"],
        unique=True,
        postgresql_where=sa.text(
            "user_id IS NOT NULL AND status IN ('invited', 'joined', 'claimed', 'confirmed')"
        ),
    )
    op.create_index(
        "uq_group_member_active_email",
        "group_members",
        ["group_id", "invited_email"],
        unique=True,
        postgresql_where=sa.text(
            "invited_email IS NOT NULL AND status IN ('invited', 'joined', 'claimed', 'confirmed')"
        ),
    )


def downgrade() -> None:
    op.drop_index("uq_group_member_active_email", table_name="group_members")
    op.drop_index("uq_group_member_active_user", table_name="group_members")
    op.drop_index("ix_group_members_booking", table_name="group_members")
    op.drop_index("ix_group_members_hold", table_name="group_members")
    op.drop_index("ix_group_members_user_status", table_name="group_members")
    op.drop_index("ix_group_members_group_status", table_name="group_members")
    op.drop_table("group_members")

    op.drop_index("ix_group_bookings_creator_created", table_name="group_bookings")
    op.drop_index("ix_group_bookings_event_status_expires", table_name="group_bookings")
    op.drop_table("group_bookings")

    postgresql.ENUM(
        "invited",
        "joined",
        "claimed",
        "confirmed",
        "expired",
        "cancelled",
        name="group_member_status",
    ).drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(
        "open",
        "completed",
        "expired",
        "cancelled",
        name="group_booking_status",
    ).drop(op.get_bind(), checkfirst=True)

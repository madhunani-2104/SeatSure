"""Phase 3: Add FairQueue waitlist_entries table and waitlist_status enum.

Revision ID: 0004_fairqueue_waitlist
Revises: 0003_smart_seat_maps
Create Date: 2026-12-07 21:45:00+05:30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004_fairqueue_waitlist"
down_revision: Union[str, None] = "0003_smart_seat_maps"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

waitlist_status_enum = postgresql.ENUM(
    "waiting",
    "offered",
    "accepted",
    "expired",
    "cancelled",
    name="waitlist_status",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM(
        "waiting",
        "offered",
        "accepted",
        "expired",
        "cancelled",
        name="waitlist_status",
    ).create(bind, checkfirst=True)

    op.create_table(
        "waitlist_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("seat_count", sa.Integer(), nullable=False),
        sa.Column("preferred_section", sa.String(length=40), nullable=True),
        sa.Column(
            "status",
            waitlist_status_enum,
            nullable=False,
            server_default="waiting",
        ),
        sa.Column(
            "offered_hold_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("seat_holds.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("offer_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("promoted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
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
            "seat_count > 0 AND seat_count <= 50",
            name="ck_waitlist_entries_seat_count_range",
        ),
    )
    op.create_index(
        "uq_waitlist_active_user_event",
        "waitlist_entries",
        ["event_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('waiting', 'offered')"),
    )
    op.create_index(
        "ix_waitlist_event_status_created",
        "waitlist_entries",
        ["event_id", "status", "created_at"],
    )
    op.create_index(
        "ix_waitlist_user_status_created",
        "waitlist_entries",
        ["user_id", "status", "created_at"],
    )
    op.create_index(
        "ix_waitlist_offered_expires",
        "waitlist_entries",
        ["status", "offer_expires_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_waitlist_offered_expires", table_name="waitlist_entries")
    op.drop_index("ix_waitlist_user_status_created", table_name="waitlist_entries")
    op.drop_index("ix_waitlist_event_status_created", table_name="waitlist_entries")
    op.drop_index("uq_waitlist_active_user_event", table_name="waitlist_entries")
    op.drop_table("waitlist_entries")

    postgresql.ENUM(
        "waiting",
        "offered",
        "accepted",
        "expired",
        "cancelled",
        name="waitlist_status",
    ).drop(op.get_bind(), checkfirst=True)

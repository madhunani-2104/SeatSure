"""Phase 2: Add event layout columns, event_seats, and seat_allocations with partial unique active seat index.

Revision ID: 0003_smart_seat_maps
Revises: 0002_foundation_schema
Create Date: 2026-12-07 21:20:00+05:30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_smart_seat_maps"
down_revision: Union[str, None] = "0002_foundation_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

seat_allocation_status_enum = postgresql.ENUM(
    "held",
    "booked",
    "released",
    "expired",
    "cancelled",
    name="seat_allocation_status",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM(
        "held",
        "booked",
        "released",
        "expired",
        "cancelled",
        name="seat_allocation_status",
    ).create(bind, checkfirst=True)

    op.add_column("events", sa.Column("layout_rows", sa.Integer(), nullable=True))
    op.add_column("events", sa.Column("layout_cols", sa.Integer(), nullable=True))

    op.create_table(
        "event_seats",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "section",
            sa.String(length=40),
            nullable=False,
            server_default="Main",
        ),
        sa.Column("row_label", sa.String(length=8), nullable=False),
        sa.Column("row_index", sa.Integer(), nullable=False),
        sa.Column("seat_number", sa.Integer(), nullable=False),
        sa.Column("seat_label", sa.String(length=24), nullable=False),
        sa.Column(
            "quality_score", sa.Float(), nullable=False, server_default="50"
        ),
        sa.Column(
            "is_disabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "row_index >= 0", name="ck_event_seats_row_index_non_negative"
        ),
        sa.CheckConstraint(
            "seat_number > 0", name="ck_event_seats_seat_number_positive"
        ),
        sa.UniqueConstraint("event_id", "seat_label", name="uq_event_seats_event_label"),
        sa.UniqueConstraint(
            "event_id", "row_index", "seat_number", name="uq_event_seats_event_coords"
        ),
    )
    op.create_index(
        "ix_event_seats_event_row_num",
        "event_seats",
        ["event_id", "row_index", "seat_number"],
    )

    op.create_table(
        "seat_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "seat_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("event_seats.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "hold_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("seat_holds.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "booking_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("bookings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "status",
            seat_allocation_status_enum,
            nullable=False,
            server_default="held",
        ),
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
        "uq_seat_allocations_active_seat",
        "seat_allocations",
        ["seat_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('held', 'booked')"),
    )
    op.create_index(
        "ix_seat_allocations_event_status",
        "seat_allocations",
        ["event_id", "status"],
    )
    op.create_index("ix_seat_allocations_hold_id", "seat_allocations", ["hold_id"])
    op.create_index("ix_seat_allocations_booking_id", "seat_allocations", ["booking_id"])


def downgrade() -> None:
    op.drop_index("ix_seat_allocations_booking_id", table_name="seat_allocations")
    op.drop_index("ix_seat_allocations_hold_id", table_name="seat_allocations")
    op.drop_index("ix_seat_allocations_event_status", table_name="seat_allocations")
    op.drop_index("uq_seat_allocations_active_seat", table_name="seat_allocations")
    op.drop_table("seat_allocations")

    op.drop_index("ix_event_seats_event_row_num", table_name="event_seats")
    op.drop_table("event_seats")

    op.drop_column("events", "layout_cols")
    op.drop_column("events", "layout_rows")

    postgresql.ENUM(
        "held",
        "booked",
        "released",
        "expired",
        "cancelled",
        name="seat_allocation_status",
    ).drop(op.get_bind(), checkfirst=True)

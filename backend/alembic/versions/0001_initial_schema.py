"""Initial SeatSure schema with users, events, seat_holds, bookings, and idempotency_records.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-04 21:20:00+05:30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


user_role_enum = postgresql.ENUM("attendee", "organiser", name="user_role", create_type=False)
event_status_enum = postgresql.ENUM("published", "cancelled", name="event_status", create_type=False)
hold_status_enum = postgresql.ENUM(
    "active", "confirmed", "released", "expired", name="hold_status", create_type=False
)
booking_status_enum = postgresql.ENUM(
    "confirmed", "cancelled", name="booking_status", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM("attendee", "organiser", name="user_role").create(bind, checkfirst=True)
    postgresql.ENUM("published", "cancelled", name="event_status").create(bind, checkfirst=True)
    postgresql.ENUM(
        "active", "confirmed", "released", "expired", name="hold_status"
    ).create(bind, checkfirst=True)
    postgresql.ENUM("confirmed", "cancelled", name="booking_status").create(
        bind, checkfirst=True
    )

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", user_role_enum, nullable=False, server_default="attendee"),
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
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organiser_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("venue", sa.String(length=255), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("price_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", event_status_enum, nullable=False, server_default="published"),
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
        sa.CheckConstraint("capacity > 0", name="ck_events_capacity_positive"),
        sa.CheckConstraint("price_cents >= 0", name="ck_events_price_non_negative"),
    )
    op.create_index("ix_events_organiser_id", "events", ["organiser_id"])
    op.create_index("ix_events_starts_at", "events", ["starts_at"])
    op.create_index("ix_events_status_starts_at", "events", ["status", "starts_at"])

    op.create_table(
        "seat_holds",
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
        sa.Column("status", hold_status_enum, nullable=False, server_default="active"),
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
        sa.CheckConstraint("seat_count > 0", name="ck_seat_holds_seat_count_positive"),
    )
    op.create_index(
        "ix_seat_holds_event_status_expires",
        "seat_holds",
        ["event_id", "status", "expires_at"],
    )
    op.create_index(
        "ix_seat_holds_user_status_created",
        "seat_holds",
        ["user_id", "status", "created_at"],
    )

    op.create_table(
        "bookings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("events.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "hold_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("seat_holds.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("seat_count", sa.Integer(), nullable=False),
        sa.Column("status", booking_status_enum, nullable=False, server_default="confirmed"),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("seat_count > 0", name="ck_bookings_seat_count_positive"),
        sa.UniqueConstraint("hold_id", name="uq_bookings_hold_id"),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name="uq_bookings_user_idempotency"
        ),
    )
    op.create_index("ix_bookings_event_status", "bookings", ["event_id", "status"])
    op.create_index("ix_bookings_user_created", "bookings", ["user_id", "created_at"])

    op.create_table(
        "idempotency_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "booking_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("bookings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("response_status", sa.Integer(), nullable=False, server_default="201"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name="uq_idempotency_records_user_key"
        ),
    )
    op.create_index(
        "ix_idempotency_records_booking_id", "idempotency_records", ["booking_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_idempotency_records_booking_id", table_name="idempotency_records")
    op.drop_table("idempotency_records")

    op.drop_index("ix_bookings_user_created", table_name="bookings")
    op.drop_index("ix_bookings_event_status", table_name="bookings")
    op.drop_table("bookings")

    op.drop_index("ix_seat_holds_user_status_created", table_name="seat_holds")
    op.drop_index("ix_seat_holds_event_status_expires", table_name="seat_holds")
    op.drop_table("seat_holds")

    op.drop_index("ix_events_status_starts_at", table_name="events")
    op.drop_index("ix_events_starts_at", table_name="events")
    op.drop_index("ix_events_organiser_id", table_name="events")
    op.drop_table("events")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")

    bind = op.get_bind()
    postgresql.ENUM("confirmed", "cancelled", name="booking_status").drop(
        bind, checkfirst=True
    )
    postgresql.ENUM(
        "active", "confirmed", "released", "expired", name="hold_status"
    ).drop(bind, checkfirst=True)
    postgresql.ENUM("published", "cancelled", name="event_status").drop(
        bind, checkfirst=True
    )
    postgresql.ENUM("attendee", "organiser", name="user_role").drop(
        bind, checkfirst=True
    )

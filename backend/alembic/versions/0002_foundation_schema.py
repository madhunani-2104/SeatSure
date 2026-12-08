"""Phase 1 foundation: persist event category/seating_mode and generalize idempotency_records.

Revision ID: 0002_foundation_schema
Revises: 0001_initial_schema
Create Date: 2026-12-07 21:10:00+05:30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from app.services.categories import infer_event_category

revision: str = "0002_foundation_schema"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "events",
        sa.Column(
            "category",
            sa.String(length=64),
            nullable=False,
            server_default="Community",
        ),
    )
    op.add_column(
        "events",
        sa.Column(
            "seating_mode",
            sa.String(length=24),
            nullable=False,
            server_default="general",
        ),
    )
    op.create_check_constraint(
        "ck_events_seating_mode",
        "events",
        "seating_mode IN ('general', 'assigned')",
    )
    op.create_index("ix_events_category", "events", ["category"])

    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, title, description, venue, category FROM events")
    ).fetchall()
    for row in rows:
        if row.category == "Community":
            inferred = infer_event_category(
                row.title or "", row.description or "", row.venue or ""
            )
            if inferred != "Community":
                bind.execute(
                    sa.text("UPDATE events SET category = :category WHERE id = :id"),
                    {"category": inferred, "id": row.id},
                )

    op.add_column(
        "idempotency_records",
        sa.Column("resource_type", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "idempotency_records",
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.alter_column(
        "idempotency_records",
        "booking_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )
    op.execute(
        "UPDATE idempotency_records "
        "SET resource_type = 'booking', resource_id = booking_id "
        "WHERE booking_id IS NOT NULL AND resource_type IS NULL"
    )


def downgrade() -> None:
    op.execute("DELETE FROM idempotency_records WHERE booking_id IS NULL")
    op.alter_column(
        "idempotency_records",
        "booking_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )
    op.drop_column("idempotency_records", "resource_id")
    op.drop_column("idempotency_records", "resource_type")

    op.drop_index("ix_events_category", table_name="events")
    op.drop_constraint("ck_events_seating_mode", "events", type_="check")
    op.drop_column("events", "seating_mode")
    op.drop_column("events", "category")

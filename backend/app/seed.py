"""Idempotent PostgreSQL demo dataset seeder for SeatSure.

Usage (from backend/):
    .venv/Scripts/python.exe -m app.seed

Non-destructive: never drops, truncates, or overwrites existing user or event data.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.booking import Booking, BookingStatus
from app.models.event import Event, EventStatus
from app.models.hold import HoldStatus, SeatHold
from app.models.idempotency import IdempotencyRecord
from app.models.seat import EventSeat, SeatAllocation, SeatAllocationStatus
from app.models.user import User, UserRole
from app.services.categories import normalize_category
from app.services.inventory import compute_confirm_request_hash
from app.services.seat_intelligence import ensure_event_seats_generated

DEFAULT_DEMO_PASSWORD = "SeatSureDemo!2026"
BLOCKED_DEMO_PASSWORDS = {DEFAULT_DEMO_PASSWORD, "password", "Password123"}


def validate_demo_password(password: str) -> str:
    """Reject missing, default, weak, or public demo passwords."""
    if not password or password in BLOCKED_DEMO_PASSWORDS:
        raise RuntimeError("A strong non-default SEATSURE_DEMO_PASSWORD is required")
    if len(password) < 16:
        raise RuntimeError("SEATSURE_DEMO_PASSWORD must contain at least 16 characters")
    if not any(character.islower() for character in password):
        raise RuntimeError("SEATSURE_DEMO_PASSWORD must contain a lowercase character")
    if not any(character.isupper() for character in password):
        raise RuntimeError("SEATSURE_DEMO_PASSWORD must contain an uppercase character")
    if not any(character.isdigit() for character in password):
        raise RuntimeError("SEATSURE_DEMO_PASSWORD must contain a digit")
    if not any(not character.isalnum() for character in password):
        raise RuntimeError("SEATSURE_DEMO_PASSWORD must contain a symbol")
    return password


@dataclass(frozen=True)
class SeedEventSpec:
    title: str
    description: str
    venue: str
    days_offset: int
    hour_utc: int
    capacity: int
    price_cents: int
    category: str | None = None
    seating_mode: str = "general"
    layout_rows: int | None = None
    layout_cols: int | None = None


DEMO_EVENTS: tuple[SeedEventSpec, ...] = (
    SeedEventSpec(
        title="Next-Gen AI & Distributed Systems Summit",
        description=(
            "Deep-dive architecture keynotes covering real-time inference pipelines, "
            "PostgreSQL concurrency patterns, and fault-tolerant microservices."
        ),
        venue="HICC Novotel, Hall A, Hyderabad",
        days_offset=10,
        hour_utc=10,
        capacity=120,
        price_cents=4900,
        category="Technology",
        seating_mode="assigned",
        layout_rows=10,
        layout_cols=12,
    ),
    SeedEventSpec(
        title="Global FinTech & Cloud Architecture Expo 2026",
        description=(
            "Annual industry conference bringing together cloud architects, payment "
            "platform engineers, and regulatory leaders for live panels and demos."
        ),
        venue="Jio World Convention Centre, Mumbai",
        days_offset=18,
        hour_utc=9,
        capacity=180,
        price_cents=7500,
    ),
    SeedEventSpec(
        title="Hands-On PostgreSQL Concurrency & FastAPI Lab",
        description=(
            "Interactive engineering workshop building row-locked inventory systems "
            "with SELECT FOR UPDATE, Alembic migrations, and idempotent APIs."
        ),
        venue="Snovasys Innovation Studio, Bengaluru",
        days_offset=6,
        hour_utc=11,
        capacity=40,
        price_cents=2900,
        category="Workshop",
        seating_mode="assigned",
        layout_rows=5,
        layout_cols=8,
    ),
    SeedEventSpec(
        title="Synthwave Under the Stars: Live Electronic Concert",
        description=(
            "An open-air evening of live analog synthesizers, immersive projection "
            "mapping, and curated indie electronic performances."
        ),
        venue="Jayamahal Palace Grounds, Bengaluru",
        days_offset=14,
        hour_utc=14,
        capacity=250,
        price_cents=3500,
    ),
    SeedEventSpec(
        title="Founders & Product Leaders Roundtable 2026",
        description=(
            "Executive business forum focused on B2B SaaS growth, unit economics, "
            "and scaling high-trust product engineering teams."
        ),
        venue="T-Hub 2.0 Auditorium, Hyderabad",
        days_offset=22,
        hour_utc=10,
        capacity=65,
        price_cents=4500,
    ),
    SeedEventSpec(
        title="Open Source Builders Meetup & Lightning Talks",
        description=(
            "Community-driven evening of 10-minute developer demos, networking, "
            "and open-source maintainer Q&A."
        ),
        venue="Indiranagar Social Hub, Bengaluru",
        days_offset=4,
        hour_utc=13,
        capacity=80,
        price_cents=0,
        category="Community",
        seating_mode="assigned",
        layout_rows=8,
        layout_cols=10,
    ),
    SeedEventSpec(
        title="Kubernetes Zero-Downtime Production Bootcamp",
        description=(
            "High-intensity technical bootcamp on blue-green deployments, "
            "observability, and automated failover in production clusters."
        ),
        venue="CyberTowers Tech Theatre, Hyderabad",
        days_offset=8,
        hour_utc=9,
        capacity=25,
        price_cents=5900,
    ),
    SeedEventSpec(
        title="Applied TypeScript & Design Systems Workshop",
        description=(
            "Practical frontend workshop covering strict TypeScript patterns, "
            "accessible UI primitives, and responsive Tailwind CSS design tokens."
        ),
        venue="Koramangala Loft, Bengaluru",
        days_offset=-5,
        hour_utc=11,
        capacity=50,
        price_cents=1900,
    ),
)


def _get_or_create_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    role: UserRole,
    password: str,
) -> tuple[User, bool]:
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        return existing, False

    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        role=role,
    )
    db.add(user)
    db.flush()
    return user, True


def _get_or_create_event(
    db: Session,
    *,
    organiser: User,
    spec: SeedEventSpec,
    anchor_utc: datetime,
) -> tuple[Event, bool]:
    resolved_category = normalize_category(
        spec.category,
        title=spec.title,
        description=spec.description,
        venue=spec.venue,
    )
    existing = db.scalar(
        select(Event).where(
            Event.organiser_id == organiser.id,
            Event.title == spec.title,
        )
    )
    if existing is not None:
        if existing.category == "Community" and resolved_category != "Community":
            existing.category = resolved_category
        if spec.seating_mode == "assigned" and existing.seating_mode != "assigned":
            existing.seating_mode = "assigned"
            existing.layout_rows = spec.layout_rows
            existing.layout_cols = spec.layout_cols
        db.flush()
        return existing, False

    starts_at = (anchor_utc + timedelta(days=spec.days_offset)).replace(
        hour=spec.hour_utc, minute=0, second=0, microsecond=0
    )
    event = Event(
        organiser_id=organiser.id,
        title=spec.title,
        description=spec.description,
        venue=spec.venue,
        starts_at=starts_at,
        capacity=spec.capacity,
        price_cents=spec.price_cents,
        category=resolved_category,
        seating_mode=spec.seating_mode,
        layout_rows=spec.layout_rows,
        layout_cols=spec.layout_cols,
        status=EventStatus.PUBLISHED,
    )
    db.add(event)
    db.flush()
    return event, True


def _seed_booking_if_absent(
    db: Session,
    *,
    user: User,
    event: Event,
    seat_count: int,
    idempotency_key: str,
    status: BookingStatus = BookingStatus.CONFIRMED,
    created_days_ago: int = 1,
) -> bool:
    existing_idem = db.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.user_id == user.id,
            IdempotencyRecord.idempotency_key == idempotency_key,
        )
    )
    if existing_idem is not None:
        return False

    confirmed_sum = int(
        db.scalar(
            select(func.coalesce(func.sum(Booking.seat_count), 0)).where(
                Booking.event_id == event.id,
                Booking.status == BookingStatus.CONFIRMED,
            )
        )
        or 0
    )
    if status == BookingStatus.CONFIRMED and confirmed_sum + seat_count > event.capacity:
        return False

    now = datetime.now(timezone.utc)
    created_at = now - timedelta(days=created_days_ago)

    hold = SeatHold(
        event_id=event.id,
        user_id=user.id,
        seat_count=seat_count,
        status=HoldStatus.CONFIRMED,
        expires_at=created_at + timedelta(minutes=2),
        created_at=created_at,
        updated_at=created_at,
    )
    db.add(hold)
    db.flush()

    booking = Booking(
        event_id=event.id,
        user_id=user.id,
        hold_id=hold.id,
        seat_count=seat_count,
        status=status,
        idempotency_key=idempotency_key,
        created_at=created_at,
        cancelled_at=(created_at + timedelta(hours=2))
        if status == BookingStatus.CANCELLED
        else None,
        updated_at=created_at,
    )
    db.add(booking)
    db.flush()

    idem = IdempotencyRecord(
        user_id=user.id,
        idempotency_key=idempotency_key,
        operation="confirm_hold",
        request_hash=compute_confirm_request_hash(user.id, hold.id),
        booking_id=booking.id,
        resource_type="booking",
        resource_id=booking.id,
        response_status=201,
        created_at=created_at,
    )
    db.add(idem)
    db.flush()
    return True


def _seed_expired_hold_if_absent(
    db: Session,
    *,
    user: User,
    event: Event,
    seat_count: int,
) -> bool:
    existing = db.scalar(
        select(SeatHold).where(
            SeatHold.user_id == user.id,
            SeatHold.event_id == event.id,
            SeatHold.status == HoldStatus.EXPIRED,
        )
    )
    if existing is not None:
        return False

    past = datetime.now(timezone.utc) - timedelta(hours=6)
    hold = SeatHold(
        event_id=event.id,
        user_id=user.id,
        seat_count=seat_count,
        status=HoldStatus.EXPIRED,
        expires_at=past + timedelta(minutes=2),
        created_at=past,
        updated_at=past + timedelta(minutes=2),
    )
    db.add(hold)
    db.flush()
    return True


def seed_demo_data(
    db: Session,
    *,
    demo_password: str | None = None,
) -> dict[str, int]:
    """Idempotently populate demo accounts, 8 events, and sample booking history."""
    resolved_password = validate_demo_password(
        demo_password
        or os.getenv("SEATSURE_DEMO_PASSWORD", "")
    )
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        # Serialize concurrent container/worker startups so seeding never races.
        db.execute(text("SELECT pg_advisory_xact_lock(74839201)"))

    anchor_utc = datetime.now(timezone.utc)

    users_created = 0
    events_created = 0
    bookings_created = 0
    holds_created = 0

    organiser, created_org = _get_or_create_user(
        db,
        email="demo.organiser@seatsure.dev",
        full_name="Aarav Mehta (Demo Organiser)",
        role=UserRole.ORGANISER,
        password=resolved_password,
    )
    users_created += int(created_org)

    attendee, created_att = _get_or_create_user(
        db,
        email="demo.attendee@seatsure.dev",
        full_name="Diya Nair (Demo Attendee)",
        role=UserRole.ATTENDEE,
        password=resolved_password,
    )
    users_created += int(created_att)

    guest, created_guest = _get_or_create_user(
        db,
        email="demo.guest@seatsure.dev",
        full_name="Rohan Kapoor (Demo Attendee)",
        role=UserRole.ATTENDEE,
        password=resolved_password,
    )
    users_created += int(created_guest)

    events_by_title: dict[str, Event] = {}
    for spec in DEMO_EVENTS:
        ev, created_ev = _get_or_create_event(
            db, organiser=organiser, spec=spec, anchor_utc=anchor_utc
        )
        events_by_title[spec.title] = ev
        events_created += int(created_ev)
        if ev.seating_mode == "assigned":
            ensure_event_seats_generated(
                db,
                ev,
                layout_rows=spec.layout_rows,
                layout_cols=spec.layout_cols,
            )

    demo_bookings = [
        # Primary demo attendee history (upcoming, past, and cancelled)
        (
            attendee,
            "Next-Gen AI & Distributed Systems Summit",
            2,
            "demo-seed-att-ai-summit",
            BookingStatus.CONFIRMED,
            2,
        ),
        (
            attendee,
            "Hands-On PostgreSQL Concurrency & FastAPI Lab",
            1,
            "demo-seed-att-pg-lab",
            BookingStatus.CONFIRMED,
            1,
        ),
        (
            attendee,
            "Synthwave Under the Stars: Live Electronic Concert",
            3,
            "demo-seed-att-synthwave",
            BookingStatus.CONFIRMED,
            3,
        ),
        (
            attendee,
            "Applied TypeScript & Design Systems Workshop",
            2,
            "demo-seed-att-past-ts",
            BookingStatus.CONFIRMED,
            7,
        ),
        (
            attendee,
            "Founders & Product Leaders Roundtable 2026",
            1,
            "demo-seed-att-cancelled-founders",
            BookingStatus.CANCELLED,
            2,
        ),
        # Secondary guest bookings for realistic organiser occupancy & charts
        (
            guest,
            "Next-Gen AI & Distributed Systems Summit",
            34,
            "demo-seed-guest-ai-summit",
            BookingStatus.CONFIRMED,
            4,
        ),
        (
            guest,
            "Global FinTech & Cloud Architecture Expo 2026",
            48,
            "demo-seed-guest-fintech",
            BookingStatus.CONFIRMED,
            3,
        ),
        (
            guest,
            "Hands-On PostgreSQL Concurrency & FastAPI Lab",
            17,
            "demo-seed-guest-pg-lab",
            BookingStatus.CONFIRMED,
            2,
        ),
        (
            guest,
            "Synthwave Under the Stars: Live Electronic Concert",
            62,
            "demo-seed-guest-synthwave",
            BookingStatus.CONFIRMED,
            5,
        ),
        (
            guest,
            "Founders & Product Leaders Roundtable 2026",
            24,
            "demo-seed-guest-founders",
            BookingStatus.CONFIRMED,
            2,
        ),
        (
            guest,
            "Open Source Builders Meetup & Lightning Talks",
            31,
            "demo-seed-guest-oss",
            BookingStatus.CONFIRMED,
            1,
        ),
        (
            guest,
            "Kubernetes Zero-Downtime Production Bootcamp",
            21,
            "demo-seed-guest-k8s",
            BookingStatus.CONFIRMED,
            2,
        ),
        (
            guest,
            "Applied TypeScript & Design Systems Workshop",
            18,
            "demo-seed-guest-ts-past",
            BookingStatus.CONFIRMED,
            8,
        ),
    ]

    for user_obj, title, seats, key, b_status, days_ago in demo_bookings:
        ev = events_by_title[title]
        if _seed_booking_if_absent(
            db,
            user=user_obj,
            event=ev,
            seat_count=seats,
            idempotency_key=key,
            status=b_status,
            created_days_ago=days_ago,
        ):
            bookings_created += 1

    if _seed_expired_hold_if_absent(
        db,
        user=attendee,
        event=events_by_title["Open Source Builders Meetup & Lightning Talks"],
        seat_count=2,
    ):
        holds_created += 1

    # Idempotently attach physical seats to demo-seed bookings on assigned-seating demo events.
    for spec in DEMO_EVENTS:
        if spec.seating_mode != "assigned":
            continue
        ev = events_by_title[spec.title]
        seats_list = list(
            db.scalars(
                select(EventSeat)
                .where(EventSeat.event_id == ev.id, EventSeat.is_disabled.is_(False))
                .order_by(EventSeat.quality_score.desc(), EventSeat.row_index.asc(), EventSeat.seat_number.asc())
            ).all()
        )
        already_taken = set(
            db.scalars(
                select(SeatAllocation.seat_id).where(
                    SeatAllocation.event_id == ev.id,
                    SeatAllocation.status.in_(
                        [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                    ),
                )
            ).all()
        )
        open_pool = [s for s in seats_list if s.id not in already_taken]
        confirmed_demo_bookings = list(
            db.scalars(
                select(Booking)
                .where(
                    Booking.event_id == ev.id,
                    Booking.status == BookingStatus.CONFIRMED,
                    Booking.idempotency_key.like("demo-seed-%"),
                )
                .order_by(Booking.created_at.asc())
            ).all()
        )
        for b in confirmed_demo_bookings:
            has_alloc = db.scalar(
                select(SeatAllocation.id).where(SeatAllocation.booking_id == b.id).limit(1)
            )
            if has_alloc is not None:
                continue
            if len(open_pool) < b.seat_count:
                break
            chunk = open_pool[: b.seat_count]
            open_pool = open_pool[b.seat_count :]
            for seat in chunk:
                db.add(
                    SeatAllocation(
                        event_id=ev.id,
                        seat_id=seat.id,
                        hold_id=b.hold_id,
                        booking_id=b.id,
                        status=SeatAllocationStatus.BOOKED,
                    )
                )

    db.commit()
    return {
        "users_created": users_created,
        "events_created": events_created,
        "bookings_created": bookings_created,
        "holds_created": holds_created,
    }


def main() -> None:
    from app.core.config import get_settings

    settings = get_settings()
    demo_password = settings.validate_demo_seed_config()
    if not settings.demo_seed_enabled:
        raise RuntimeError(
            "Demo seeding requires DEMO_SEED_ENABLED=true"
        )
    with SessionLocal() as db:
        summary = seed_demo_data(db, demo_password=demo_password)
    print("SeatSure demo seed complete (idempotent):")
    for key, count in summary.items():
        print(f"  {key}: {count}")
    print("Demo accounts:")
    print("  Organiser: demo.organiser@seatsure.dev")
    print("  Attendee : demo.attendee@seatsure.dev")


if __name__ == "__main__":
    main()

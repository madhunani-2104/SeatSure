from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.exceptions import ConflictError
from app.main import create_app
from app.models.event import Event, EventStatus
from app.models.user import User, UserRole
from app.schemas.hold import HoldCreateRequest
from app.schemas.seat import EventSeatOut
from app.services.seat_intelligence import (
    compute_default_grid,
    generate_seat_rows_for_event,
    suggest_seats,
)

pytestmark = pytest.mark.unit


def _make_event(capacity: int, *, seating_mode: str = "assigned") -> Event:
    return Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="SeatMap Test Event",
        description="",
        venue="Hall A",
        starts_at=datetime.now(timezone.utc) + timedelta(days=5),
        capacity=capacity,
        price_cents=2500,
        category="Technology",
        seating_mode=seating_mode,
        status=EventStatus.PUBLISHED,
        created_at=datetime.now(timezone.utc),
    )


def test_dynamic_seat_layout_demo_sizes_and_custom_dimensions() -> None:
    assert compute_default_grid(40) == (5, 8)
    assert compute_default_grid(80) == (8, 10)
    assert compute_default_grid(120) == (10, 12)
    assert compute_default_grid(50) == (5, 10)

    ev_40 = _make_event(40)
    rows, cols, seats_40 = generate_seat_rows_for_event(ev_40)
    assert (rows, cols) == (5, 8)
    assert len(seats_40) == 40
    assert seats_40[0].seat_label == "A1"
    assert seats_40[-1].seat_label == "E8"
    assert all(not s.is_disabled for s in seats_40)

    ev_50 = _make_event(50)
    r50, c50, seats_50 = generate_seat_rows_for_event(
        ev_50, layout_rows=6, layout_cols=10
    )
    assert (r50, c50) == (6, 10)
    assert len(seats_50) == 60
    assert sum(1 for s in seats_50 if not s.is_disabled) == 50
    assert sum(1 for s in seats_50 if s.is_disabled) == 10

    with pytest.raises(ConflictError) as exc_small:
        compute_default_grid(40, layout_rows=4, layout_cols=8)
    assert exc_small.value.error_code == "INVALID_SEAT_LAYOUT"


def test_smart_seat_suggestions_prefer_center_adjacent_and_skip_taken() -> None:
    ev_id = uuid4()
    seats: list[EventSeatOut] = []
    # 2 rows x 6 seats; take center of Row A (A3 held, A4 booked) so Row A has split ends,
    # while Row B has contiguous center seats B3, B4!
    for r_idx, r_label in [(0, "A"), (1, "B")]:
        for c in range(1, 7):
            label = f"{r_label}{c}"
            status = "available"
            if label == "A3":
                status = "held"
            elif label == "A4":
                status = "booked"
            seats.append(
                EventSeatOut(
                    id=uuid4(),
                    event_id=ev_id,
                    section="Stage Front",
                    row_label=r_label,
                    row_index=r_idx,
                    seat_number=c,
                    seat_label=label,
                    quality_score=90.0 - r_idx * 5 - abs(c - 3.5) * 4,
                    is_disabled=False,
                    status=status,
                )
            )

    suggestions, note = suggest_seats(seats, requested_count=2, max_sellable_available=10)
    assert note is None
    assert suggestions[0].kind == "best_adjacent"
    assert suggestions[0].is_adjacent is True
    assert suggestions[0].seat_labels == ["B3", "B4"]
    # Ensure no held or booked seats appear in any suggestion
    for sug in suggestions:
        assert "A3" not in sug.seat_labels
        assert "A4" not in sug.seat_labels


def test_smart_seat_suggestions_offer_alternatives_when_no_adjacent_row_fits() -> None:
    ev_id = uuid4()
    # Every even seat is booked -> max contiguous block per row is 1!
    seats: list[EventSeatOut] = []
    for r_idx, r_label in [(0, "A"), (1, "B")]:
        for c in range(1, 5):
            status = "booked" if c % 2 == 0 else "available"
            seats.append(
                EventSeatOut(
                    id=uuid4(),
                    event_id=ev_id,
                    section="Main",
                    row_label=r_label,
                    row_index=r_idx,
                    seat_number=c,
                    seat_label=f"{r_label}{c}",
                    quality_score=85.0 - r_idx * 10 - c,
                    is_disabled=False,
                    status=status,
                )
            )

    suggestions, note = suggest_seats(seats, requested_count=2, max_sellable_available=4)
    assert note is not None and "adjacent" in note.lower()
    assert len(suggestions) >= 1
    assert all(not s.is_adjacent for s in suggestions)
    assert all(len(s.seat_ids) == 2 for s in suggestions)


def test_hold_request_validation_and_unauthorized_seat_map_edit() -> None:
    s1 = uuid4()
    with pytest.raises(ValueError, match="Duplicate"):
        HoldCreateRequest(seat_ids=[s1, s1])

    with pytest.raises(ValueError, match="match"):
        HoldCreateRequest(seat_count=3, seat_ids=[s1])

    app = create_app()
    attendee = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    app.dependency_overrides[get_current_user] = lambda: attendee
    app.dependency_overrides[get_db] = lambda: MagicMock()
    with TestClient(app) as client:
        res_cfg = client.put(
            f"/api/v1/events/{uuid4()}/seat-map",
            json={"seating_mode": "assigned", "layout_rows": 5, "layout_cols": 8},
        )
        assert res_cfg.status_code == 403

        res_toggle = client.patch(
            f"/api/v1/events/{uuid4()}/seats/{uuid4()}",
            json={"is_disabled": True},
        )
        assert res_toggle.status_code == 403
    app.dependency_overrides.clear()

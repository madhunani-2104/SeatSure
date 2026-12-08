from __future__ import annotations

import math
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import ConflictError
from app.models.event import Event
from app.models.hold import HoldStatus
from app.models.seat import EventSeat, SeatAllocation, SeatAllocationStatus
from app.schemas.event import EventAvailability
from app.schemas.seat import (
    EventSeatMapResponse,
    EventSeatMapSummary,
    EventSeatOut,
    SeatSuggestionOut,
)


def row_index_to_label(index: int) -> str:
    """Convert 0-based row index to spreadsheet-style row label (A..Z, AA, AB...)."""
    result = ""
    n = index
    while True:
        result = chr(ord("A") + (n % 26)) + result
        n = n // 26 - 1
        if n < 0:
            break
    return result


def compute_default_grid(
    capacity: int,
    layout_rows: int | None = None,
    layout_cols: int | None = None,
) -> tuple[int, int]:
    """Resolve clean seat-map grid dimensions, preserving agreed demo presets (40/80/120)."""
    if layout_rows is not None and layout_cols is not None:
        if layout_rows * layout_cols < capacity:
            raise ConflictError(
                f"Seat layout {layout_rows}x{layout_cols} ({layout_rows * layout_cols} seats) "
                f"cannot fit event capacity of {capacity}.",
                error_code="INVALID_SEAT_LAYOUT",
            )
        return layout_rows, layout_cols

    if layout_rows is not None:
        cols = math.ceil(capacity / layout_rows)
        return layout_rows, cols

    if layout_cols is not None:
        rows = math.ceil(capacity / layout_cols)
        return rows, layout_cols

    if capacity == 40:
        return 5, 8
    if capacity == 80:
        return 8, 10
    if capacity == 120:
        return 10, 12

    if capacity <= 48:
        cols = 8
    elif capacity <= 100:
        cols = 10
    elif capacity <= 180:
        cols = 12
    else:
        cols = 16
    rows = max(1, math.ceil(capacity / cols))
    return rows, cols


def _section_for_row(row_index: int, total_rows: int) -> str:
    if total_rows <= 4:
        return "Stage Front" if row_index == 0 else "Main"
    front_cutoff = max(1, math.floor(total_rows * 0.25))
    mid_cutoff = max(front_cutoff + 1, math.floor(total_rows * 0.75))
    if row_index < front_cutoff:
        return "Stage Front"
    if row_index < mid_cutoff:
        return "Center"
    return "Balcony"


def compute_seat_quality_score(
    row_index: int,
    total_rows: int,
    col_index: int,
    total_cols: int,
) -> float:
    """Rank front-center seats highest (0..100 scale)."""
    row_ratio = row_index / max(1, total_rows - 1)
    row_score = 60.0 * (1.0 - 0.55 * row_ratio)

    center_col = (total_cols - 1) / 2.0
    max_dist = max(1.0, total_cols / 2.0)
    center_score = 40.0 * max(0.0, 1.0 - abs(col_index - center_col) / max_dist)
    return round(row_score + center_score, 1)


def generate_seat_rows_for_event(
    event: Event,
    *,
    layout_rows: int | None = None,
    layout_cols: int | None = None,
    disabled_labels: set[str] | None = None,
) -> tuple[int, int, list[EventSeat]]:
    """Build deterministic EventSeat rows matching event.capacity enabled seats."""
    rows, cols = compute_default_grid(event.capacity, layout_rows, layout_cols)
    explicit_disabled = disabled_labels or set()
    total_slots = rows * cols
    overflow_disabled_needed = total_slots - event.capacity

    if explicit_disabled:
        enabled_target = total_slots - len(explicit_disabled)
        if enabled_target < event.capacity:
            raise ConflictError(
                f"Disabling {len(explicit_disabled)} seat(s) leaves only {enabled_target} active seats "
                f"for capacity {event.capacity}.",
                error_code="INVALID_SEAT_LAYOUT",
            )

    seats: list[EventSeat] = []
    # If there are trailing overflow cells beyond event.capacity without explicit labels,
    # disable the final cells of the last row so enabled seat count equals event.capacity.
    auto_disabled_remaining = (
        overflow_disabled_needed if not explicit_disabled else 0
    )

    coords: list[tuple[int, int, str, str, str, float]] = []
    for r in range(rows):
        r_label = row_index_to_label(r)
        section = _section_for_row(r, rows)
        for c in range(cols):
            seat_num = c + 1
            s_label = f"{r_label}{seat_num}"
            score = compute_seat_quality_score(r, rows, c, cols)
            coords.append((r, seat_num, r_label, s_label, section, score))

    for idx, (r, seat_num, r_label, s_label, section, score) in enumerate(coords):
        is_disabled = False
        if explicit_disabled:
            is_disabled = s_label.upper() in explicit_disabled
        elif auto_disabled_remaining > 0 and idx >= total_slots - auto_disabled_remaining:
            is_disabled = True

        seats.append(
            EventSeat(
                event_id=event.id,
                section=section,
                row_label=r_label,
                row_index=r,
                seat_number=seat_num,
                seat_label=s_label,
                quality_score=score,
                is_disabled=is_disabled,
            )
        )

    return rows, cols, seats


def ensure_event_seats_generated(
    db: Session,
    event: Event,
    *,
    layout_rows: int | None = None,
    layout_cols: int | None = None,
    disabled_labels: set[str] | None = None,
) -> list[EventSeat]:
    """Generate seat rows for an assigned event if none exist yet."""
    existing = list(
        db.scalars(
            select(EventSeat)
            .where(EventSeat.event_id == event.id)
            .order_by(EventSeat.row_index.asc(), EventSeat.seat_number.asc())
        ).all()
    )
    if existing:
        return existing

    rows, cols, seats = generate_seat_rows_for_event(
        event,
        layout_rows=layout_rows if layout_rows is not None else event.layout_rows,
        layout_cols=layout_cols if layout_cols is not None else event.layout_cols,
        disabled_labels=disabled_labels,
    )
    event.layout_rows = rows
    event.layout_cols = cols
    db.add_all(seats)
    db.flush()
    return seats


def _build_seat_outputs(
    db: Session,
    event: Event,
    *,
    current_user_id: UUID | None,
    now: datetime,
) -> tuple[list[EventSeatOut], int, int]:
    seat_rows = list(
        db.scalars(
            select(EventSeat)
            .where(EventSeat.event_id == event.id)
            .order_by(EventSeat.row_index.asc(), EventSeat.seat_number.asc())
        ).all()
    )
    if not seat_rows:
        return [], 0, 0

    active_allocs = list(
        db.scalars(
            select(SeatAllocation)
            .options(joinedload(SeatAllocation.hold))
            .where(
                SeatAllocation.event_id == event.id,
                SeatAllocation.status.in_(
                    [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                ),
            )
        ).all()
    )

    alloc_by_seat: dict[UUID, SeatAllocation] = {}
    allocated_held_count = 0
    allocated_booked_count = 0

    for alloc in active_allocs:
        if alloc.status == SeatAllocationStatus.HELD:
            hold = alloc.hold
            if hold is None or hold.status != HoldStatus.ACTIVE or hold.expires_at <= now:
                # Overdue/released holds are excluded lazily (G2).
                continue
            allocated_held_count += 1
        elif alloc.status == SeatAllocationStatus.BOOKED:
            allocated_booked_count += 1
        alloc_by_seat[alloc.seat_id] = alloc

    outputs: list[EventSeatOut] = []
    for seat in seat_rows:
        alloc = alloc_by_seat.get(seat.id)
        if seat.is_disabled:
            state = "disabled"
            held_by_me = False
            booked_by_me = False
            hold_expires_at = None
        elif alloc is not None and alloc.status == SeatAllocationStatus.BOOKED:
            state = "booked"
            held_by_me = False
            booked_by_me = bool(
                current_user_id and alloc.hold and alloc.hold.user_id == current_user_id
            )
            hold_expires_at = None
        elif alloc is not None and alloc.status == SeatAllocationStatus.HELD:
            state = "held"
            held_by_me = bool(
                current_user_id and alloc.hold and alloc.hold.user_id == current_user_id
            )
            booked_by_me = False
            hold_expires_at = alloc.hold.expires_at if alloc.hold else None
        else:
            state = "available"
            held_by_me = False
            booked_by_me = False
            hold_expires_at = None

        outputs.append(
            EventSeatOut(
                id=seat.id,
                event_id=seat.event_id,
                section=seat.section,
                row_label=seat.row_label,
                row_index=seat.row_index,
                seat_number=seat.seat_number,
                seat_label=seat.seat_label,
                quality_score=seat.quality_score,
                is_disabled=seat.is_disabled,
                status=state,
                held_by_current_user=held_by_me,
                booked_by_current_user=booked_by_me,
                hold_expires_at=hold_expires_at,
            )
        )

    return outputs, allocated_held_count, allocated_booked_count


def suggest_seats(
    seats: list[EventSeatOut],
    requested_count: int,
    max_sellable_available: int,
) -> tuple[list[SeatSuggestionOut], str | None]:
    """Recommend best adjacent same-row seats or closest alternatives from live Available seats."""
    if requested_count < 1:
        return [], None

    available = [s for s in seats if s.status == "available"]
    if not available or max_sellable_available <= 0:
        return [], "No seats are currently available for this event."

    if requested_count > max_sellable_available or requested_count > len(available):
        return (
            [],
            f"Requested {requested_count} seat(s), but only {min(max_sellable_available, len(available))} seat(s) are available.",
        )

    by_row: dict[int, list[EventSeatOut]] = {}
    for s in available:
        by_row.setdefault(s.row_index, []).append(s)

    adjacent_blocks: list[tuple[float, list[EventSeatOut]]] = []
    for row_seats in by_row.values():
        row_seats.sort(key=lambda s: s.seat_number)
        if len(row_seats) < requested_count:
            continue
        for idx in range(len(row_seats) - requested_count + 1):
            block = row_seats[idx : idx + requested_count]
            is_contiguous = all(
                block[k].seat_number == block[0].seat_number + k
                for k in range(requested_count)
            )
            if not is_contiguous:
                continue
            avg_score = sum(s.quality_score for s in block) / requested_count
            adjacent_blocks.append((round(avg_score, 1), block))

    adjacent_blocks.sort(
        key=lambda item: (item[0], -item[1][0].row_index),
        reverse=True,
    )

    if adjacent_blocks:
        suggestions: list[SeatSuggestionOut] = []
        used_sets: list[set[UUID]] = []
        for avg_score, block in adjacent_blocks:
            block_ids = {s.id for s in block}
            if any(block_ids & prev for prev in used_sets):
                continue
            used_sets.append(block_ids)
            is_best = len(suggestions) == 0
            row_label = block[0].row_label
            labels_str = ", ".join(s.seat_label for s in block)
            suggestions.append(
                SeatSuggestionOut(
                    kind="best_adjacent" if is_best else "alternative_adjacent",
                    label=(
                        f"Best Adjacent Pick · Row {row_label} ({labels_str})"
                        if is_best
                        else f"Alternative · Row {row_label} ({labels_str})"
                    ),
                    reason=(
                        "Highest center-stage proximity with contiguous seating."
                        if is_best
                        else f"Adjacent seats available in {block[0].section} (Row {row_label})."
                    ),
                    is_adjacent=True,
                    average_score=avg_score,
                    seat_ids=[s.id for s in block],
                    seat_labels=[s.seat_label for s in block],
                    seats=block,
                )
            )
            if len(suggestions) >= 3:
                break
        return suggestions, None

    # No single-row contiguous block exists -> offer best nearby split cluster & top scattered picks.
    suggestions = []
    ranked_available = sorted(
        available,
        key=lambda s: (s.quality_score, -s.row_index),
        reverse=True,
    )

    best_cluster: list[EventSeatOut] = []
    best_cluster_cost = float("inf")
    for anchor in ranked_available[:15]:
        neighbors = sorted(
            available,
            key=lambda s: (
                ((s.row_index - anchor.row_index) * 1.6) ** 2
                + (s.seat_number - anchor.seat_number) ** 2,
                -s.quality_score,
            ),
        )[:requested_count]
        cluster_dist = sum(
            ((s.row_index - anchor.row_index) * 1.6) ** 2
            + (s.seat_number - anchor.seat_number) ** 2
            for s in neighbors
        )
        avg_q = sum(s.quality_score for s in neighbors) / requested_count
        cost = cluster_dist - avg_q * 0.05
        if cost < best_cluster_cost:
            best_cluster_cost = cost
            best_cluster = sorted(neighbors, key=lambda s: (s.row_index, s.seat_number))

    if best_cluster:
        avg_cluster_score = round(
            sum(s.quality_score for s in best_cluster) / requested_count, 1
        )
        suggestions.append(
            SeatSuggestionOut(
                kind="split_cluster",
                label=f"Closest Nearby Group ({', '.join(s.seat_label for s in best_cluster)})",
                reason=f"No {requested_count} adjacent same-row seats remain; grouped across closest rows.",
                is_adjacent=False,
                average_score=avg_cluster_score,
                seat_ids=[s.id for s in best_cluster],
                seat_labels=[s.seat_label for s in best_cluster],
                seats=best_cluster,
            )
        )

    top_individual = sorted(
        ranked_available[:requested_count],
        key=lambda s: (s.row_index, s.seat_number),
    )
    top_ids = {s.id for s in top_individual}
    cluster_ids = {s.id for s in best_cluster}
    if top_individual and top_ids != cluster_ids:
        avg_top_score = round(
            sum(s.quality_score for s in top_individual) / requested_count, 1
        )
        suggestions.append(
            SeatSuggestionOut(
                kind="best_available",
                label=f"Highest-Rated Open Seats ({', '.join(s.seat_label for s in top_individual)})",
                reason="Individual seats with highest stage & center scores.",
                is_adjacent=False,
                average_score=avg_top_score,
                seat_ids=[s.id for s in top_individual],
                seat_labels=[s.seat_label for s in top_individual],
                seats=top_individual,
            )
        )

    return (
        suggestions,
        f"No {requested_count} adjacent same-row seats are left; showing closest alternatives.",
    )


def build_event_seat_map_response(
    db: Session,
    event: Event,
    availability: EventAvailability,
    *,
    requested_count: int = 2,
    current_user_id: UUID | None = None,
    now: datetime,
) -> EventSeatMapResponse:
    """Assemble live seat-map statuses, compatibility counts, and Smart Seat Suggestions."""
    if event.seating_mode != "assigned":
        return EventSeatMapResponse(
            event_id=event.id,
            seating_mode="general",
            layout_rows=event.layout_rows,
            layout_cols=event.layout_cols,
            summary=EventSeatMapSummary(
                total_physical_seats=event.capacity,
                enabled_seats=event.capacity,
                available_seats=availability.available_seats,
                held_seats=availability.active_holds,
                booked_seats=availability.confirmed_bookings,
                disabled_seats=0,
                unassigned_held_seats=availability.active_holds,
                unassigned_booked_seats=availability.confirmed_bookings,
            ),
            seats=[],
            suggestions=[],
            suggestion_note="This event uses General Admission seating.",
            server_time=now,
        )

    seats, alloc_held, alloc_booked = _build_seat_outputs(
        db, event, current_user_id=current_user_id, now=now
    )
    disabled_count = sum(1 for s in seats if s.status == "disabled")
    enabled_count = len(seats) - disabled_count
    unassigned_held = max(0, availability.active_holds - alloc_held)
    unassigned_booked = max(0, availability.confirmed_bookings - alloc_booked)

    suggestions, note = suggest_seats(
        seats,
        requested_count=requested_count,
        max_sellable_available=availability.available_seats,
    )
    if note is None and (unassigned_booked > 0 or unassigned_held > 0):
        note = (
            f"{unassigned_booked + unassigned_held} earlier general reservation(s) exist without assigned seat numbers; "
            f"{availability.available_seats} seat(s) remain sellable."
        )

    return EventSeatMapResponse(
        event_id=event.id,
        seating_mode="assigned",
        layout_rows=event.layout_rows,
        layout_cols=event.layout_cols,
        summary=EventSeatMapSummary(
            total_physical_seats=len(seats),
            enabled_seats=enabled_count,
            available_seats=availability.available_seats,
            held_seats=alloc_held,
            booked_seats=alloc_booked,
            disabled_seats=disabled_count,
            unassigned_held_seats=unassigned_held,
            unassigned_booked_seats=unassigned_booked,
        ),
        seats=seats,
        suggestions=suggestions,
        suggestion_note=note,
        server_time=now,
    )


def pick_auto_seats_in_tx(
    db: Session,
    event: Event,
    seat_count: int,
    *,
    now: datetime,
    preferred_section: str | None = None,
) -> list[EventSeat]:
    """Select the best available (adjacent-preferred) unallocated enabled seats inside an Event lock."""
    all_seats = list(
        db.scalars(
            select(EventSeat)
            .where(EventSeat.event_id == event.id)
            .order_by(EventSeat.row_index.asc(), EventSeat.seat_number.asc())
        ).all()
    )
    active_seat_ids = set(
        db.scalars(
            select(SeatAllocation.seat_id).where(
                SeatAllocation.event_id == event.id,
                SeatAllocation.status.in_(
                    [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                ),
            )
        ).all()
    )
    open_seats = [
        s for s in all_seats if not s.is_disabled and s.id not in active_seat_ids
    ]
    if preferred_section is not None:
        target = preferred_section.strip().lower()
        open_seats = [s for s in open_seats if s.section.lower() == target]
    if len(open_seats) < seat_count:
        raise ConflictError(
            f"Only {len(open_seats)} open assignable seat(s) remain for this event.",
            error_code="INSUFFICIENT_SEATS",
        )

    fake_outs = [
        EventSeatOut(
            id=s.id,
            event_id=s.event_id,
            section=s.section,
            row_label=s.row_label,
            row_index=s.row_index,
            seat_number=s.seat_number,
            seat_label=s.seat_label,
            quality_score=s.quality_score,
            is_disabled=False,
            status="available",
        )
        for s in open_seats
    ]
    suggestions, _ = suggest_seats(
        fake_outs, requested_count=seat_count, max_sellable_available=len(open_seats)
    )
    seat_by_id = {s.id: s for s in open_seats}
    if suggestions:
        chosen = [seat_by_id[sid] for sid in suggestions[0].seat_ids if sid in seat_by_id]
        if len(chosen) == seat_count:
            return chosen
    ranked = sorted(
        open_seats, key=lambda s: (s.quality_score, -s.row_index), reverse=True
    )
    return ranked[:seat_count]

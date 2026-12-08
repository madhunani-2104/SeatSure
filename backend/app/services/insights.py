from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models.booking import Booking, BookingStatus
from app.models.event import Event, EventStatus
from app.models.group import (
    GroupBooking,
    GroupBookingStatus,
    GroupMember,
    GroupMemberStatus,
)
from app.models.hold import HoldStatus, SeatHold
from app.models.seat import EventSeat, SeatAllocation, SeatAllocationStatus
from app.models.waitlist import WaitlistEntry, WaitlistStatus
from app.schemas.insights import (
    CategoryInsight,
    EventOccupancyInsight,
    GroupInsightsSummary,
    InsightRecommendation,
    InsightsSummaryMetrics,
    InsightTrendPoint,
    OrganiserInsightsResponse,
    RowOccupancyInsight,
    WaitlistInsightsSummary,
)
from app.services import inventory
from app.services.inventory import get_events_availability_map


def _round_pct(numerator: int | float, denominator: int | float) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100.0, 1)


def build_organiser_insights(
    db: Session,
    *,
    organiser_id: UUID,
    start_date: date | None = None,
    end_date: date | None = None,
    event_id: UUID | None = None,
) -> OrganiserInsightsResponse:
    """Compute real PostgreSQL organiser analytics, heatmaps, and evidence-backed recommendations."""
    if start_date and end_date and start_date > end_date:
        raise ConflictError(
            "start_date cannot be after end_date", error_code="INVALID_DATE_RANGE"
        )

    now = inventory.utc_now()
    start_dt = (
        datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        if start_date is not None
        else None
    )
    end_dt_exclusive = (
        datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
        if end_date is not None
        else None
    )

    if event_id is not None:
        target_ev = db.get(Event, event_id)
        if target_ev is None:
            raise NotFoundError("Event not found", error_code="EVENT_NOT_FOUND")
        if target_ev.organiser_id != organiser_id:
            raise ForbiddenError(
                "You can only inspect insights for your own events",
                error_code="NOT_EVENT_ORGANISER",
            )
        events = [target_ev]
    else:
        events = list(
            db.scalars(
                select(Event)
                .where(Event.organiser_id == organiser_id)
                .order_by(Event.starts_at.asc())
            ).all()
        )

    if not events:
        return OrganiserInsightsResponse(
            filter_start_date=start_date,
            filter_end_date=end_date,
            filter_event_id=event_id,
            generated_at=now,
            summary=InsightsSummaryMetrics(),
            waitlist=WaitlistInsightsSummary(),
            groups=GroupInsightsSummary(),
            recommendations=[
                InsightRecommendation(
                    id="empty-events",
                    severity="info",
                    category="insufficient_data",
                    title="No events found for analytics",
                    measured_facts="0 organiser events match the current filter.",
                    estimate_note=None,
                    recommended_action="Publish an event in Organiser Hub to begin collecting live booking, hold, and FairQueue analytics.",
                    is_estimate=False,
                )
            ],
        )

    event_ids = [ev.id for ev in events]
    event_by_id = {ev.id: ev for ev in events}
    availability_map = get_events_availability_map(db, events, now=now)

    all_bookings = list(
        db.scalars(
            select(Booking).where(Booking.event_id.in_(event_ids))
        ).all()
    )
    all_waitlist = list(
        db.scalars(
            select(WaitlistEntry).where(WaitlistEntry.event_id.in_(event_ids))
        ).all()
    )
    all_groups = list(
        db.scalars(
            select(GroupBooking).where(GroupBooking.event_id.in_(event_ids))
        ).all()
    )

    def _in_range(ts: datetime | None) -> bool:
        if ts is None:
            return False
        if start_dt is not None and ts < start_dt:
            return False
        if end_dt_exclusive is not None and ts >= end_dt_exclusive:
            return False
        return True

    range_bookings = [
        b
        for b in all_bookings
        if (start_dt is None and end_dt_exclusive is None) or _in_range(b.created_at)
    ]
    range_cancellations = [
        b
        for b in all_bookings
        if b.status == BookingStatus.CANCELLED
        and (
            (start_dt is None and end_dt_exclusive is None)
            or _in_range(b.cancelled_at or b.updated_at)
        )
    ]
    range_waitlist = [
        w
        for w in all_waitlist
        if (start_dt is None and end_dt_exclusive is None) or _in_range(w.created_at)
    ]

    # Live inventory & revenue metrics across selected events
    total_capacity = 0
    available_seats = 0
    active_holds = 0
    live_booked_seats = 0
    published_count = 0
    cancelled_events_count = 0

    for ev in events:
        if ev.status == EventStatus.PUBLISHED:
            published_count += 1
        else:
            cancelled_events_count += 1
        avail = availability_map[ev.id]
        total_capacity += ev.capacity
        available_seats += avail.available_seats
        active_holds += avail.active_holds
        live_booked_seats += avail.confirmed_bookings

    confirmed_in_range = [b for b in range_bookings if b.status == BookingStatus.CONFIRMED]
    confirmed_seats_in_range = sum(b.seat_count for b in confirmed_in_range)
    cancelled_seats_in_range = sum(b.seat_count for b in range_cancellations)
    total_attempts_seats = confirmed_seats_in_range + cancelled_seats_in_range
    confirmed_revenue_cents = sum(
        b.seat_count * event_by_id[b.event_id].price_cents for b in confirmed_in_range
    )

    summary = InsightsSummaryMetrics(
        total_events=len(events),
        published_events=published_count,
        cancelled_events=cancelled_events_count,
        total_capacity=total_capacity,
        available_seats=available_seats,
        active_holds=active_holds,
        booked_seats=live_booked_seats,
        live_occupancy_pct=_round_pct(active_holds + live_booked_seats, total_capacity),
        confirmed_bookings_count=len(confirmed_in_range),
        cancelled_bookings_count=len(range_cancellations),
        confirmed_seats_in_range=confirmed_seats_in_range,
        cancelled_seats_in_range=cancelled_seats_in_range,
        cancellation_rate_pct=_round_pct(cancelled_seats_in_range, total_attempts_seats),
        confirmed_revenue_cents=confirmed_revenue_cents,
    )

    # Waitlist funnel metrics (scoped to date range)
    wl_waiting = sum(1 for w in range_waitlist if w.status == WaitlistStatus.WAITING)
    wl_offered = sum(
        1
        for w in range_waitlist
        if w.status == WaitlistStatus.OFFERED
        and (w.offer_expires_at is None or w.offer_expires_at > now)
    )
    wl_accepted = sum(1 for w in range_waitlist if w.status == WaitlistStatus.ACCEPTED)
    wl_expired = sum(
        1
        for w in range_waitlist
        if w.status == WaitlistStatus.EXPIRED
        or (
            w.status == WaitlistStatus.OFFERED
            and w.offer_expires_at is not None
            and w.offer_expires_at <= now
        )
    )
    wl_cancelled = sum(1 for w in range_waitlist if w.status == WaitlistStatus.CANCELLED)
    wl_promoted = sum(1 for w in range_waitlist if w.promoted_at is not None)

    waitlist_summary = WaitlistInsightsSummary(
        total_entries=len(range_waitlist),
        waiting_count=wl_waiting,
        offered_count=wl_offered,
        accepted_count=wl_accepted,
        expired_count=wl_expired,
        cancelled_count=wl_cancelled,
        promoted_count=wl_promoted,
        promotion_rate_pct=_round_pct(wl_promoted, len(range_waitlist)),
        acceptance_conversion_pct=_round_pct(wl_accepted, wl_promoted),
    )

    # Group Booking summary
    group_ids = [g.id for g in all_groups]
    group_members = (
        list(
            db.scalars(
                select(GroupMember).where(GroupMember.group_id.in_(group_ids))
            ).all()
        )
        if group_ids
        else []
    )
    groups_summary = GroupInsightsSummary(
        total_groups=len(all_groups),
        open_groups=sum(
            1
            for g in all_groups
            if g.status == GroupBookingStatus.OPEN and g.expires_at > now
        ),
        completed_groups=sum(
            1 for g in all_groups if g.status == GroupBookingStatus.COMPLETED
        ),
        claimed_seats=sum(
            1 for m in group_members if m.status == GroupMemberStatus.CLAIMED
        ),
        confirmed_seats=sum(
            1 for m in group_members if m.status == GroupMemberStatus.CONFIRMED
        ),
    )

    # Daily booking / cancellation / waitlist trend series
    trend_buckets: dict[date, InsightTrendPoint] = {}

    def _bucket(d: date) -> InsightTrendPoint:
        if d not in trend_buckets:
            trend_buckets[d] = InsightTrendPoint(date=d)
        return trend_buckets[d]

    for b in range_bookings:
        day = b.created_at.astimezone(timezone.utc).date()
        pt = _bucket(day)
        pt.bookings_count += 1
        pt.seats_booked += b.seat_count
        if b.status == BookingStatus.CONFIRMED:
            pt.revenue_cents += b.seat_count * event_by_id[b.event_id].price_cents

    for b in range_cancellations:
        cancel_ts = b.cancelled_at or b.updated_at
        day = cancel_ts.astimezone(timezone.utc).date()
        pt = _bucket(day)
        pt.cancellations_count += 1
        pt.seats_cancelled += b.seat_count

    for w in range_waitlist:
        day = w.created_at.astimezone(timezone.utc).date()
        pt = _bucket(day)
        pt.waitlist_joins += 1

    trends = [trend_buckets[d] for d in sorted(trend_buckets.keys())]

    # Per-event occupancy & category breakdowns
    per_event_confirmed_bookings: dict[UUID, int] = defaultdict(int)
    per_event_confirmed_seats: dict[UUID, int] = defaultdict(int)
    per_event_cancelled_bookings: dict[UUID, int] = defaultdict(int)
    per_event_cancelled_seats: dict[UUID, int] = defaultdict(int)
    per_event_revenue_cents: dict[UUID, int] = defaultdict(int)
    for b in confirmed_in_range:
        per_event_confirmed_bookings[b.event_id] += 1
        per_event_confirmed_seats[b.event_id] += b.seat_count
        per_event_revenue_cents[b.event_id] += (
            b.seat_count * event_by_id[b.event_id].price_cents
        )
    for b in range_cancellations:
        per_event_cancelled_bookings[b.event_id] += 1
        per_event_cancelled_seats[b.event_id] += b.seat_count

    per_event_wl_total: dict[UUID, int] = defaultdict(int)
    per_event_wl_waiting: dict[UUID, int] = defaultdict(int)
    per_event_wl_promoted: dict[UUID, int] = defaultdict(int)
    per_event_wl_accepted: dict[UUID, int] = defaultdict(int)
    for w in range_waitlist:
        per_event_wl_total[w.event_id] += 1
        if w.status == WaitlistStatus.WAITING:
            per_event_wl_waiting[w.event_id] += 1
        if w.promoted_at is not None:
            per_event_wl_promoted[w.event_id] += 1
        if w.status == WaitlistStatus.ACCEPTED:
            per_event_wl_accepted[w.event_id] += 1

    occupancy_heatmap: list[EventOccupancyInsight] = []
    cat_agg: dict[str, dict[str, int]] = defaultdict(
        lambda: {
            "events_count": 0,
            "total_capacity": 0,
            "booked_seats": 0,
            "held_seats": 0,
            "available_seats": 0,
            "confirmed_bookings_count": 0,
            "confirmed_seats_in_range": 0,
            "cancelled_bookings_count": 0,
            "cancelled_seats": 0,
            "waitlist_waiting": 0,
            "revenue_cents": 0,
        }
    )

    for ev in events:
        avail = availability_map[ev.id]
        ev_cancelled = per_event_cancelled_seats[ev.id]
        ev_confirmed_in_range = per_event_confirmed_seats[ev.id]
        ev_attempts = ev_confirmed_in_range + ev_cancelled
        ev_wl_total = per_event_wl_total[ev.id]
        ev_wl_promoted = per_event_wl_promoted[ev.id]
        ev_wl_waiting = per_event_wl_waiting[ev.id]
        ev_wl_accepted = per_event_wl_accepted[ev.id]

        occupancy_heatmap.append(
            EventOccupancyInsight(
                event_id=ev.id,
                title=ev.title,
                category=ev.category,
                status=ev.status.value,
                seating_mode=ev.seating_mode,
                starts_at=ev.starts_at,
                capacity=ev.capacity,
                available_seats=avail.available_seats,
                active_holds=avail.active_holds,
                booked_seats=avail.confirmed_bookings,
                occupancy_pct=_round_pct(
                    avail.active_holds + avail.confirmed_bookings, ev.capacity
                ),
                booked_occupancy_pct=_round_pct(avail.confirmed_bookings, ev.capacity),
                confirmed_seats_in_range=ev_confirmed_in_range,
                cancelled_seats=ev_cancelled,
                cancellation_rate_pct=_round_pct(ev_cancelled, ev_attempts),
                waitlist_waiting=ev_wl_waiting,
                waitlist_promoted=ev_wl_promoted,
                waitlist_accepted=ev_wl_accepted,
                waitlist_promotion_rate_pct=_round_pct(ev_wl_promoted, ev_wl_total),
                confirmed_revenue_cents=per_event_revenue_cents[ev.id],
            )
        )

        bucket = cat_agg[ev.category]
        bucket["events_count"] += 1
        bucket["total_capacity"] += ev.capacity
        bucket["booked_seats"] += avail.confirmed_bookings
        bucket["held_seats"] += avail.active_holds
        bucket["available_seats"] += avail.available_seats
        bucket["confirmed_bookings_count"] += per_event_confirmed_bookings[ev.id]
        bucket["confirmed_seats_in_range"] += ev_confirmed_in_range
        bucket["cancelled_bookings_count"] += per_event_cancelled_bookings[ev.id]
        bucket["cancelled_seats"] += ev_cancelled
        bucket["waitlist_waiting"] += ev_wl_waiting
        bucket["revenue_cents"] += per_event_revenue_cents[ev.id]

    category_breakdown = [
        CategoryInsight(
            category=cat,
            events_count=vals["events_count"],
            total_capacity=vals["total_capacity"],
            booked_seats=vals["booked_seats"],
            held_seats=vals["held_seats"],
            available_seats=vals["available_seats"],
            occupancy_pct=_round_pct(
                vals["booked_seats"] + vals["held_seats"], vals["total_capacity"]
            ),
            confirmed_bookings_count=vals["confirmed_bookings_count"],
            confirmed_seats_in_range=vals["confirmed_seats_in_range"],
            cancelled_bookings_count=vals["cancelled_bookings_count"],
            cancelled_seats=vals["cancelled_seats"],
            cancellation_rate_pct=_round_pct(
                vals["cancelled_seats"],
                vals["confirmed_seats_in_range"] + vals["cancelled_seats"],
            ),
            waitlist_waiting=vals["waitlist_waiting"],
            revenue_cents=vals["revenue_cents"],
        )
        for cat, vals in sorted(
            cat_agg.items(),
            key=lambda kv: (
                kv[1]["confirmed_seats_in_range"],
                kv[1]["booked_seats"],
                kv[1]["events_count"],
            ),
            reverse=True,
        )
    ]

    # Seat-row occupancy heatmap from persisted EventSeat & active SeatAllocation rows
    assigned_event_ids = [ev.id for ev in events if ev.seating_mode == "assigned"]
    row_heatmap: list[RowOccupancyInsight] = []
    if assigned_event_ids:
        seat_rows = list(
            db.scalars(
                select(EventSeat)
                .where(EventSeat.event_id.in_(assigned_event_ids))
                .order_by(
                    EventSeat.event_id.asc(),
                    EventSeat.row_index.asc(),
                    EventSeat.seat_number.asc(),
                )
            ).all()
        )
        active_allocs = list(
            db.scalars(
                select(SeatAllocation).where(
                    SeatAllocation.event_id.in_(assigned_event_ids),
                    SeatAllocation.status.in_(
                        [SeatAllocationStatus.HELD, SeatAllocationStatus.BOOKED]
                    ),
                )
            ).all()
        )
        active_hold_ids = [
            a.hold_id
            for a in active_allocs
            if a.status == SeatAllocationStatus.HELD and a.hold_id is not None
        ]
        live_holds_map: dict[UUID, SeatHold] = {}
        if active_hold_ids:
            live_holds_map = {
                h.id: h
                for h in db.scalars(
                    select(SeatHold).where(SeatHold.id.in_(active_hold_ids))
                ).all()
            }

        seat_status_by_id: dict[UUID, str] = {}
        for alloc in active_allocs:
            if alloc.status == SeatAllocationStatus.BOOKED:
                seat_status_by_id[alloc.seat_id] = "booked"
            elif alloc.status == SeatAllocationStatus.HELD and alloc.hold_id is not None:
                hold = live_holds_map.get(alloc.hold_id)
                if (
                    hold is not None
                    and hold.status == HoldStatus.ACTIVE
                    and hold.expires_at > now
                ):
                    seat_status_by_id[alloc.seat_id] = "held"

        row_agg: dict[tuple[UUID, str, str, int], dict[str, int]] = defaultdict(
            lambda: {
                "total_seats": 0,
                "enabled_seats": 0,
                "disabled_seats": 0,
                "held_seats": 0,
                "booked_seats": 0,
                "available_seats": 0,
            }
        )
        for s in seat_rows:
            key = (s.event_id, s.section, s.row_label, s.row_index)
            rb = row_agg[key]
            rb["total_seats"] += 1
            if s.is_disabled:
                rb["disabled_seats"] += 1
            else:
                rb["enabled_seats"] += 1
                st = seat_status_by_id.get(s.id, "available")
                if st == "booked":
                    rb["booked_seats"] += 1
                elif st == "held":
                    rb["held_seats"] += 1
                else:
                    rb["available_seats"] += 1

        for (ev_id, sec, r_label, r_idx), rb in sorted(
            row_agg.items(),
            key=lambda item: (event_by_id[item[0][0]].title, item[0][3]),
        ):
            row_heatmap.append(
                RowOccupancyInsight(
                    event_id=ev_id,
                    event_title=event_by_id[ev_id].title,
                    section=sec,
                    row_label=r_label,
                    row_index=r_idx,
                    total_seats=rb["total_seats"],
                    enabled_seats=rb["enabled_seats"],
                    disabled_seats=rb["disabled_seats"],
                    held_seats=rb["held_seats"],
                    booked_seats=rb["booked_seats"],
                    available_seats=rb["available_seats"],
                    occupancy_pct=_round_pct(
                        rb["booked_seats"] + rb["held_seats"], rb["enabled_seats"]
                    ),
                )
            )

    recommendations = _generate_recommendations(
        events=events,
        occupancy_heatmap=occupancy_heatmap,
        all_bookings=all_bookings,
        now=now,
    )

    return OrganiserInsightsResponse(
        filter_start_date=start_date,
        filter_end_date=end_date,
        filter_event_id=event_id,
        generated_at=now,
        summary=summary,
        waitlist=waitlist_summary,
        groups=groups_summary,
        trends=trends,
        occupancy_heatmap=occupancy_heatmap,
        row_heatmap=row_heatmap,
        category_breakdown=category_breakdown,
        recommendations=recommendations,
    )


def _generate_recommendations(
    *,
    events: list[Event],
    occupancy_heatmap: list[EventOccupancyInsight],
    all_bookings: list[Booking],
    now: datetime,
) -> list[InsightRecommendation]:
    """Derive transparent recommendations that separate measured facts from capacity estimates."""
    occ_by_event = {item.event_id: item for item in occupancy_heatmap}
    recent_cutoff = now - timedelta(days=7)
    prior_cutoff = now - timedelta(days=14)

    recent_seats: dict[UUID, int] = defaultdict(int)
    prior_seats: dict[UUID, int] = defaultdict(int)
    total_confirmed_records = 0

    for b in all_bookings:
        if b.status != BookingStatus.CONFIRMED:
            continue
        total_confirmed_records += 1
        if b.created_at >= recent_cutoff:
            recent_seats[b.event_id] += b.seat_count
        elif prior_cutoff <= b.created_at < recent_cutoff:
            prior_seats[b.event_id] += b.seat_count

    recs: list[InsightRecommendation] = []
    for ev in events:
        if ev.status != EventStatus.PUBLISHED:
            continue
        occ = occ_by_event[ev.id]
        r7 = recent_seats[ev.id]
        p7 = prior_seats[ev.id]

        # High occupancy / waitlist surge + gated capacity estimate
        if occ.occupancy_pct >= 85.0 and (occ.waitlist_waiting > 0 or occ.booked_seats >= 5):
            has_sufficient_history = occ.booked_seats >= 5 or occ.waitlist_waiting >= 2
            if has_sufficient_history:
                suggested_add = max(2, round(ev.capacity * 0.15))
                recs.append(
                    InsightRecommendation(
                        id=f"cap-{ev.id}",
                        event_id=ev.id,
                        event_title=ev.title,
                        severity="high" if occ.waitlist_waiting > 0 else "positive",
                        category="capacity_adjustment",
                        title=f"High Demand & Capacity Signal: {ev.title}",
                        measured_facts=(
                            f"Measured: {occ.booked_seats}/{occ.capacity} seats booked "
                            f"({occ.booked_occupancy_pct}% booked, {occ.occupancy_pct}% committed incl. {occ.active_holds} hold(s)) "
                            f"and {occ.waitlist_waiting} attendee(s) waiting in FairQueue."
                        ),
                        estimate_note=(
                            f"Estimate (+15% heuristic): Expanding capacity by ~{suggested_add} seat(s) "
                            f"(from {ev.capacity} to {ev.capacity + suggested_add}) could capture queued demand if venue permits."
                        ),
                        recommended_action="Review venue expansion or add a follow-up session.",
                        is_estimate=True,
                    )
                )
            else:
                recs.append(
                    InsightRecommendation(
                        id=f"surge-{ev.id}",
                        event_id=ev.id,
                        event_title=ev.title,
                        severity="positive",
                        category="demand_surge",
                        title=f"Near-Capacity Event: {ev.title}",
                        measured_facts=(
                            f"Measured: {occ.booked_seats}/{occ.capacity} seats booked "
                            f"({occ.occupancy_pct}% committed) and {occ.waitlist_waiting} waiting in FairQueue."
                        ),
                        estimate_note="Insufficient historical volume (<5 booked seats and <2 queued) to compute a reliable capacity expansion estimate.",
                        recommended_action="Monitor FairQueue offer conversions before adjusting capacity.",
                        is_estimate=False,
                    )
                )

        # 7-day demand acceleration
        if r7 >= 4 and (p7 == 0 or r7 >= p7 * 1.5):
            recs.append(
                InsightRecommendation(
                    id=f"inc-{ev.id}",
                    event_id=ev.id,
                    event_title=ev.title,
                    severity="positive",
                    category="increasing_demand",
                    title=f"Increasing Demand: {ev.title}",
                    measured_facts=f"Measured: {r7} confirmed seat(s) booked in the last 7 days vs {p7} seat(s) in the prior 7 days.",
                    estimate_note=None,
                    recommended_action="Maintain current pricing/visibility; ensure assigned seats remain unlocked unless needed.",
                    is_estimate=False,
                )
            )
        elif p7 >= 4 and r7 <= p7 * 0.5:
            recs.append(
                InsightRecommendation(
                    id=f"dec-{ev.id}",
                    event_id=ev.id,
                    event_title=ev.title,
                    severity="medium",
                    category="declining_demand",
                    title=f"Declining Booking Velocity: {ev.title}",
                    measured_facts=f"Measured: Booking velocity slowed from {p7} seat(s) (prior 7d) to {r7} seat(s) (last 7d).",
                    estimate_note=None,
                    recommended_action="Consider sharing group invitation links or promoting open seats.",
                    is_estimate=False,
                )
            )

        # Underperforming upcoming event
        days_until = (ev.starts_at - now).days
        if (
            ev.starts_at > now
            and ev.capacity > 0
            and occ.occupancy_pct < 25.0
            and days_until <= 30
        ):
            recs.append(
                InsightRecommendation(
                    id=f"low-{ev.id}",
                    event_id=ev.id,
                    event_title=ev.title,
                    severity="medium",
                    category="underperforming",
                    title=f"Low Occupancy Ahead of Start: {ev.title}",
                    measured_facts=(
                        f"Measured: {occ.booked_seats + occ.active_holds}/{ev.capacity} seat(s) committed "
                        f"({occ.occupancy_pct}%) with {max(days_until, 0)} day(s) until start."
                    ),
                    estimate_note=None,
                    recommended_action="Feature event category highlights or enable group reservations to boost fill rate.",
                    is_estimate=False,
                )
            )

        # Elevated cancellation rate
        attempts = occ.booked_seats + occ.cancelled_seats
        if attempts >= 4 and occ.cancellation_rate_pct >= 25.0:
            recs.append(
                InsightRecommendation(
                    id=f"can-{ev.id}",
                    event_id=ev.id,
                    event_title=ev.title,
                    severity="high",
                    category="cancellation_risk",
                    title=f"Elevated Cancellation Rate: {ev.title}",
                    measured_facts=(
                        f"Measured: {occ.cancelled_seats} cancelled seat(s) out of {attempts} booked+cancelled "
                        f"({occ.cancellation_rate_pct}% cancellation rate)."
                    ),
                    estimate_note=None,
                    recommended_action="Verify event details and monitor FairQueue auto-promotions to backfill cancellations.",
                    is_estimate=False,
                )
            )

    if not recs:
        recs.append(
            InsightRecommendation(
                id="baseline-summary",
                severity="info",
                category="insufficient_data" if total_confirmed_records < 3 else "demand_surge",
                title="Portfolio Operating Within Normal Ranges",
                measured_facts=(
                    f"Measured across {len(events)} event(s): {total_confirmed_records} confirmed booking record(s) recorded."
                ),
                estimate_note=(
                    "Capacity adjustment estimates require at least 85% occupancy plus 5+ booked seats or 2+ waiting FairQueue entries."
                    if total_confirmed_records < 3
                    else None
                ),
                recommended_action="Continue monitoring live booking trends and occupancy heatmaps.",
                is_estimate=False,
            )
        )

    severity_rank = {"high": 0, "medium": 1, "positive": 2, "info": 3}
    recs.sort(key=lambda r: severity_rank.get(r.severity, 4))
    return recs

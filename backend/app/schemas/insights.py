from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class InsightsSummaryMetrics(BaseModel):
    total_events: int = 0
    published_events: int = 0
    cancelled_events: int = 0
    total_capacity: int = 0
    available_seats: int = 0
    active_holds: int = 0
    booked_seats: int = 0
    live_occupancy_pct: float = 0.0
    confirmed_bookings_count: int = 0
    cancelled_bookings_count: int = 0
    confirmed_seats_in_range: int = 0
    cancelled_seats_in_range: int = 0
    cancellation_rate_pct: float = 0.0
    confirmed_revenue_cents: int = 0


class InsightTrendPoint(BaseModel):
    date: date
    bookings_count: int = 0
    seats_booked: int = 0
    cancellations_count: int = 0
    seats_cancelled: int = 0
    waitlist_joins: int = 0
    revenue_cents: int = 0


class EventOccupancyInsight(BaseModel):
    event_id: UUID
    title: str
    category: str
    status: str
    seating_mode: str
    starts_at: datetime
    capacity: int
    available_seats: int
    active_holds: int
    booked_seats: int
    occupancy_pct: float
    booked_occupancy_pct: float
    confirmed_seats_in_range: int = 0
    cancelled_seats: int
    cancellation_rate_pct: float
    waitlist_waiting: int
    waitlist_promoted: int
    waitlist_accepted: int
    waitlist_promotion_rate_pct: float
    confirmed_revenue_cents: int


class RowOccupancyInsight(BaseModel):
    event_id: UUID
    event_title: str
    section: str
    row_label: str
    row_index: int
    total_seats: int
    enabled_seats: int
    disabled_seats: int
    held_seats: int
    booked_seats: int
    available_seats: int
    occupancy_pct: float


class CategoryInsight(BaseModel):
    category: str
    events_count: int
    total_capacity: int
    booked_seats: int
    held_seats: int
    available_seats: int
    occupancy_pct: float
    confirmed_bookings_count: int = 0
    confirmed_seats_in_range: int = 0
    cancelled_bookings_count: int = 0
    cancelled_seats: int
    cancellation_rate_pct: float
    waitlist_waiting: int
    revenue_cents: int


class WaitlistInsightsSummary(BaseModel):
    total_entries: int = 0
    waiting_count: int = 0
    offered_count: int = 0
    accepted_count: int = 0
    expired_count: int = 0
    cancelled_count: int = 0
    promoted_count: int = 0
    promotion_rate_pct: float = 0.0
    acceptance_conversion_pct: float = 0.0


class GroupInsightsSummary(BaseModel):
    total_groups: int = 0
    open_groups: int = 0
    completed_groups: int = 0
    claimed_seats: int = 0
    confirmed_seats: int = 0


class InsightRecommendation(BaseModel):
    id: str
    event_id: UUID | None = None
    event_title: str | None = None
    severity: Literal["high", "medium", "positive", "info"]
    category: Literal[
        "demand_surge",
        "increasing_demand",
        "declining_demand",
        "underperforming",
        "cancellation_risk",
        "capacity_adjustment",
        "insufficient_data",
    ]
    title: str
    measured_facts: str
    estimate_note: str | None = None
    recommended_action: str
    is_estimate: bool = False


class OrganiserInsightsResponse(BaseModel):
    filter_start_date: date | None = None
    filter_end_date: date | None = None
    filter_event_id: UUID | None = None
    generated_at: datetime
    summary: InsightsSummaryMetrics
    waitlist: WaitlistInsightsSummary
    groups: GroupInsightsSummary
    trends: list[InsightTrendPoint] = Field(default_factory=list)
    occupancy_heatmap: list[EventOccupancyInsight] = Field(default_factory=list)
    row_heatmap: list[RowOccupancyInsight] = Field(default_factory=list)
    category_breakdown: list[CategoryInsight] = Field(default_factory=list)
    recommendations: list[InsightRecommendation] = Field(default_factory=list)

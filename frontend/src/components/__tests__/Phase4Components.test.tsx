import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type {
  EventItem,
  GroupBooking,
  OrganiserInsightsResponse,
} from "../../types/api";
import { CreateGroupBox, GroupDetailCard } from "../GroupBookingPanel";
import { OrganiserInsightsSection } from "../OrganiserInsightsSection";

const MOCK_GROUP: GroupBooking = {
  id: "grp-1",
  event_id: "evt-1",
  event_title: "Quantum Tech Summit",
  event_venue: "Main Hall",
  event_starts_at: "2026-12-20T18:00:00.000Z",
  event_price_cents: 2500,
  event_seating_mode: "assigned",
  creator_id: "usr-1",
  creator_name: "Alice",
  name: "Frontend Team",
  target_size: 4,
  invite_token: "secure-token-xyz-1234567890",
  status: "open",
  expires_at: "2026-12-07T14:00:00.000Z",
  created_at: "2026-12-07T12:00:00.000Z",
  server_time: "2026-12-07T13:00:00.000Z",
  active_member_count: 3,
  invited_count: 1,
  joined_count: 1,
  claimed_count: 1,
  confirmed_count: 0,
  expired_count: 0,
  remaining_member_slots: 1,
  event_available_seats: 12,
  is_creator: true,
  my_member: {
    id: "gm-1",
    group_id: "grp-1",
    user_id: "usr-1",
    user_name: "Alice",
    invited_email: "alice@example.com",
    status: "claimed",
    hold_id: "hold-1",
    booking_id: null,
    seat_labels: ["B4"],
    hold_expires_at: "2026-12-07T14:00:00.000Z",
    joined_at: "2026-12-07T12:00:00.000Z",
    claimed_at: "2026-12-07T12:05:00.000Z",
    confirmed_at: null,
    created_at: "2026-12-07T12:00:00.000Z",
  },
  members: [
    {
      id: "gm-1",
      group_id: "grp-1",
      user_id: "usr-1",
      user_name: "Alice",
      invited_email: "alice@example.com",
      status: "claimed",
      hold_id: "hold-1",
      booking_id: null,
      seat_labels: ["B4"],
      hold_expires_at: "2026-12-07T14:00:00.000Z",
      joined_at: "2026-12-07T12:00:00.000Z",
      claimed_at: "2026-12-07T12:05:00.000Z",
      confirmed_at: null,
      created_at: "2026-12-07T12:00:00.000Z",
    },
    {
      id: "gm-2",
      group_id: "grp-1",
      user_id: "usr-2",
      user_name: "Bob",
      invited_email: "bob@example.com",
      status: "joined",
      hold_id: null,
      booking_id: null,
      seat_labels: [],
      hold_expires_at: null,
      joined_at: "2026-12-07T12:10:00.000Z",
      claimed_at: null,
      confirmed_at: null,
      created_at: "2026-12-07T12:10:00.000Z",
    },
    {
      id: "gm-3",
      group_id: "grp-1",
      user_id: null,
      user_name: null,
      invited_email: "carol@example.com",
      status: "invited",
      hold_id: null,
      booking_id: null,
      seat_labels: [],
      hold_expires_at: null,
      joined_at: null,
      claimed_at: null,
      confirmed_at: null,
      created_at: "2026-12-07T12:12:00.000Z",
    },
  ],
};

describe("GroupBookingPanel", () => {
  it("renders group members, share link, hold distinction, and action handlers", () => {
    const onConfirmSeat = vi.fn();
    const onReleaseClaim = vi.fn();
    const onCancelGroup = vi.fn();
    const onRotateToken = vi.fn();

    render(
      <MemoryRouter>
        <GroupDetailCard
          group={MOCK_GROUP}
          onClaimSeat={vi.fn()}
          onReleaseClaim={onReleaseClaim}
          onConfirmSeat={onConfirmSeat}
          onInviteEmail={vi.fn()}
          onRotateToken={onRotateToken}
          onRemoveMember={vi.fn()}
          onLeaveGroup={vi.fn()}
          onCancelGroup={onCancelGroup}
          onRefresh={vi.fn()}
        />
      </MemoryRouter>
    );

    expect(screen.getByText("Frontend Team")).toBeInTheDocument();
    expect(screen.getByText("3/4 members")).toBeInTheDocument();
    expect(
      screen.getByDisplayValue(/\/groups\/join\/secure-token-xyz-1234567890/)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Group Reservation Hold \(Unconfirmed\):/i)
    ).toBeInTheDocument();
    expect(screen.getByText("carol@example.com")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Confirm Booking/i }));
    expect(onConfirmSeat).toHaveBeenCalledWith(MOCK_GROUP);

    fireEvent.click(screen.getByRole("button", { name: /Release Claim/i }));
    expect(onReleaseClaim).toHaveBeenCalledWith("grp-1");

    fireEvent.click(screen.getByRole("button", { name: /Rotate Link/i }));
    expect(onRotateToken).toHaveBeenCalledWith("grp-1");

    fireEvent.click(screen.getByRole("button", { name: /Cancel Group/i }));
    expect(onCancelGroup).toHaveBeenCalledWith("grp-1");
  });

  it("opens CreateGroupBox and submits parsed emails and size", () => {
    const onCreate = vi.fn();
    render(<CreateGroupBox availableSeats={10} onCreate={onCreate} />);

    fireEvent.click(screen.getByRole("button", { name: /Start Group/i }));
    fireEvent.change(screen.getByLabelText(/Group Name/i), {
      target: { value: "QA Pod" },
    });
    fireEvent.change(screen.getByLabelText(/Invite Emails/i), {
      target: { value: "one@example.com, two@example.com" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /Create Group & Invite Link/i })
    );

    expect(onCreate).toHaveBeenCalledWith({
      name: "QA Pod",
      target_size: 4,
      expiry_minutes: 60,
      invite_emails: ["one@example.com", "two@example.com"],
    });
  });
});

describe("OrganiserInsightsSection", () => {
  const events: EventItem[] = [
    {
      id: "evt-1",
      organiser_id: "org-1",
      organiser_name: "Demo Org",
      title: "Quantum Tech Summit",
      description: "Desc",
      venue: "Hall A",
      starts_at: "2026-12-20T18:00:00.000Z",
      capacity: 40,
      price_cents: 5000,
      category: "Technology",
      seating_mode: "assigned",
      layout_rows: 5,
      layout_cols: 8,
      status: "published",
      created_at: "2026-12-01T10:00:00.000Z",
      availability: {
        capacity: 40,
        active_holds: 2,
        confirmed_bookings: 34,
        available_seats: 4,
      },
    },
  ];

  const insights: OrganiserInsightsResponse = {
    filter_start_date: null,
    filter_end_date: null,
    filter_event_id: null,
    generated_at: "2026-12-07T12:00:00.000Z",
    summary: {
      total_events: 1,
      published_events: 1,
      cancelled_events: 0,
      total_capacity: 40,
      available_seats: 4,
      active_holds: 2,
      booked_seats: 34,
      live_occupancy_pct: 90.0,
      confirmed_bookings_count: 10,
      cancelled_bookings_count: 1,
      confirmed_seats_in_range: 34,
      cancelled_seats_in_range: 2,
      cancellation_rate_pct: 5.6,
      confirmed_revenue_cents: 170000,
    },
    waitlist: {
      total_entries: 5,
      waiting_count: 3,
      offered_count: 1,
      accepted_count: 1,
      expired_count: 0,
      cancelled_count: 0,
      promoted_count: 2,
      promotion_rate_pct: 40.0,
      acceptance_conversion_pct: 50.0,
    },
    groups: {
      total_groups: 2,
      open_groups: 1,
      completed_groups: 1,
      claimed_seats: 2,
      confirmed_seats: 4,
    },
    trends: [
      {
        date: "2026-12-06",
        bookings_count: 5,
        seats_booked: 12,
        cancellations_count: 1,
        seats_cancelled: 2,
        waitlist_joins: 2,
        revenue_cents: 50000,
      },
    ],
    occupancy_heatmap: [
      {
        event_id: "evt-1",
        title: "Quantum Tech Summit",
        category: "Technology",
        status: "published",
        seating_mode: "assigned",
        starts_at: "2026-12-20T18:00:00.000Z",
        capacity: 40,
        available_seats: 4,
        active_holds: 2,
        booked_seats: 34,
        occupancy_pct: 90.0,
        booked_occupancy_pct: 85.0,
        cancelled_seats: 2,
        cancellation_rate_pct: 5.6,
        waitlist_waiting: 3,
        waitlist_promoted: 2,
        waitlist_accepted: 1,
        waitlist_promotion_rate_pct: 40.0,
        confirmed_revenue_cents: 170000,
      },
    ],
    row_heatmap: [
      {
        event_id: "evt-1",
        event_title: "Quantum Tech Summit",
        section: "VIP",
        row_label: "A",
        row_index: 0,
        total_seats: 8,
        enabled_seats: 8,
        disabled_seats: 0,
        held_seats: 1,
        booked_seats: 7,
        available_seats: 0,
        occupancy_pct: 100.0,
      },
    ],
    category_breakdown: [
      {
        category: "Technology",
        events_count: 1,
        total_capacity: 40,
        booked_seats: 34,
        held_seats: 2,
        available_seats: 4,
        occupancy_pct: 90.0,
        confirmed_bookings_count: 10,
        confirmed_seats_in_range: 34,
        cancelled_bookings_count: 1,
        cancelled_seats: 2,
        cancellation_rate_pct: 5.6,
        waitlist_waiting: 3,
        revenue_cents: 170000,
      },
    ],
    recommendations: [
      {
        id: "cap-1",
        event_id: "evt-1",
        event_title: "Quantum Tech Summit",
        severity: "high",
        category: "capacity_adjustment",
        title: "High Demand & Capacity Signal: Quantum Tech Summit",
        measured_facts: "Measured: 34/40 seats booked (85.0%).",
        estimate_note: "Estimate (+15% heuristic): Adding ~6 seat(s).",
        recommended_action: "Consider expanding venue capacity.",
        is_estimate: true,
      },
      {
        id: "fact-1",
        event_id: "evt-1",
        event_title: "Quantum Tech Summit",
        severity: "positive",
        category: "increasing_demand",
        title: "Increasing Demand: Quantum Tech Summit",
        measured_facts: "Measured: 12 confirmed seats in last 7 days.",
        estimate_note: null,
        recommended_action: "Keep event published.",
        is_estimate: false,
      },
    ],
  };

  it("renders metrics, row heatmap, measured vs estimate badges, and submits filters", () => {
    const onApplyFilters = vi.fn();
    render(
      <OrganiserInsightsSection
        insights={insights}
        events={events}
        onApplyFilters={onApplyFilters}
      />
    );

    expect(screen.getByText("Organiser Smart Insights")).toBeInTheDocument();
    expect(screen.getByText("5.6%")).toBeInTheDocument();
    expect(screen.getByText("Row A")).toBeInTheDocument();
    expect(screen.getByText("Measured + Estimate")).toBeInTheDocument();
    expect(screen.getByText("Measured Fact")).toBeInTheDocument();
    expect(screen.getByText(/Live: 34\/40 \(90%\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Range: 34 booked · 2 cancelled/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Estimate \(\+15% heuristic\): Adding ~6 seat\(s\)/i)
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Filter Insights by Event/i), {
      target: { value: "evt-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Apply$/i }));
    expect(onApplyFilters).toHaveBeenCalledWith({
      start_date: undefined,
      end_date: undefined,
      event_id: "evt-1",
    });
  });
});

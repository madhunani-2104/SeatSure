import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SeatMapPicker } from "../SeatMapPicker";
import type { EventSeatMapResponse, EventSeatOut } from "../../types/api";

function makeSeat(
  label: string,
  rowIndex: number,
  seatNumber: number,
  status: EventSeatOut["status"] = "available"
): EventSeatOut {
  return {
    id: `seat-${label}`,
    event_id: "ev-1",
    section: "Stage Front",
    row_label: "A",
    row_index: rowIndex,
    seat_number: seatNumber,
    seat_label: label,
    quality_score: 92,
    is_disabled: status === "disabled",
    status,
    held_by_current_user: false,
    booked_by_current_user: false,
    hold_expires_at: null,
  };
}

function makeSeatMap(): EventSeatMapResponse {
  const s1 = makeSeat("A1", 0, 1, "available");
  const s2 = makeSeat("A2", 0, 2, "available");
  const s3 = makeSeat("A3", 0, 3, "held");
  const s4 = makeSeat("A4", 0, 4, "booked");
  const s5 = makeSeat("A5", 0, 5, "disabled");
  return {
    event_id: "ev-1",
    seating_mode: "assigned",
    layout_rows: 1,
    layout_cols: 5,
    summary: {
      total_physical_seats: 5,
      enabled_seats: 4,
      available_seats: 2,
      held_seats: 1,
      booked_seats: 1,
      disabled_seats: 1,
      unassigned_held_seats: 0,
      unassigned_booked_seats: 0,
    },
    seats: [s1, s2, s3, s4, s5],
    suggestions: [
      {
        kind: "best_adjacent",
        label: "Best Adjacent Pick · Row A (A1, A2)",
        reason: "Highest center-stage proximity with contiguous seating.",
        is_adjacent: true,
        average_score: 92,
        seat_ids: [s1.id, s2.id],
        seat_labels: ["A1", "A2"],
        seats: [s1, s2],
      },
    ],
    suggestion_note: null,
    server_time: "2026-12-07T12:00:00.000Z",
  };
}

describe("SeatMapPicker", () => {
  it("renders legend, seat labels, and allows selecting/deselecting available seats only", () => {
    const onToggleSeat = vi.fn();
    const map = makeSeatMap();

    render(
      <SeatMapPicker
        seatMap={map}
        selectedSeatIds={["seat-A1"]}
        onToggleSeat={onToggleSeat}
        maxSelectable={4}
      />
    );

    const legend = screen.getByLabelText("Seat map legend");
    expect(legend).toBeInTheDocument();
    expect(within(legend).getByText("Available")).toBeInTheDocument();
    expect(within(legend).getByText("Selected")).toBeInTheDocument();
    expect(within(legend).getByText("Held")).toBeInTheDocument();
    expect(within(legend).getByText("Booked")).toBeInTheDocument();
    expect(within(legend).getByText("Disabled")).toBeInTheDocument();

    const btnA1 = screen.getByRole("button", { name: /Seat A1.*selected/i });
    const btnA2 = screen.getByRole("button", { name: /Seat A2.*available/i });
    const btnA3 = screen.getByRole("button", { name: /Seat A3.*held/i });
    const btnA4 = screen.getByRole("button", { name: /Seat A4.*booked/i });
    const btnA5 = screen.getByRole("button", { name: /Seat A5.*disabled/i });

    expect(btnA1).toHaveAttribute("aria-pressed", "true");
    expect(btnA3).toBeDisabled();
    expect(btnA4).toBeDisabled();
    expect(btnA5).toBeDisabled();

    fireEvent.click(btnA2);
    expect(onToggleSeat).toHaveBeenCalledTimes(1);
    expect(onToggleSeat).toHaveBeenCalledWith(expect.objectContaining({ seat_label: "A2" }));

    fireEvent.click(btnA3);
    fireEvent.click(btnA4);
    fireEvent.click(btnA5);
    expect(onToggleSeat).toHaveBeenCalledTimes(1);
  });

  it("applies Smart Seat Suggestion pick on click and displays fallback notes", () => {
    const onApplySuggestion = vi.fn();
    const map = makeSeatMap();
    map.suggestions[0].is_adjacent = false;
    map.suggestion_note = "No 2 adjacent same-row seats are left; showing closest alternatives.";

    render(
      <SeatMapPicker
        seatMap={map}
        selectedSeatIds={[]}
        onApplySuggestion={onApplySuggestion}
      />
    );

    expect(
      screen.getByText(/No 2 adjacent same-row seats are left/i)
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Apply Pick/i }));
    expect(onApplySuggestion).toHaveBeenCalledTimes(1);
    expect(onApplySuggestion).toHaveBeenCalledWith(
      expect.objectContaining({ seat_ids: ["seat-A1", "seat-A2"] })
    );
  });

  it("allows organisers in manage mode to toggle disabled seats while protecting held/booked seats", () => {
    const onToggleSeat = vi.fn();
    const map = makeSeatMap();

    render(
      <SeatMapPicker
        seatMap={map}
        mode="manage"
        onToggleSeat={onToggleSeat}
      />
    );

    const btnA5 = screen.getByRole("button", { name: /Seat A5.*disabled/i });
    const btnA3 = screen.getByRole("button", { name: /Seat A3.*held/i });
    expect(btnA5).not.toBeDisabled();
    expect(btnA3).toBeDisabled();

    fireEvent.click(btnA5);
    expect(onToggleSeat).toHaveBeenCalledWith(expect.objectContaining({ seat_label: "A5" }));
  });
});

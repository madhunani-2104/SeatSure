import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { EventWaitlistSummary, WaitlistEntry } from "../../types/api";
import { EventFairQueueBox, FairQueueEntryCard } from "../FairQueueCard";

const BASE_ENTRY: WaitlistEntry = {
  id: "wl-1",
  event_id: "evt-1",
  event_title: "Quantum Tech Summit",
  event_venue: "Main Hall",
  event_starts_at: "2026-12-20T18:00:00.000Z",
  event_price_cents: 2500,
  user_id: "usr-1",
  seat_count: 2,
  preferred_section: "Front",
  status: "waiting",
  queue_position: 2,
  people_ahead: 1,
  total_waiting: 3,
  offered_hold_id: null,
  offered_seat_labels: [],
  offer_expires_at: null,
  promoted_at: null,
  resolved_at: null,
  created_at: "2026-12-07T12:00:00.000Z",
  server_time: "2026-12-07T12:00:00.000Z",
};

describe("FairQueueEntryCard", () => {
  it("renders waiting queue position, people ahead, and triggers Leave Queue", () => {
    const onLeave = vi.fn();
    render(
      <MemoryRouter>
        <FairQueueEntryCard entry={BASE_ENTRY} onLeave={onLeave} />
      </MemoryRouter>
    );

    expect(screen.getByText("waiting")).toBeInTheDocument();
    expect(screen.getByText("Queue #2")).toBeInTheDocument();
    expect(screen.getByText("Section: Front")).toBeInTheDocument();
    expect(screen.getByText("Quantum Tech Summit")).toBeInTheDocument();
    expect(
      screen.getByText(
        (_, node) =>
          node?.tagName === "SPAN" &&
          !node.querySelector("svg") &&
          node.textContent?.trim() === "1 person ahead of you"
      )
    ).toBeInTheDocument();
    expect(screen.getByText("3 waiting")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Leave Queue/i }));
    expect(onLeave).toHaveBeenCalledWith("wl-1");
  });

  it("renders offered seats, countdown, and Accept/Decline actions", () => {
    const onAccept = vi.fn();
    const onDecline = vi.fn();
    const offeredEntry: WaitlistEntry = {
      ...BASE_ENTRY,
      status: "offered",
      queue_position: null,
      people_ahead: null,
      offered_hold_id: "hold-9",
      offered_seat_labels: ["A3", "A4"],
      offer_expires_at: "2026-12-07T12:02:00.000Z",
      promoted_at: "2026-12-07T12:00:00.000Z",
    };

    render(
      <MemoryRouter>
        <FairQueueEntryCard
          entry={offeredEntry}
          onAccept={onAccept}
          onDecline={onDecline}
        />
      </MemoryRouter>
    );

    expect(screen.getByText("offered")).toBeInTheDocument();
    expect(screen.getByText(/02:00 left/)).toBeInTheDocument();
    expect(screen.getByText("A3")).toBeInTheDocument();
    expect(screen.getByText("A4")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Accept & Confirm/i }));
    expect(onAccept).toHaveBeenCalledWith(offeredEntry);

    fireEvent.click(screen.getByRole("button", { name: /Decline/i }));
    expect(onDecline).toHaveBeenCalledWith("wl-1");
  });

  it("renders accepted status message", () => {
    render(
      <MemoryRouter>
        <FairQueueEntryCard
          entry={{
            ...BASE_ENTRY,
            status: "accepted",
            queue_position: null,
            people_ahead: null,
          }}
        />
      </MemoryRouter>
    );

    expect(screen.getByText("accepted")).toBeInTheDocument();
    expect(
      screen.getByText(/Promoted offer accepted and confirmed into a booking/i)
    ).toBeInTheDocument();
  });
});

describe("EventFairQueueBox", () => {
  const baseSummary: EventWaitlistSummary = {
    event_id: "evt-1",
    waiting_count: 4,
    offered_count: 1,
    promoted_count: 2,
    available_sections: ["VIP", "Standard"],
    my_entry: null,
    server_time: "2026-12-07T12:00:00.000Z",
  };

  it("allows joining with optional preferred section when sold out", () => {
    const onJoin = vi.fn();
    render(
      <MemoryRouter>
        <EventFairQueueBox
          summary={baseSummary}
          availableSeats={0}
          requestedSeats={2}
          onJoin={onJoin}
          onAcceptOffer={vi.fn()}
          onDeclineOffer={vi.fn()}
          onLeave={vi.fn()}
          onRefresh={vi.fn()}
        />
      </MemoryRouter>
    );

    expect(screen.getByText("4 waiting")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Preferred Section/i), {
      target: { value: "VIP" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /Join FairQueue for 2 Seats/i })
    );
    expect(onJoin).toHaveBeenCalledWith(2, "VIP");
  });

  it("shows direct availability note until a sold-out or section filter applies", () => {
    const onJoin = vi.fn();
    render(
      <MemoryRouter>
        <EventFairQueueBox
          summary={baseSummary}
          availableSeats={5}
          requestedSeats={1}
          onJoin={onJoin}
          onAcceptOffer={vi.fn()}
          onDeclineOffer={vi.fn()}
          onLeave={vi.fn()}
          onRefresh={vi.fn()}
        />
      </MemoryRouter>
    );

    expect(
      screen.getByText(/5 seat\(s\) are currently available to hold directly above/i)
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Preferred Section/i), {
      target: { value: "Standard" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /Join FairQueue for 1 Seat$/i })
    );
    expect(onJoin).toHaveBeenCalledWith(1, "Standard");
  });
});

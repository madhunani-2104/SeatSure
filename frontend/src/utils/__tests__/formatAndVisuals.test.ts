import { describe, expect, it } from "vitest";
import { inferEventCategory } from "../eventVisuals";
import {
  formatCountdown,
  formatCurrency,
  formatPrice,
  toDateTimeLocal,
} from "../format";

describe("format utilities", () => {
  it("formats ticket prices vs monetary revenue totals accurately", () => {
    expect(formatPrice(0)).toBe("Free");
    expect(formatPrice(1500)).toBe("$15.00");
    expect(formatPrice(2900)).toBe("$29.00");
    expect(formatCurrency(0)).toBe("$0.00");
    expect(formatCurrency(1086000)).toBe("$10,860.00");
  });

  it("formats countdown durations and clamps negatives to 00:00", () => {
    expect(formatCountdown(120000)).toBe("02:00");
    expect(formatCountdown(5000)).toBe("00:05");
    expect(formatCountdown(-4000)).toBe("00:00");
  });

  it("parses valid ISO timestamps to datetime-local format", () => {
    const formatted = toDateTimeLocal("2026-12-20T10:30:00.000Z");
    expect(formatted).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/);
  });
});

describe("inferEventCategory", () => {
  it("uses persisted backend category when valid", () => {
    const theme = inferEventCategory({
      title: "Generic Gathering",
      description: "",
      venue: "Hall 1",
      category: "Music & Arts",
    });
    expect(theme.category).toBe("Music & Arts");
  });

  it("classifies titles with strict word boundaries without substring false positives", () => {
    expect(
      inferEventCategory({
        title: "Synthwave Under the Stars: Live Electronic Concert",
        description: "An open-air evening",
        venue: "Jayamahal Palace Grounds",
      }).category
    ).toBe("Music & Arts");

    expect(
      inferEventCategory({
        title: "Hands-On PostgreSQL Concurrency & FastAPI Lab",
        description: "Interactive engineering workshop",
        venue: "Innovation Studio",
      }).category
    ).toBe("Workshop");

    expect(
      inferEventCategory({
        title: "Open Source Builders Meetup & Lightning Talks",
        description: "Developer networking",
        venue: "Indiranagar Hub",
      }).category
    ).toBe("Community");
  });
});

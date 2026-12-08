import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CountdownTimer } from "../CountdownTimer";
import { StatusBadge } from "../StatusBadge";

describe("StatusBadge", () => {
  it("renders status labels accurately", () => {
    render(<StatusBadge status="confirmed" />);
    expect(screen.getByText("confirmed")).toBeInTheDocument();
  });
});

describe("CountdownTimer", () => {
  it("renders remaining time relative to serverTime", () => {
    const now = new Date("2026-12-07T12:00:00.000Z");
    const expires = new Date("2026-12-07T12:01:30.000Z");
    render(
      <CountdownTimer
        expiresAt={expires.toISOString()}
        serverTime={now.toISOString()}
        showProgress
      />
    );
    expect(screen.getByText(/01:30 left/)).toBeInTheDocument();
  });

  it("calls onExpire when deadline has already passed", () => {
    const onExpire = vi.fn();
    const now = new Date("2026-12-07T12:05:00.000Z");
    const expires = new Date("2026-12-07T12:02:00.000Z");
    render(
      <CountdownTimer
        expiresAt={expires.toISOString()}
        serverTime={now.toISOString()}
        onExpire={onExpire}
      />
    );
    expect(screen.getByText("00:00 (Expired)")).toBeInTheDocument();
    expect(onExpire).toHaveBeenCalledTimes(1);
  });
});

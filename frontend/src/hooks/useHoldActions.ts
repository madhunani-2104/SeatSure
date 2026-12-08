import { useCallback } from "react";
import {
  api,
  ApiError,
  clearHoldIdempotencyKey,
  getOrCreateHoldIdempotencyKey,
} from "../api/client";
import type { Booking, SeatHold } from "../types/api";

export interface HoldActionResult<T> {
  data: T | null;
  message: string | null;
  error: string | null;
}

/** Shared idempotent seat-hold confirm and release actions for booking views. */
export function useHoldActions() {
  const confirmHoldAction = useCallback(
    async (hold: SeatHold): Promise<HoldActionResult<Booking>> => {
      const idempotencyKey = getOrCreateHoldIdempotencyKey(hold.id);
      try {
        const booking = await api.confirmHold(hold.id, idempotencyKey);
        clearHoldIdempotencyKey(hold.id);
        const eventLabel = hold.event_title ?? "event";
        const message = booking.idempotent_replay
          ? `Idempotent replay returned existing booking #${booking.id.slice(0, 8)} for ${eventLabel}.`
          : `Confirmed ${booking.seat_count} seat(s) for ${eventLabel}.`;
        return { data: booking, message, error: null };
      } catch (err) {
        return {
          data: null,
          message: null,
          error:
            err instanceof ApiError
              ? err.message
              : "Confirmation failed. You can safely retry with the same Idempotency-Key.",
        };
      }
    },
    []
  );

  const releaseHoldAction = useCallback(
    async (holdId: string): Promise<HoldActionResult<SeatHold>> => {
      try {
        const released = await api.releaseHold(holdId);
        clearHoldIdempotencyKey(holdId);
        return {
          data: released,
          message: "Hold released and seats returned to live inventory.",
          error: null,
        };
      } catch (err) {
        return {
          data: null,
          message: null,
          error:
            err instanceof ApiError ? err.message : "Failed to release hold.",
        };
      }
    },
    []
  );

  return { confirmHoldAction, releaseHoldAction };
}

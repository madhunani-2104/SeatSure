import { useCallback } from "react";
import {
  api,
  ApiError,
  clearHoldIdempotencyKey,
  getOrCreateHoldIdempotencyKey,
} from "../api/client";
import type { Booking, WaitlistEntry } from "../types/api";

export interface WaitlistActionResult<T> {
  data: T | null;
  message: string | null;
  error: string | null;
}

/** Shared FairQueue waitlist join, accept, decline, and leave actions. */
export function useWaitlistActions() {
  const joinWaitlistAction = useCallback(
    async (
      eventId: string,
      seatCount: number,
      preferredSection?: string | null
    ): Promise<WaitlistActionResult<WaitlistEntry>> => {
      try {
        const entry = await api.joinWaitlist(eventId, {
          seat_count: seatCount,
          preferred_section: preferredSection ?? null,
        });
        return {
          data: entry,
          message: `Joined FairQueue at position #${entry.queue_position ?? 1} for ${entry.seat_count} seat(s).`,
          error: null,
        };
      } catch (err) {
        return {
          data: null,
          message: null,
          error:
            err instanceof ApiError
              ? err.message
              : "Unable to join FairQueue right now.",
        };
      }
    },
    []
  );

  const acceptOfferAction = useCallback(
    async (entry: WaitlistEntry): Promise<WaitlistActionResult<Booking>> => {
      const keyToken = entry.offered_hold_id ?? entry.id;
      const idempotencyKey = getOrCreateHoldIdempotencyKey(keyToken);
      try {
        const booking = await api.acceptWaitlistOffer(entry.id, idempotencyKey);
        clearHoldIdempotencyKey(keyToken);
        const eventLabel = entry.event_title ?? "event";
        return {
          data: booking,
          message: booking.idempotent_replay
            ? `Idempotent replay returned confirmed booking #${booking.id.slice(0, 8)} for ${eventLabel}.`
            : `FairQueue offer accepted! ${booking.seat_count} seat(s) confirmed for ${eventLabel}.`,
          error: null,
        };
      } catch (err) {
        return {
          data: null,
          message: null,
          error:
            err instanceof ApiError
              ? err.message
              : "Failed to accept offer. Retrying preserves your Idempotency-Key.",
        };
      }
    },
    []
  );

  const declineOfferAction = useCallback(
    async (entryId: string): Promise<WaitlistActionResult<WaitlistEntry>> => {
      try {
        const updated = await api.declineWaitlistOffer(entryId);
        return {
          data: updated,
          message: "Offer declined and seats promoted to the next person in FairQueue.",
          error: null,
        };
      } catch (err) {
        return {
          data: null,
          message: null,
          error:
            err instanceof ApiError ? err.message : "Failed to decline offer.",
        };
      }
    },
    []
  );

  const leaveWaitlistAction = useCallback(
    async (entryId: string): Promise<WaitlistActionResult<WaitlistEntry>> => {
      try {
        const updated = await api.leaveWaitlist(entryId);
        return {
          data: updated,
          message: "Removed your FairQueue waitlist entry.",
          error: null,
        };
      } catch (err) {
        return {
          data: null,
          message: null,
          error:
            err instanceof ApiError
              ? err.message
              : "Failed to leave waitlist.",
        };
      }
    },
    []
  );

  return {
    joinWaitlistAction,
    acceptOfferAction,
    declineOfferAction,
    leaveWaitlistAction,
  };
}

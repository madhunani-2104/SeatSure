import {
  Calendar,
  KeyRound,
  MapPin,
  RefreshCw,
  ShieldCheck,
  Ticket,
  Trash2,
  XCircle,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  api,
  ApiError,
  clearHoldIdempotencyKey,
  getOrCreateHoldIdempotencyKey,
} from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { CountdownTimer } from "../components/CountdownTimer";
import { StatusBadge } from "../components/StatusBadge";
import type { Booking, SeatHold } from "../types/api";
import { formatEventDate, formatPrice } from "../utils/format";

export function MyBookingsPage() {
  const [holds, setHolds] = useState<SeatHold[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadBookings = useCallback(async () => {
    try {
      const data = await api.getMyBookings();
      setHolds(data.holds);
      setBookings(data.bookings);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Failed to load your holds and bookings."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadBookings();
  }, [loadBookings]);

  const handleConfirmHold = async (hold: SeatHold) => {
    setError(null);
    setSuccess(null);
    setBusyId(hold.id);
    const key = getOrCreateHoldIdempotencyKey(hold.id);
    try {
      const booking = await api.confirmHold(hold.id, key);
      clearHoldIdempotencyKey(hold.id);
      setSuccess(
        booking.idempotent_replay
          ? `Idempotent replay returned existing booking for ${hold.event_title ?? "event"}.`
          : `Confirmed ${booking.seat_count} seat(s) for ${hold.event_title ?? "event"}.`
      );
      await loadBookings();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Failed to confirm hold. Retrying preserves your Idempotency-Key."
      );
      await loadBookings();
    } finally {
      setBusyId(null);
    }
  };

  const handleReleaseHold = async (holdId: string) => {
    setError(null);
    setSuccess(null);
    setBusyId(holdId);
    try {
      await api.releaseHold(holdId);
      clearHoldIdempotencyKey(holdId);
      setSuccess("Hold released and seats returned to inventory.");
      await loadBookings();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to release hold."
      );
      await loadBookings();
    } finally {
      setBusyId(null);
    }
  };

  const handleCancelBooking = async (booking: Booking) => {
    setError(null);
    setSuccess(null);
    setBusyId(booking.id);
    try {
      await api.cancelBooking(booking.id);
      setSuccess(
        `Cancelled booking for ${booking.event_title ?? "event"}. ${booking.seat_count} seat(s) restored to live availability.`
      );
      await loadBookings();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to cancel booking."
      );
      await loadBookings();
    } finally {
      setBusyId(null);
    }
  };

  const activeHolds = holds.filter((h) => h.status === "active");
  const pastHolds = holds.filter((h) => h.status !== "active");

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-8 space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-white">My Bookings</h1>
          <p className="text-sm text-slate-400 mt-1">
            Manage active seat holds, confirm bookings idempotently, or cancel anytime.
          </p>
        </div>
        <button
          type="button"
          onClick={loadBookings}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium bg-navy-800 hover:bg-navy-700 text-slate-200 border border-indigo-500/25 self-start sm:self-auto"
        >
          <RefreshCw className="w-4 h-4 text-blue-400" />
          <span>Refresh</span>
        </button>
      </div>

      {error && (
        <AlertBanner
          type="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}
      {success && (
        <AlertBanner
          type="success"
          message={success}
          onDismiss={() => setSuccess(null)}
        />
      )}

      {loading ? (
        <div className="glass-card rounded-2xl p-8 animate-pulse h-48" />
      ) : (
        <>
          <section>
            <h2 className="text-sm font-semibold uppercase tracking-wider text-amber-300 mb-3">
              Active Holds ({activeHolds.length})
            </h2>
            {activeHolds.length === 0 ? (
              <div className="glass-card rounded-2xl p-6 text-sm text-slate-400">
                No active seat holds.{" "}
                <Link
                  to="/events"
                  className="text-violet-400 hover:text-violet-300 font-medium"
                >
                  Browse events →
                </Link>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {activeHolds.map((hold) => {
                  const idemKey = getOrCreateHoldIdempotencyKey(hold.id);
                  const isBusy = busyId === hold.id;
                  return (
                    <div
                      key={hold.id}
                      className="glass-card rounded-2xl p-5 flex flex-col justify-between gap-4 border-amber-500/25"
                    >
                      <div>
                        <div className="flex items-start justify-between gap-2 mb-2">
                          <StatusBadge status={hold.status} />
                          <CountdownTimer
                            expiresAt={hold.expires_at}
                            serverTime={hold.server_time}
                            onExpire={() => {
                              clearHoldIdempotencyKey(hold.id);
                              loadBookings();
                            }}
                          />
                        </div>
                        <Link
                          to={`/events/${hold.event_id}`}
                          className="text-lg font-bold text-white hover:text-violet-200"
                        >
                          {hold.event_title ?? "Event"}
                        </Link>
                        <div className="mt-2 space-y-1 text-xs text-slate-300">
                          <div className="flex items-center gap-2">
                            <Ticket className="w-3.5 h-3.5 text-amber-400" />
                            <span>{hold.seat_count} seat(s) held</span>
                          </div>
                          <div className="flex items-center gap-2">
                            <MapPin className="w-3.5 h-3.5 text-blue-400" />
                            <span>{hold.event_venue ?? "Venue TBD"}</span>
                          </div>
                          <div className="flex items-center gap-2 text-slate-400">
                            <KeyRound className="w-3.5 h-3.5 text-violet-400" />
                            <span className="truncate font-mono">{idemKey}</span>
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-2 pt-2 border-t border-indigo-500/15">
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleConfirmHold(hold)}
                          className="flex-1 py-2 px-3 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 disabled:opacity-60 inline-flex items-center justify-center gap-1.5"
                        >
                          <ShieldCheck className="w-4 h-4" />
                          <span>{isBusy ? "Working..." : "Confirm"}</span>
                        </button>
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleReleaseHold(hold.id)}
                          className="py-2 px-3 rounded-xl text-sm font-medium text-slate-300 hover:text-rose-200 bg-navy-950/80 hover:bg-rose-500/15 border border-indigo-500/20 disabled:opacity-60 inline-flex items-center gap-1.5"
                        >
                          <Trash2 className="w-4 h-4" />
                          <span>Release</span>
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          <section>
            <h2 className="text-sm font-semibold uppercase tracking-wider text-blue-300 mb-3">
              Bookings ({bookings.length})
            </h2>
            {bookings.length === 0 ? (
              <div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-400">
                You haven&apos;t confirmed any bookings yet.
              </div>
            ) : (
              <div className="space-y-3">
                {bookings.map((booking) => {
                  const isBusy = busyId === booking.id;
                  return (
                    <div
                      key={booking.id}
                      className="glass-card rounded-2xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                    >
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2.5">
                          <StatusBadge status={booking.status} />
                          <span className="text-xs font-mono text-slate-400">
                            #{booking.id.slice(0, 8)}
                          </span>
                          <span className="text-xs text-slate-400">
                            · {booking.seat_count} seat(s)
                          </span>
                          {booking.event_price_cents !== null && (
                            <span className="text-xs text-blue-300 font-medium">
                              · {formatPrice(booking.event_price_cents * booking.seat_count)}
                            </span>
                          )}
                        </div>
                        <Link
                          to={`/events/${booking.event_id}`}
                          className="block text-lg font-bold text-white hover:text-violet-200"
                        >
                          {booking.event_title ?? "Event"}
                        </Link>
                        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
                          <span className="inline-flex items-center gap-1">
                            <Calendar className="w-3.5 h-3.5 text-violet-400" />
                            {formatEventDate(booking.event_starts_at)}
                          </span>
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="w-3.5 h-3.5 text-blue-400" />
                            {booking.event_venue ?? "Venue TBD"}
                          </span>
                          <span className="inline-flex items-center gap-1 font-mono">
                            <KeyRound className="w-3.5 h-3.5 text-indigo-400" />
                            {booking.idempotency_key}
                          </span>
                        </div>
                      </div>

                      {booking.status === "confirmed" ? (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleCancelBooking(booking)}
                          className="px-4 py-2 rounded-xl text-sm font-semibold text-rose-200 bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/35 disabled:opacity-60 inline-flex items-center justify-center gap-1.5 shrink-0 transition-all"
                        >
                          <XCircle className="w-4 h-4" />
                          <span>
                            {isBusy ? "Cancelling..." : "Cancel Booking"}
                          </span>
                        </button>
                      ) : (
                        <div className="text-xs text-slate-400 shrink-0">
                          Cancelled {formatEventDate(booking.cancelled_at)}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {pastHolds.length > 0 && (
            <section>
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-3">
                Hold History ({pastHolds.length})
              </h2>
              <div className="glass-card rounded-2xl divide-y divide-indigo-500/15">
                {pastHolds.slice(0, 8).map((hold) => (
                  <div
                    key={hold.id}
                    className="px-5 py-3 flex flex-wrap items-center justify-between gap-2 text-xs"
                  >
                    <div className="flex items-center gap-3">
                      <StatusBadge status={hold.status} />
                      <span className="font-medium text-slate-200">
                        {hold.event_title ?? "Event"}
                      </span>
                      <span className="text-slate-400">
                        ({hold.seat_count} seat{hold.seat_count > 1 ? "s" : ""})
                      </span>
                    </div>
                    <span className="text-slate-500">
                      {formatEventDate(hold.created_at)}
                    </span>
                  </div>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}

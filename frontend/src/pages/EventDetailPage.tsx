import {
  ArrowLeft,
  Calendar,
  CheckCircle2,
  KeyRound,
  Lock,
  MapPin,
  Minus,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  api,
  ApiError,
  clearHoldIdempotencyKey,
  getOrCreateHoldIdempotencyKey,
} from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { CountdownTimer } from "../components/CountdownTimer";
import { EventBanner } from "../components/EventBanner";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import type { Booking, EventItem, SeatHold } from "../types/api";
import { formatEventDate, formatPrice } from "../utils/format";

export function EventDetailPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const [searchParams] = useSearchParams();
  const { pushToast } = useToast();

  const initialSeatsParam = Number(searchParams.get("seats") || "1");
  const initialSeats =
    Number.isFinite(initialSeatsParam) && initialSeatsParam >= 1
      ? Math.min(50, Math.floor(initialSeatsParam))
      : 1;

  const [event, setEvent] = useState<EventItem | null>(null);
  const [activeHold, setActiveHold] = useState<SeatHold | null>(null);
  const [confirmedBooking, setConfirmedBooking] = useState<Booking | null>(null);
  const [seatCount, setSeatCount] = useState(initialSeats);

  const [loading, setLoading] = useState(true);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadState = useCallback(async () => {
    if (!eventId) {
      return;
    }
    try {
      const [ev, myData] = await Promise.all([
        api.getEvent(eventId),
        api.getMyBookings(),
      ]);
      setEvent(ev);
      const matchingActiveHold = myData.holds.find(
        (h) => h.event_id === eventId && h.status === "active"
      );
      setActiveHold(matchingActiveHold ?? null);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to load event details."
      );
    } finally {
      setLoading(false);
    }
  }, [eventId]);

  useEffect(() => {
    loadState();
  }, [loadState]);

  const maxSelectable = event
    ? Math.max(1, Math.min(50, event.availability.available_seats))
    : 1;

  useEffect(() => {
    if (event && seatCount > maxSelectable) {
      setSeatCount(maxSelectable);
    }
  }, [event, maxSelectable, seatCount]);

  useEffect(() => {
    const raw = Number(searchParams.get("seats") || "");
    if (Number.isFinite(raw) && raw >= 1) {
      const clamped = event
        ? Math.min(maxSelectable, Math.floor(raw))
        : Math.min(50, Math.floor(raw));
      setSeatCount(clamped);
    }
  }, [searchParams, event, maxSelectable]);

  const handleHoldSeats = async () => {
    if (!eventId) {
      return;
    }
    setError(null);
    setSuccess(null);
    setConfirmedBooking(null);
    setActionBusy(true);
    try {
      const hold = await api.createHold(eventId, seatCount);
      getOrCreateHoldIdempotencyKey(hold.id);
      setActiveHold(hold);
      setSuccess(
        `Held ${hold.seat_count} seat(s). Confirm before the countdown expires.`
      );
      await loadState();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not hold seats. Please refresh and try again."
      );
      await loadState();
    } finally {
      setActionBusy(false);
    }
  };

  const handleConfirmHold = async () => {
    if (!activeHold) {
      return;
    }
    setError(null);
    setSuccess(null);
    setActionBusy(true);
    const idempotencyKey = getOrCreateHoldIdempotencyKey(activeHold.id);
    try {
      const booking = await api.confirmHold(activeHold.id, idempotencyKey);
      clearHoldIdempotencyKey(activeHold.id);
      setConfirmedBooking(booking);
      setActiveHold(null);
      setSuccess(
        booking.idempotent_replay
          ? `Idempotent replay returned existing booking #${booking.id.slice(0, 8)}.`
          : `Booking confirmed! ${booking.seat_count} seat(s) locked in.`
      );
      await loadState();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Confirmation failed. You can safely retry with the same Idempotency-Key."
      );
      await loadState();
    } finally {
      setActionBusy(false);
    }
  };

  const handleReleaseHold = async () => {
    if (!activeHold) {
      return;
    }
    setError(null);
    setSuccess(null);
    setActionBusy(true);
    try {
      await api.releaseHold(activeHold.id);
      clearHoldIdempotencyKey(activeHold.id);
      setActiveHold(null);
      setSuccess("Hold released and seats returned to live inventory.");
      await loadState();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to release hold."
      );
      await loadState();
    } finally {
      setActionBusy(false);
    }
  };

  if (loading) {
    return (
      <div className="max-w-5xl mx-auto px-4 sm:px-6 py-10 space-y-6">
        <div className="h-48 rounded-2xl skeleton-shimmer" />
        <div className="h-72 rounded-2xl skeleton-shimmer" />
      </div>
    );
  }

  if (!event) {
    return (
      <div className="max-w-4xl mx-auto px-4 sm:px-6 py-12">
        <AlertBanner type="error" message={error || "Event not found."} />
        <Link
          to="/events"
          className="inline-flex items-center gap-2 mt-4 text-sm text-violet-300 hover:text-white"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to Events
        </Link>
      </div>
    );
  }

  const { available_seats, capacity, active_holds, confirmed_bookings } =
    event.availability;
  const activeIdempotencyKey = activeHold
    ? getOrCreateHoldIdempotencyKey(activeHold.id)
    : null;
  const quickSeatOptions = [1, 2, 4, 6].filter((n) => n <= maxSelectable);

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="flex items-center justify-between">
        <Link
          to="/events"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-300 hover:text-white transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Events</span>
        </Link>
        <button
          type="button"
          onClick={loadState}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-medium bg-navy-900 hover:bg-navy-800 text-slate-300 border border-indigo-500/25 transition-colors"
        >
          <RefreshCw className="w-3.5 h-3.5 text-blue-400" />
          <span>Sync Inventory</span>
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

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Details */}
        <div className="lg:col-span-7 glass-card rounded-3xl p-6 sm:p-7 space-y-6">
          <div className="group">
            <EventBanner
              event={event}
              heightClass="h-44"
              priceLabel={`${formatPrice(event.price_cents)} / seat`}
            />
          </div>

          <div>
            <div className="flex flex-wrap items-center gap-2.5 mb-3">
              <StatusBadge status={event.status} />
              {event.organiser_name && (
                <span className="text-xs text-slate-400">
                  Hosted by <strong className="text-slate-200">{event.organiser_name}</strong>
                </span>
              )}
            </div>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
              {event.title}
            </h1>
            <p className="mt-3 text-slate-300 text-sm leading-relaxed whitespace-pre-line">
              {event.description || "Join this event with real-time guaranteed seat locking."}
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 text-sm">
            <div className="p-3.5 rounded-2xl bg-navy-950/80 border border-indigo-500/20 flex items-start gap-3">
              <Calendar className="w-4 h-4 text-violet-400 mt-0.5 shrink-0" />
              <div>
                <div className="text-[11px] uppercase tracking-wider text-slate-400">
                  Date & Time
                </div>
                <div className="text-slate-100 font-medium mt-0.5">
                  {formatEventDate(event.starts_at)}
                </div>
              </div>
            </div>

            <div className="p-3.5 rounded-2xl bg-navy-950/80 border border-indigo-500/20 flex items-start gap-3">
              <MapPin className="w-4 h-4 text-blue-400 mt-0.5 shrink-0" />
              <div>
                <div className="text-[11px] uppercase tracking-wider text-slate-400">
                  Venue
                </div>
                <div className="text-slate-100 font-medium mt-0.5">
                  {event.venue}
                </div>
              </div>
            </div>
          </div>

          <div className="pt-4 border-t border-indigo-500/20 space-y-4">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Live Inventory Reconciliation
            </h2>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
              <div className="p-3 rounded-2xl bg-navy-950/80 border border-indigo-500/15">
                <div className="text-xl font-extrabold text-white tabular-nums">
                  {capacity}
                </div>
                <div className="text-[11px] text-slate-400">Capacity</div>
              </div>
              <div className="p-3 rounded-2xl bg-navy-950/80 border border-emerald-500/20">
                <div className="text-xl font-extrabold text-emerald-300 tabular-nums">
                  {available_seats}
                </div>
                <div className="text-[11px] text-slate-400">Available</div>
              </div>
              <div className="p-3 rounded-2xl bg-navy-950/80 border border-amber-500/20">
                <div className="text-xl font-extrabold text-amber-300 tabular-nums">
                  {active_holds}
                </div>
                <div className="text-[11px] text-slate-400">Active Holds</div>
              </div>
              <div className="p-3 rounded-2xl bg-navy-950/80 border border-blue-500/20">
                <div className="text-xl font-extrabold text-blue-300 tabular-nums">
                  {confirmed_bookings}
                </div>
                <div className="text-[11px] text-slate-400">Confirmed</div>
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="w-full h-2.5 rounded-full bg-navy-950 overflow-hidden flex border border-indigo-500/15">
                <div
                  className="h-full bg-blue-500 transition-all duration-500"
                  style={{
                    width: `${capacity > 0 ? (confirmed_bookings / capacity) * 100 : 0}%`,
                  }}
                />
                <div
                  className="h-full bg-amber-400 transition-all duration-500"
                  style={{
                    width: `${capacity > 0 ? (active_holds / capacity) * 100 : 0}%`,
                  }}
                />
                <div
                  className="h-full bg-emerald-500/55 transition-all duration-500"
                  style={{
                    width: `${capacity > 0 ? (available_seats / capacity) * 100 : 0}%`,
                  }}
                />
              </div>
              <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-400">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-blue-500" />
                  Confirmed
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-amber-400" />
                  Held
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-emerald-500/70" />
                  Available
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Right Checkout / Hold Panel */}
        <div className="lg:col-span-5 glass-card rounded-3xl p-6 flex flex-col justify-between border-violet-500/30 h-fit sticky top-20 space-y-5">
          {/* 3-step checkout progress */}
          <div className="grid grid-cols-3 gap-1.5 text-[10px] font-semibold">
            <div
              className={`px-2 py-1.5 rounded-lg text-center border ${
                !activeHold && !confirmedBooking
                  ? "bg-violet-600/25 border-violet-400/50 text-white"
                  : "bg-navy-950/75 border-indigo-500/15 text-slate-400"
              }`}
            >
              1. Select
            </div>
            <div
              className={`px-2 py-1.5 rounded-lg text-center border ${
                activeHold
                  ? "bg-amber-500/20 border-amber-400/50 text-amber-200"
                  : "bg-navy-950/75 border-indigo-500/15 text-slate-400"
              }`}
            >
              2. 2-Min Hold
            </div>
            <div
              className={`px-2 py-1.5 rounded-lg text-center border ${
                confirmedBooking
                  ? "bg-emerald-500/20 border-emerald-400/50 text-emerald-200"
                  : "bg-navy-950/75 border-indigo-500/15 text-slate-400"
              }`}
            >
              3. Confirmed
            </div>
          </div>

          {activeHold ? (
            <div className="animate-fade-slide-up">
              <div className="space-y-2 mb-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold uppercase tracking-wider text-amber-300">
                    Active Seat Hold
                  </span>
                </div>
                <CountdownTimer
                  expiresAt={activeHold.expires_at}
                  serverTime={activeHold.server_time}
                  showProgress
                  onExpire={() => {
                    clearHoldIdempotencyKey(activeHold.id);
                    pushToast(
                      "info",
                      "Seat hold expired—inventory refreshed."
                    );
                    loadState();
                  }}
                />
              </div>

              <div className="p-4 rounded-2xl bg-navy-950/90 border border-amber-500/30 mb-4 space-y-2.5">
                <div className="flex items-baseline justify-between">
                  <span className="text-xs text-slate-400">Seats Reserved</span>
                  <span className="text-2xl font-extrabold text-white tabular-nums">
                    {activeHold.seat_count}{" "}
                    <span className="text-xs font-normal text-slate-400">
                      seat(s)
                    </span>
                  </span>
                </div>
                <div className="flex items-baseline justify-between text-xs">
                  <span className="text-slate-400">Checkout Total</span>
                  <span className="font-bold text-blue-300">
                    {formatPrice(event.price_cents * activeHold.seat_count)}
                  </span>
                </div>
                <div className="pt-2.5 border-t border-indigo-500/15 flex items-center gap-1.5 text-[11px] text-slate-400">
                  <KeyRound className="w-3.5 h-3.5 text-violet-400 shrink-0" />
                  <span className="truncate font-mono">
                    Key: {activeIdempotencyKey}
                  </span>
                </div>
              </div>

              <div className="space-y-2.5">
                <button
                  type="button"
                  disabled={actionBusy}
                  onClick={handleConfirmHold}
                  className="w-full py-3 px-4 rounded-xl font-semibold text-white bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 disabled:opacity-60 flex items-center justify-center gap-2 shadow-lg shadow-emerald-900/35 transition-all"
                >
                  <ShieldCheck className="w-4 h-4" />
                  <span>
                    {actionBusy ? "Confirming..." : "Confirm Booking"}
                  </span>
                </button>

                <button
                  type="button"
                  disabled={actionBusy}
                  onClick={handleReleaseHold}
                  className="w-full py-2.5 px-4 rounded-xl text-sm font-medium text-slate-300 hover:text-rose-200 bg-navy-950/85 hover:bg-rose-500/15 border border-indigo-500/20 hover:border-rose-500/35 disabled:opacity-60 flex items-center justify-center gap-2 transition-all"
                >
                  <Trash2 className="w-4 h-4" />
                  <span>Release Hold</span>
                </button>
              </div>
            </div>
          ) : (
            <div>
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-bold text-white">Reserve Seats</h2>
                <Lock className="w-4 h-4 text-violet-400" />
              </div>
              <p className="text-xs text-slate-400 mt-1">
                Locks seats exclusively in PostgreSQL for 2 minutes while you confirm.
              </p>

              <div className="mt-5">
                <label
                  htmlFor="seat-qty"
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-2"
                >
                  Seat Quantity
                </label>
                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    disabled={seatCount <= 1 || actionBusy}
                    onClick={() => setSeatCount((c) => Math.max(1, c - 1))}
                    className="w-10 h-10 rounded-xl bg-navy-950 border border-indigo-500/25 flex items-center justify-center text-slate-200 hover:border-violet-500 disabled:opacity-40"
                    aria-label="Decrease seats"
                  >
                    <Minus className="w-4 h-4" />
                  </button>
                  <input
                    id="seat-qty"
                    type="number"
                    min={1}
                    max={maxSelectable}
                    value={seatCount}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      if (!Number.isNaN(val)) {
                        setSeatCount(Math.max(1, Math.min(maxSelectable, val)));
                      }
                    }}
                    className="w-20 text-center py-2 rounded-xl bg-navy-950 border border-indigo-500/25 text-white font-bold tabular-nums focus:outline-none focus:border-violet-500"
                  />
                  <button
                    type="button"
                    disabled={seatCount >= maxSelectable || actionBusy}
                    onClick={() =>
                      setSeatCount((c) => Math.min(maxSelectable, c + 1))
                    }
                    className="w-10 h-10 rounded-xl bg-navy-950 border border-indigo-500/25 flex items-center justify-center text-slate-200 hover:border-violet-500 disabled:opacity-40"
                    aria-label="Increase seats"
                  >
                    <Plus className="w-4 h-4" />
                  </button>
                </div>

                {quickSeatOptions.length > 1 && available_seats > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {quickSeatOptions.map((qty) => (
                      <button
                        key={qty}
                        type="button"
                        onClick={() => setSeatCount(qty)}
                        className={`px-2.5 py-1 rounded-lg text-xs font-semibold border transition-all ${
                          seatCount === qty
                            ? "bg-violet-600/30 border-violet-400 text-white"
                            : "bg-navy-950/70 border-indigo-500/20 text-slate-400 hover:text-white"
                        }`}
                      >
                        {qty} {qty === 1 ? "seat" : "seats"}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="mt-5 p-4 rounded-2xl bg-navy-950/80 border border-indigo-500/15 flex items-center justify-between text-sm">
                <span className="text-slate-400">Estimated Total</span>
                <span className="text-lg font-bold text-white">
                  {formatPrice(event.price_cents * seatCount)}
                </span>
              </div>

              <button
                type="button"
                disabled={
                  actionBusy ||
                  available_seats < 1 ||
                  event.status !== "published"
                }
                onClick={handleHoldSeats}
                className="w-full mt-5 py-3 px-4 rounded-xl font-semibold text-white bg-gradient-to-r from-violet-600 via-indigo-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 disabled:opacity-50 disabled:cursor-not-allowed shadow-lg shadow-violet-700/30 transition-all"
              >
                {event.status !== "published"
                  ? "Event Cancelled"
                  : available_seats < 1
                    ? "Sold Out"
                    : actionBusy
                      ? "Locking Seats..."
                      : `Hold ${seatCount} Seat${seatCount > 1 ? "s" : ""}`}
              </button>
            </div>
          )}

          {confirmedBooking && (
            <div className="mt-5 pt-5 border-t border-indigo-500/20 animate-check-pop">
              <div className="p-4 rounded-2xl bg-emerald-500/12 border border-emerald-400/35 text-xs text-emerald-100 space-y-2">
                <div className="flex items-center gap-2 font-bold text-sm text-emerald-300">
                  <CheckCircle2 className="w-5 h-5" />
                  <span>Confirmed Booking</span>
                </div>
                <div className="font-mono text-[11px] text-emerald-200/90">
                  ID: {confirmedBooking.id}
                </div>
                <div className="text-[11px] text-slate-300">
                  {confirmedBooking.seat_count} seat(s) confirmed · Key: {confirmedBooking.idempotency_key}
                </div>
                <Link
                  to="/bookings"
                  className="inline-flex items-center gap-1 mt-1 font-semibold underline text-white"
                >
                  View in My Bookings →
                </Link>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

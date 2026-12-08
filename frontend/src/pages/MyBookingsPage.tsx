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
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  api,
  ApiError,
  clearHoldIdempotencyKey,
  getOrCreateHoldIdempotencyKey,
} from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { CountdownTimer } from "../components/CountdownTimer";
import { FairQueueEntryCard } from "../components/FairQueueCard";
import { StatusBadge } from "../components/StatusBadge";
import { useHoldActions } from "../hooks/useHoldActions";
import { useWaitlistActions } from "../hooks/useWaitlistActions";
import type { Booking, SeatHold, WaitlistEntry } from "../types/api";
import { formatEventDate, formatPrice } from "../utils/format";

type BookingTab = "all" | "holds" | "upcoming" | "previous" | "cancelled";

export function MyBookingsPage() {
  const { confirmHoldAction, releaseHoldAction } = useHoldActions();
  const { acceptOfferAction, declineOfferAction, leaveWaitlistAction } =
    useWaitlistActions();
  const [holds, setHolds] = useState<SeatHold[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [waitlist, setWaitlist] = useState<WaitlistEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<BookingTab>("all");
  const [cancelTarget, setCancelTarget] = useState<Booking | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadBookings = useCallback(async () => {
    try {
      const [data, wlData] = await Promise.all([
        api.getMyBookings(),
        api.getMyWaitlist(),
      ]);
      setHolds(data.holds);
      setBookings(data.bookings);
      setWaitlist(wlData);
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
    const result = await confirmHoldAction(hold);
    if (result.data) {
      setSuccess(result.message);
    } else {
      setError(result.error);
    }
    await loadBookings();
    setBusyId(null);
  };

  const handleReleaseHold = async (holdId: string) => {
    setError(null);
    setSuccess(null);
    setBusyId(holdId);
    const result = await releaseHoldAction(holdId);
    if (result.data) {
      setSuccess(result.message);
    } else {
      setError(result.error);
    }
    await loadBookings();
    setBusyId(null);
  };

  const handleAcceptWaitlist = async (entry: WaitlistEntry) => {
    setError(null);
    setSuccess(null);
    setBusyId(entry.id);
    const res = await acceptOfferAction(entry);
    if (res.data) setSuccess(res.message);
    else setError(res.error);
    await loadBookings();
    setBusyId(null);
  };

  const handleDeclineWaitlist = async (entryId: string) => {
    setError(null);
    setSuccess(null);
    setBusyId(entryId);
    const res = await declineOfferAction(entryId);
    if (res.data) setSuccess(res.message);
    else setError(res.error);
    await loadBookings();
    setBusyId(null);
  };

  const handleLeaveWaitlist = async (entryId: string) => {
    setError(null);
    setSuccess(null);
    setBusyId(entryId);
    const res = await leaveWaitlistAction(entryId);
    if (res.data) setSuccess(res.message);
    else setError(res.error);
    await loadBookings();
    setBusyId(null);
  };

  const confirmCancelBooking = async () => {
    if (!cancelTarget) {
      return;
    }
    const target = cancelTarget;
    setError(null);
    setSuccess(null);
    setBusyId(target.id);
    try {
      await api.cancelBooking(target.id);
      setSuccess(
        `Cancelled booking for ${target.event_title ?? "event"}. ${target.seat_count} seat(s) restored to live availability.`
      );
      setCancelTarget(null);
      await loadBookings();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to cancel booking."
      );
      setCancelTarget(null);
      await loadBookings();
    } finally {
      setBusyId(null);
    }
  };

  const nowMs = Date.now();
  const activeHolds = useMemo(
    () => holds.filter((h) => h.status === "active"),
    [holds]
  );
  const pastHolds = useMemo(
    () => holds.filter((h) => h.status !== "active"),
    [holds]
  );
  const upcomingBookings = useMemo(
    () =>
      bookings.filter(
        (b) =>
          b.status === "confirmed" &&
          (!b.event_starts_at || Date.parse(b.event_starts_at) >= nowMs)
      ),
    [bookings, nowMs]
  );
  const previousBookings = useMemo(
    () =>
      bookings.filter(
        (b) =>
          b.status === "confirmed" &&
          b.event_starts_at !== null &&
          Date.parse(b.event_starts_at) < nowMs
      ),
    [bookings, nowMs]
  );
  const cancelledBookings = useMemo(
    () => bookings.filter((b) => b.status === "cancelled"),
    [bookings]
  );

  const confirmedSummary = useMemo(() => {
    const confirmed = bookings.filter((b) => b.status === "confirmed");
    const seats = confirmed.reduce((sum, b) => sum + b.seat_count, 0);
    const spendCents = confirmed.reduce(
      (sum, b) => sum + b.seat_count * (b.event_price_cents ?? 0),
      0
    );
    return { count: confirmed.length, seats, spendCents };
  }, [bookings]);

  const displayedBookings = useMemo(() => {
    if (activeTab === "upcoming") return upcomingBookings;
    if (activeTab === "previous") return previousBookings;
    if (activeTab === "cancelled") return cancelledBookings;
    if (activeTab === "holds") return [];
    return bookings;
  }, [
    activeTab,
    bookings,
    upcomingBookings,
    previousBookings,
    cancelledBookings,
  ]);

  const tabs: Array<{ id: BookingTab; label: string; count: number }> = [
    { id: "all", label: "All", count: bookings.length + activeHolds.length },
    { id: "holds", label: "Active Holds", count: activeHolds.length },
    { id: "upcoming", label: "Upcoming", count: upcomingBookings.length },
    { id: "previous", label: "Previous", count: previousBookings.length },
    { id: "cancelled", label: "Cancelled", count: cancelledBookings.length },
  ];

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-white tracking-tight">
            My Bookings
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Track active holds, upcoming tickets, past attendance, and cancellations.
          </p>
        </div>
        <button
          type="button"
          onClick={loadBookings}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium bg-navy-900 hover:bg-navy-800 text-slate-200 border border-indigo-500/25 self-start sm:self-auto transition-colors"
        >
          <RefreshCw className="w-4 h-4 text-blue-400" />
          <span>Refresh</span>
        </button>
      </div>

      {/* Summary Strip */}
      {!loading && (
        <div className="grid grid-cols-3 gap-3 text-center">
          <div className="glass-card rounded-2xl px-3 py-2.5">
            <div className="text-lg font-extrabold text-emerald-300 tabular-nums">
              {confirmedSummary.seats}
            </div>
            <div className="text-[11px] text-slate-400">Confirmed Seats</div>
          </div>
          <div className="glass-card rounded-2xl px-3 py-2.5">
            <div className="text-lg font-extrabold text-amber-300 tabular-nums">
              {activeHolds.length}
            </div>
            <div className="text-[11px] text-slate-400">Active Holds</div>
          </div>
          <div className="glass-card rounded-2xl px-3 py-2.5">
            <div className="text-lg font-extrabold text-white tabular-nums">
              {formatPrice(confirmedSummary.spendCents)}
            </div>
            <div className="text-[11px] text-slate-400">Total Booked</div>
          </div>
        </div>
      )}

      {/* Filter Tabs */}
      <div className="flex flex-wrap items-center gap-2">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={`shrink-0 inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
              activeTab === tab.id
                ? "bg-gradient-to-r from-violet-600 to-blue-600 text-white shadow-md shadow-violet-900/30"
                : "bg-navy-900/80 text-slate-300 hover:text-white border border-indigo-500/20"
            }`}
          >
            <span>{tab.label}</span>
            <span className="px-1.5 py-0.5 rounded-md bg-black/25 text-[10px] tabular-nums">
              {tab.count}
            </span>
          </button>
        ))}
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
        <div className="space-y-4">
          <div className="h-36 rounded-2xl skeleton-shimmer" />
          <div className="h-36 rounded-2xl skeleton-shimmer" />
        </div>
      ) : (
        <>
          {(activeTab === "all" || activeTab === "holds") && (
            <section className="space-y-3">
              <h2 className="text-xs font-bold uppercase tracking-wider text-amber-300">
                Active Seat Holds ({activeHolds.length})
              </h2>
              {activeHolds.length === 0 ? (
                <div className="glass-card rounded-2xl p-6 text-sm text-slate-400">
                  No active seat holds.{" "}
                  <Link
                    to="/events"
                    className="text-violet-300 hover:text-white font-semibold"
                  >
                    Explore events →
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
                        className="glass-card-hover rounded-2xl p-5 flex flex-col justify-between gap-4 border-amber-500/30"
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
                            <div className="flex flex-wrap items-center gap-1.5">
                              <Ticket className="w-3.5 h-3.5 text-amber-400 shrink-0" />
                              <span>{hold.seat_count} seat(s) held</span>
                              {hold.seat_labels && hold.seat_labels.length > 0 ? (
                                hold.seat_labels.map((lbl) => (
                                  <span
                                    key={lbl}
                                    className="px-1.5 py-0.5 rounded font-mono text-[10px] font-semibold bg-amber-500/20 text-amber-200 border border-amber-400/35"
                                  >
                                    {lbl}
                                  </span>
                                ))
                              ) : (
                                <span className="text-[10px] text-slate-400">
                                  · General Admission
                                </span>
                              )}
                            </div>
                            <div className="flex items-center gap-2">
                              <MapPin className="w-3.5 h-3.5 text-blue-400" />
                              <span>{hold.event_venue ?? "Venue TBD"}</span>
                            </div>
                            <div className="flex items-center gap-2 text-slate-400">
                              <KeyRound className="w-3.5 h-3.5 text-violet-400" />
                              <span className="truncate font-mono">
                                {idemKey}
                              </span>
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
          )}

          {waitlist.length > 0 && (
            <section className="space-y-3 pt-2">
              <h2 className="text-xs font-bold uppercase tracking-wider text-violet-300">
                FairQueue Waiting List & Offers ({waitlist.length})
              </h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {waitlist.map((entry) => (
                  <FairQueueEntryCard
                    key={entry.id}
                    entry={entry}
                    busy={busyId === entry.id}
                    onAccept={handleAcceptWaitlist}
                    onDecline={handleDeclineWaitlist}
                    onLeave={handleLeaveWaitlist}
                    onExpire={loadBookings}
                  />
                ))}
              </div>
            </section>
          )}

          {activeTab !== "holds" && (
            <section className="space-y-3">
              <h2 className="text-xs font-bold uppercase tracking-wider text-blue-300">
                {activeTab === "all"
                  ? `All Bookings (${displayedBookings.length})`
                  : `${tabs.find((t) => t.id === activeTab)?.label} Bookings (${displayedBookings.length})`}
              </h2>
              {displayedBookings.length === 0 ? (
                <div className="glass-card rounded-2xl p-10 text-center space-y-2">
                  <Ticket className="w-10 h-10 text-indigo-400 mx-auto opacity-80" />
                  <div className="text-white font-semibold">
                    No bookings in this view
                  </div>
                  <p className="text-xs text-slate-400">
                    Reserve seats on an upcoming event to see your confirmed tickets here.
                  </p>
                </div>
              ) : (
                <div className="space-y-3">
                  {displayedBookings.map((booking) => {
                    const isBusy = busyId === booking.id;
                    return (
                      <div
                        key={booking.id}
                        className="glass-card-hover rounded-2xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                      >
                        <div className="space-y-1.5">
                          <div className="flex flex-wrap items-center gap-2.5">
                            <StatusBadge status={booking.status} />
                            {booking.idempotency_key.startsWith("demo-seed-") && (
                              <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider bg-indigo-500/20 text-indigo-200 border border-indigo-400/30">
                                Demo
                              </span>
                            )}
                            <span className="text-xs font-mono text-slate-400">
                              Ref #{booking.id.slice(0, 8)}
                            </span>
                            <span className="text-xs text-slate-300 font-medium whitespace-nowrap">
                              · {booking.seat_count} seat(s)
                            </span>
                            {booking.seat_labels && booking.seat_labels.length > 0 ? (
                              <span className="inline-flex flex-wrap items-center gap-1">
                                {booking.seat_labels.map((lbl) => (
                                  <span
                                    key={lbl}
                                    className="px-1.5 py-0.5 rounded font-mono text-[10px] font-semibold bg-violet-500/20 text-violet-200 border border-violet-400/35"
                                  >
                                    {lbl}
                                  </span>
                                ))}
                              </span>
                            ) : (
                              <span className="px-2 py-0.5 rounded-full text-[10px] font-medium bg-slate-500/15 text-slate-300 border border-slate-500/25">
                                General Admission
                              </span>
                            )}
                            {booking.event_price_cents !== null && (
                              <span className="text-xs text-blue-300 font-semibold whitespace-nowrap">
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
                              Event: {formatEventDate(booking.event_starts_at)}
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
                          <div className="text-[11px] text-slate-500">
                            Booked on {formatEventDate(booking.created_at)}
                          </div>
                        </div>

                        {booking.status === "confirmed" ? (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => setCancelTarget(booking)}
                            className="px-4 py-2 rounded-xl text-sm font-semibold text-rose-200 bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/35 disabled:opacity-60 inline-flex items-center justify-center gap-1.5 shrink-0 transition-all"
                          >
                            <XCircle className="w-4 h-4" />
                            <span>
                              {isBusy ? "Cancelling..." : "Cancel Booking"}
                            </span>
                          </button>
                        ) : (
                          <div className="text-xs text-rose-300/80 shrink-0">
                            Cancelled {formatEventDate(booking.cancelled_at)}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          )}

          {activeTab === "all" && pastHolds.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-xs font-bold uppercase tracking-wider text-slate-400">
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

      <ConfirmDialog
        open={cancelTarget !== null}
        title="Cancel Confirmed Booking?"
        description={
          cancelTarget
            ? `Are you sure you want to cancel your booking (#${cancelTarget.id.slice(
                0,
                8
              )}) for "${cancelTarget.event_title ?? "this event"}" (${
                cancelTarget.seat_count
              } seat(s))? Those seats will immediately be released back to live inventory.`
            : ""
        }
        confirmLabel="Confirm Cancellation"
        busy={cancelTarget !== null && busyId === cancelTarget.id}
        onConfirm={confirmCancelBooking}
        onCancel={() => setCancelTarget(null)}
      />
    </div>
  );
}

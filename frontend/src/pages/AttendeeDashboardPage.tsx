import {
  ArrowRight,
  Calendar,
  Clock,
  Compass,
  ListOrdered,
  MapPin,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Ticket,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { AnimatedCounter } from "../components/AnimatedCounter";
import { CountdownTimer } from "../components/CountdownTimer";
import { EventBanner } from "../components/EventBanner";
import { FairQueueEntryCard } from "../components/FairQueueCard";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { useWaitlistActions } from "../hooks/useWaitlistActions";
import type { Booking, EventItem, SeatHold, WaitlistEntry } from "../types/api";
import { formatEventDate, formatPrice } from "../utils/format";
import { inferEventCategory } from "../utils/eventVisuals";

export function AttendeeDashboardPage() {
  const { user } = useAuth();
  const { acceptOfferAction, declineOfferAction, leaveWaitlistAction } =
    useWaitlistActions();
  const [events, setEvents] = useState<EventItem[]>([]);
  const [holds, setHolds] = useState<SeatHold[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [waitlist, setWaitlist] = useState<WaitlistEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [wlBusyId, setWlBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setError(null);
    try {
      const [evData, myData, wlData] = await Promise.all([
        api.listEvents(false),
        api.getMyBookings(),
        api.getMyWaitlist(),
      ]);
      setEvents(evData);
      setHolds(myData.holds);
      setBookings(myData.bookings);
      setWaitlist(wlData);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to load your dashboard right now."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  const handleAcceptWaitlist = async (entry: WaitlistEntry) => {
    setError(null);
    setSuccess(null);
    setWlBusyId(entry.id);
    const res = await acceptOfferAction(entry);
    if (res.data) setSuccess(res.message);
    else setError(res.error);
    await loadDashboard();
    setWlBusyId(null);
  };

  const handleDeclineWaitlist = async (entryId: string) => {
    setError(null);
    setSuccess(null);
    setWlBusyId(entryId);
    const res = await declineOfferAction(entryId);
    if (res.data) setSuccess(res.message);
    else setError(res.error);
    await loadDashboard();
    setWlBusyId(null);
  };

  const handleLeaveWaitlist = async (entryId: string) => {
    setError(null);
    setSuccess(null);
    setWlBusyId(entryId);
    const res = await leaveWaitlistAction(entryId);
    if (res.data) setSuccess(res.message);
    else setError(res.error);
    await loadDashboard();
    setWlBusyId(null);
  };

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const activeHolds = useMemo(
    () => holds.filter((h) => h.status === "active"),
    [holds]
  );
  const confirmedBookings = useMemo(
    () => bookings.filter((b) => b.status === "confirmed"),
    [bookings]
  );
  const upcomingBookings = useMemo(() => {
    const now = Date.now();
    return confirmedBookings.filter(
      (b) => !b.event_starts_at || Date.parse(b.event_starts_at) >= now
    );
  }, [confirmedBookings]);

  const recommendedEvents = useMemo(
    () =>
      events
        .filter((ev) => ev.availability.available_seats > 0)
        .slice(0, 3),
    [events]
  );

  const categoryBreakdown = useMemo(() => {
    const eventMap = new Map(events.map((e) => [e.id, e]));
    const counts = new Map<string, number>();
    for (const b of confirmedBookings) {
      const ev = eventMap.get(b.event_id);
      const cat = ev
        ? inferEventCategory(ev).category
        : inferEventCategory({
            title: b.event_title ?? "",
            description: "",
            venue: b.event_venue ?? "",
          }).category;
      counts.set(cat, (counts.get(cat) ?? 0) + b.seat_count);
    }
    const entries = Array.from(counts.entries()).sort((a, b) => b[1] - a[1]);
    const totalSeats = entries.reduce((sum, [, s]) => sum + s, 0);
    return { entries, totalSeats };
  }, [confirmedBookings, events]);

  const totalConfirmedSeats = useMemo(
    () => confirmedBookings.reduce((sum, b) => sum + b.seat_count, 0),
    [confirmedBookings]
  );

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-8">
      {/* Welcome Hero */}
      <div className="relative overflow-hidden glass-card rounded-3xl p-6 sm:p-8 border-violet-500/30">
        <div className="absolute -right-12 -top-12 w-56 h-56 rounded-full bg-violet-600/20 blur-3xl pointer-events-none" />
        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div>
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-violet-500/15 text-violet-200 border border-violet-400/30 mb-3">
              <Sparkles className="w-3.5 h-3.5 text-violet-300" />
              <span>Every Seat Counts. Every Booking Matters.</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
              Welcome back, {user?.full_name}
            </h1>
            <p className="text-sm text-slate-300 mt-1 max-w-xl">
              Track your live seat holds, manage confirmed bookings, and discover available events backed by real-time PostgreSQL inventory.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <Link
              to="/events"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 shadow-lg shadow-violet-700/25 transition-all"
            >
              <Compass className="w-4 h-4" />
              <span>Explore Events</span>
            </Link>
            <Link
              to="/bookings"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-medium text-slate-200 bg-navy-950/80 hover:bg-navy-800 border border-indigo-500/25 transition-all"
            >
              <Ticket className="w-4 h-4 text-violet-300" />
              <span>My Bookings</span>
            </Link>
            <button
              type="button"
              onClick={loadDashboard}
              className="p-2.5 rounded-xl bg-navy-950/80 hover:bg-navy-800 border border-indigo-500/25 text-slate-300 hover:text-white transition-colors"
              aria-label="Refresh dashboard"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>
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

      {/* Animated KPI Cards */}
      {loading ? (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-28 rounded-2xl skeleton-shimmer" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="glass-card-hover rounded-2xl p-5 animate-fade-slide-up stagger-1">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Total Bookings</span>
              <Ticket className="w-4 h-4 text-violet-400" />
            </div>
            <div className="mt-2 text-3xl font-extrabold text-white">
              <AnimatedCounter value={bookings.length} />
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              {confirmedBookings.length} confirmed
            </div>
          </div>

          <div className="glass-card-hover rounded-2xl p-5 animate-fade-slide-up stagger-2">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Upcoming Bookings</span>
              <ShieldCheck className="w-4 h-4 text-emerald-400" />
            </div>
            <div className="mt-2 text-3xl font-extrabold text-emerald-300">
              <AnimatedCounter value={upcomingBookings.length} />
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              Ready for entry
            </div>
          </div>

          <div className="glass-card-hover rounded-2xl p-5 animate-fade-slide-up stagger-3">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Active Seat Holds</span>
              <Clock className="w-4 h-4 text-amber-400" />
            </div>
            <div className="mt-2 text-3xl font-extrabold text-amber-300">
              <AnimatedCounter value={activeHolds.length} />
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              {activeHolds.length > 0 ? "Awaiting confirmation" : "None pending"}
            </div>
          </div>

          <div className="glass-card-hover rounded-2xl p-5 animate-fade-slide-up stagger-4">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Available Events</span>
              <Calendar className="w-4 h-4 text-blue-400" />
            </div>
            <div className="mt-2 text-3xl font-extrabold text-blue-300">
              <AnimatedCounter
                value={events.filter((e) => e.availability.available_seats > 0).length}
              />
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              Live open seats
            </div>
          </div>
        </div>
      )}

      {/* Active Holds + Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 glass-card rounded-2xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold uppercase tracking-wider text-amber-300">
              Active Seat Holds
            </h2>
            <Link
              to="/bookings"
              className="text-xs text-violet-300 hover:text-white"
            >
              Manage →
            </Link>
          </div>
          {activeHolds.length === 0 ? (
            <div className="p-6 rounded-xl bg-navy-950/75 border border-indigo-500/15 text-center text-xs text-slate-400">
              No active holds. Select seats on an event to start a 2-minute hold.
            </div>
          ) : (
            <div className="space-y-3">
              {activeHolds.map((hold) => (
                <Link
                  key={hold.id}
                  to={`/events/${hold.event_id}`}
                  className="block p-4 rounded-xl bg-navy-950/85 border border-amber-500/30 hover:border-amber-400/60 transition-all"
                >
                  <div className="flex items-center justify-between gap-2 mb-1.5">
                    <span className="font-semibold text-sm text-white truncate">
                      {hold.event_title ?? "Event"}
                    </span>
                    <CountdownTimer
                      expiresAt={hold.expires_at}
                      serverTime={hold.server_time}
                      onExpire={loadDashboard}
                    />
                  </div>
                  <div className="text-xs text-slate-400">
                    {hold.seat_count} seat(s) · Click to confirm or release
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className="lg:col-span-7 glass-card rounded-2xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold uppercase tracking-wider text-blue-300">
              Recent Booking Activity
            </h2>
            <Link
              to="/bookings"
              className="text-xs text-violet-300 hover:text-white"
            >
              View All →
            </Link>
          </div>
          {bookings.length === 0 ? (
            <div className="p-6 rounded-xl bg-navy-950/75 border border-indigo-500/15 text-center text-xs text-slate-400">
              You have no bookings yet. Your confirmed and cancelled reservations will appear here.
            </div>
          ) : (
            <div className="space-y-2.5">
              {bookings.slice(0, 4).map((b) => (
                <div
                  key={b.id}
                  className="p-3.5 rounded-xl bg-navy-950/80 border border-indigo-500/15 flex flex-wrap items-center justify-between gap-3"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={b.status} />
                      {b.idempotency_key.startsWith("demo-seed-") && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider bg-indigo-500/20 text-indigo-200 border border-indigo-400/30">
                          Demo
                        </span>
                      )}
                      <span className="text-sm font-semibold text-white">
                        {b.event_title ?? "Event"}
                      </span>
                    </div>
                    <div className="text-xs text-slate-400 mt-1">
                      {b.seat_count} seat(s) · {formatEventDate(b.event_starts_at)} · Ref #{b.id.slice(0, 8)}
                    </div>
                  </div>
                  <Link
                    to={`/events/${b.event_id}`}
                    className="text-xs font-semibold text-violet-300 hover:text-white"
                  >
                    Details →
                  </Link>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* FairQueue Smart Waiting List & Offers */}
      {!loading && (
        <section className="glass-card rounded-2xl p-6 space-y-4 border-violet-500/25">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <ListOrdered className="w-5 h-5 text-violet-400" />
              <div>
                <h2 className="text-sm font-bold uppercase tracking-wider text-violet-200">
                  FairQueue — Smart Waiting List
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Live FIFO queue positions and limited-time priority seat offers
                </p>
              </div>
            </div>
            <Link
              to="/events"
              className="text-xs font-semibold text-violet-300 hover:text-white"
            >
              Explore Events →
            </Link>
          </div>

          {waitlist.length === 0 ? (
            <div className="p-5 rounded-xl bg-navy-950/75 border border-indigo-500/15 text-xs text-slate-400 text-center">
              You are not currently on any FairQueue waitlist. When an event or section fills up, join FairQueue on its event page for automatic FIFO promotion.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {waitlist.map((entry) => (
                <FairQueueEntryCard
                  key={entry.id}
                  entry={entry}
                  busy={wlBusyId === entry.id}
                  onAccept={handleAcceptWaitlist}
                  onDecline={handleDeclineWaitlist}
                  onLeave={handleLeaveWaitlist}
                  onExpire={loadDashboard}
                />
              ))}
            </div>
          )}
        </section>
      )}

      {/* Category Seat Breakdown (from real confirmed bookings) */}
      {!loading && categoryBreakdown.entries.length > 0 && (
        <section className="glass-card rounded-2xl p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold uppercase tracking-wider text-violet-300">
                Your Booked Seats by Category
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Live breakdown across {totalConfirmedSeats} confirmed seat(s) in PostgreSQL
              </p>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            {categoryBreakdown.entries.map(([cat, seats]) => {
              const pct =
                categoryBreakdown.totalSeats > 0
                  ? Math.round((seats / categoryBreakdown.totalSeats) * 100)
                  : 0;
              return (
                <div
                  key={cat}
                  className="p-3.5 rounded-xl bg-navy-950/80 border border-indigo-500/15 space-y-2"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-white">{cat}</span>
                    <span className="text-slate-300 tabular-nums">
                      {seats} seat(s) · {pct}%
                    </span>
                  </div>
                  <div className="w-full h-2 rounded-full bg-navy-900 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-violet-500 to-blue-500 transition-all duration-500"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Recommended Available Events */}
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-xl font-bold text-white">
              Recommended Available Events
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Live events from the catalog with open seats right now
            </p>
          </div>
          <Link
            to="/events"
            className="inline-flex items-center gap-1 text-sm font-semibold text-violet-300 hover:text-white"
          >
            <span>Browse all</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
        </div>

        {recommendedEvents.length === 0 ? (
          <div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-400">
            No events with open seats are published right now.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {recommendedEvents.map((ev) => (
              <Link
                key={ev.id}
                to={`/events/${ev.id}`}
                className="glass-card-hover rounded-2xl p-4 flex flex-col justify-between group"
              >
                <div>
                  <EventBanner
                    event={ev}
                    heightClass="h-32"
                    priceLabel={formatPrice(ev.price_cents)}
                  />
                  <h3 className="mt-3.5 text-base font-bold text-white group-hover:text-violet-200 transition-colors line-clamp-1">
                    {ev.title}
                  </h3>
                  <div className="mt-2 space-y-1 text-xs text-slate-400">
                    <div className="flex items-center gap-1.5">
                      <Calendar className="w-3.5 h-3.5 text-violet-400" />
                      <span>{formatEventDate(ev.starts_at)}</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <MapPin className="w-3.5 h-3.5 text-blue-400" />
                      <span className="truncate">{ev.venue}</span>
                    </div>
                  </div>
                </div>
                <div className="mt-4 pt-3 border-t border-indigo-500/15 flex items-center justify-between text-xs">
                  <span className="font-semibold text-emerald-300 tabular-nums">
                    {ev.availability.available_seats} seats left
                  </span>
                  <span className="font-semibold text-violet-300 group-hover:translate-x-0.5 transition-transform">
                    Reserve →
                  </span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

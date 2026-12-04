import { Calendar, MapPin, RefreshCw, Search, Sparkles, Users } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { useAuth } from "../context/AuthContext";
import type { EventItem } from "../types/api";
import { formatEventDate, formatPrice } from "../utils/format";

export function EventsPage() {
  const { user } = useAuth();
  const [events, setEvents] = useState<EventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  const fetchEvents = useCallback(async (isRefresh = false) => {
    if (isRefresh) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setError(null);
    try {
      const data = await api.listEvents(false);
      setEvents(data);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Failed to load events from the server."
      );
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    fetchEvents(false);
    const interval = window.setInterval(() => {
      fetchEvents(true);
    }, 15000);
    return () => window.clearInterval(interval);
  }, [fetchEvents]);

  const filteredEvents = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) {
      return events;
    }
    return events.filter(
      (ev) =>
        ev.title.toLowerCase().includes(q) ||
        ev.venue.toLowerCase().includes(q) ||
        ev.description.toLowerCase().includes(q)
    );
  }, [events, search]);

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-8">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-violet-500/15 border border-violet-500/30 text-violet-300 text-xs font-medium mb-3">
            <Sparkles className="w-3.5 h-3.5" />
            <span>Real-time PostgreSQL Inventory</span>
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-white">
            Upcoming Events
          </h1>
          <p className="text-slate-400 text-sm mt-1">
            Live availability automatically excludes expired seat holds.
          </p>
        </div>

        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search events or venues..."
              className="w-full sm:w-64 pl-10 pr-4 py-2 rounded-xl bg-navy-900/90 border border-indigo-500/25 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500"
            />
          </div>
          <button
            type="button"
            onClick={() => fetchEvents(true)}
            disabled={refreshing}
            className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl text-sm font-medium bg-navy-800 hover:bg-navy-700 text-slate-200 border border-indigo-500/25 transition-all disabled:opacity-60"
          >
            <RefreshCw
              className={`w-4 h-4 text-blue-400 ${refreshing ? "animate-spin" : ""}`}
            />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="mb-6">
          <AlertBanner
            type="error"
            message={error}
            onDismiss={() => setError(null)}
          />
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {[1, 2, 3].map((i) => (
            <div
              key={i}
              className="glass-card rounded-2xl p-6 animate-pulse h-64"
            />
          ))}
        </div>
      ) : filteredEvents.length === 0 ? (
        <div className="glass-card rounded-2xl p-12 text-center">
          <Calendar className="w-10 h-10 text-indigo-400 mx-auto mb-3 opacity-80" />
          <h2 className="text-lg font-semibold text-white">
            {search ? "No matching events found" : "No published events yet"}
          </h2>
          <p className="text-sm text-slate-400 mt-1 max-w-md mx-auto">
            {search
              ? "Try clearing your search filter or refreshing live availability."
              : user?.role === "organiser"
                ? "Create your first ticketed event from the Organiser Dashboard."
                : "Check back shortly for upcoming events from our organisers."}
          </p>
          {user?.role === "organiser" && !search && (
            <Link
              to="/organiser"
              className="inline-flex items-center gap-2 mt-5 px-4 py-2 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-violet-600 to-blue-600"
            >
              Open Organiser Dashboard
            </Link>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredEvents.map((event) => {
            const { available_seats, capacity, active_holds, confirmed_bookings } =
              event.availability;
            const occupancyPct = Math.min(
              100,
              Math.round(((active_holds + confirmed_bookings) / capacity) * 100)
            );
            const soldOut = available_seats <= 0;

            return (
              <div
                key={event.id}
                className="glass-card rounded-2xl p-6 flex flex-col justify-between hover:border-violet-500/45 transition-all group"
              >
                <div>
                  <div className="flex items-start justify-between gap-3 mb-3">
                    <span className="px-2.5 py-1 rounded-lg text-xs font-semibold bg-blue-500/15 text-blue-300 border border-blue-500/30">
                      {formatPrice(event.price_cents)}
                    </span>
                    <span
                      className={`px-2.5 py-1 rounded-lg text-xs font-semibold tabular-nums border ${
                        soldOut
                          ? "bg-rose-500/15 text-rose-300 border-rose-500/30"
                          : available_seats <= 5
                            ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                            : "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                      }`}
                    >
                      {soldOut ? "Sold Out" : `${available_seats} seats left`}
                    </span>
                  </div>

                  <h2 className="text-lg font-bold text-white group-hover:text-violet-200 transition-colors line-clamp-2">
                    {event.title}
                  </h2>
                  <p className="text-sm text-slate-400 mt-1.5 line-clamp-2 min-h-[2.5rem]">
                    {event.description || "No description provided."}
                  </p>

                  <div className="mt-4 space-y-1.5 text-xs text-slate-300">
                    <div className="flex items-center gap-2">
                      <Calendar className="w-3.5 h-3.5 text-violet-400 shrink-0" />
                      <span>{formatEventDate(event.starts_at)}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <MapPin className="w-3.5 h-3.5 text-blue-400 shrink-0" />
                      <span className="truncate">{event.venue}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <Users className="w-3.5 h-3.5 text-indigo-400 shrink-0" />
                      <span className="tabular-nums">
                        {confirmed_bookings} booked · {active_holds} held · {capacity} total
                      </span>
                    </div>
                  </div>
                </div>

                <div className="mt-5 pt-4 border-t border-indigo-500/15">
                  <div className="w-full h-1.5 rounded-full bg-navy-950 overflow-hidden mb-4">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-violet-500 to-blue-500 transition-all duration-300"
                      style={{ width: `${occupancyPct}%` }}
                    />
                  </div>
                  <Link
                    to={`/events/${event.id}`}
                    className={`w-full inline-flex items-center justify-center py-2.5 px-4 rounded-xl text-sm font-semibold transition-all ${
                      soldOut
                        ? "bg-navy-800 text-slate-300 hover:bg-navy-700 border border-indigo-500/20"
                        : "bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 text-white shadow-md shadow-violet-700/20"
                    }`}
                  >
                    {soldOut ? "View Availability" : "Select Seats"}
                  </Link>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

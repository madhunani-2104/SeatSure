import {
  Calendar,
  Filter,
  MapPin,
  RefreshCw,
  Search,
  Sparkles,
  Users,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { EventBanner } from "../components/EventBanner";
import { useAuth } from "../context/AuthContext";
import { useVisibilityInterval } from "../hooks/useVisibilityInterval";
import type { EventItem } from "../types/api";
import { inferEventCategory, type EventCategory } from "../utils/eventVisuals";
import { formatEventDate, formatPrice } from "../utils/format";

type SortKey = "soonest" | "most_seats" | "lowest_price";

const CATEGORIES: Array<"All" | EventCategory> = [
  "All",
  "Technology",
  "Conference",
  "Workshop",
  "Music & Arts",
  "Business",
  "Community",
];

export function EventsPage() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const initialCatParam = searchParams.get("category");
  const initialCategory: "All" | EventCategory =
    initialCatParam && CATEGORIES.includes(initialCatParam as EventCategory)
      ? (initialCatParam as EventCategory)
      : "All";

  const [events, setEvents] = useState<EventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<"All" | EventCategory>(
    initialCategory
  );
  const [availableOnly, setAvailableOnly] = useState(false);
  const [sortBy, setSortBy] = useState<SortKey>("soonest");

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
  }, [fetchEvents]);

  const refreshSilently = useCallback(() => {
    fetchEvents(true);
  }, [fetchEvents]);

  useVisibilityInterval(refreshSilently, 15000);

  const filteredEvents = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = events.filter((ev) => {
      if (availableOnly && ev.availability.available_seats <= 0) {
        return false;
      }
      if (category !== "All" && inferEventCategory(ev).category !== category) {
        return false;
      }
      if (!q) {
        return true;
      }
      return (
        ev.title.toLowerCase().includes(q) ||
        ev.venue.toLowerCase().includes(q) ||
        ev.description.toLowerCase().includes(q)
      );
    });

    return [...list].sort((a, b) => {
      if (sortBy === "most_seats") {
        return b.availability.available_seats - a.availability.available_seats;
      }
      if (sortBy === "lowest_price") {
        return a.price_cents - b.price_cents;
      }
      return Date.parse(a.starts_at) - Date.parse(b.starts_at);
    });
  }, [events, search, category, availableOnly, sortBy]);

  const totalOpenSeats = useMemo(
    () => events.reduce((sum, ev) => sum + ev.availability.available_seats, 0),
    [events]
  );
  const freeEventsCount = useMemo(
    () => events.filter((ev) => ev.price_cents === 0).length,
    [events]
  );

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-violet-500/15 border border-violet-500/30 text-violet-200 text-xs font-semibold mb-3">
            <Sparkles className="w-3.5 h-3.5 text-violet-300" />
            <span>Live PostgreSQL Seat Inventory</span>
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-white">
            Explore Events
          </h1>
          <p className="text-slate-400 text-sm mt-1">
            Every seat count reflects active holds, confirmed bookings, and automatic expiry in real time.
          </p>
        </div>

        <button
          type="button"
          onClick={() => fetchEvents(true)}
          disabled={refreshing}
          className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl text-sm font-medium bg-navy-900 hover:bg-navy-800 text-slate-200 border border-indigo-500/25 transition-all disabled:opacity-60 self-start md:self-auto"
        >
          <RefreshCw
            className={`w-4 h-4 text-blue-400 ${refreshing ? "animate-spin" : ""}`}
          />
          <span>Sync Live Seats</span>
        </button>
      </div>

      {/* Live Catalog Summary Strip */}
      {!loading && (
        <div className="grid grid-cols-3 gap-3 text-center">
          <div className="glass-card rounded-2xl px-3 py-2.5">
            <div className="text-lg font-extrabold text-white tabular-nums">
              {events.length}
            </div>
            <div className="text-[11px] text-slate-400">Published Events</div>
          </div>
          <div className="glass-card rounded-2xl px-3 py-2.5">
            <div className="text-lg font-extrabold text-emerald-300 tabular-nums">
              {totalOpenSeats}
            </div>
            <div className="text-[11px] text-slate-400">Open Seats</div>
          </div>
          <div className="glass-card rounded-2xl px-3 py-2.5">
            <div className="text-lg font-extrabold text-blue-300 tabular-nums">
              {freeEventsCount}
            </div>
            <div className="text-[11px] text-slate-400">Free Events</div>
          </div>
        </div>
      )}

      {/* Filter Bar */}
      <div className="glass-card rounded-2xl p-4 space-y-3.5">
        <div className="flex flex-col md:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search events or venues..."
              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <label className="inline-flex items-center gap-2 px-3 py-2 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-xs font-medium text-slate-200 cursor-pointer">
              <input
                type="checkbox"
                checked={availableOnly}
                onChange={(e) => setAvailableOnly(e.target.checked)}
                className="rounded accent-violet-500"
              />
              <span>Available Only</span>
            </label>

            <div className="inline-flex items-center gap-2 px-3 py-2 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-xs text-slate-300">
              <Filter className="w-3.5 h-3.5 text-violet-400" />
              <select
                aria-label="Sort events"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as SortKey)}
                className="bg-transparent text-white focus:outline-none"
              >
                <option value="soonest" className="bg-navy-900">
                  Soonest First
                </option>
                <option value="most_seats" className="bg-navy-900">
                  Most Seats Left
                </option>
                <option value="lowest_price" className="bg-navy-900">
                  Lowest Price
                </option>
              </select>
            </div>
          </div>
        </div>

        {/* Category Pills */}
        <div className="flex flex-wrap items-center gap-1.5">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setCategory(cat)}
              className={`shrink-0 px-3 py-1.5 rounded-full text-xs font-semibold transition-all ${
                category === cat
                  ? "bg-gradient-to-r from-violet-600 to-blue-600 text-white shadow-md shadow-violet-900/30"
                  : "bg-navy-950/75 text-slate-300 hover:text-white border border-indigo-500/20"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <AlertBanner
          type="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div key={i} className="h-80 rounded-2xl skeleton-shimmer" />
          ))}
        </div>
      ) : filteredEvents.length === 0 ? (
        <div className="glass-card rounded-2xl p-12 text-center animate-fade-slide-up">
          <Calendar className="w-11 h-11 text-indigo-400 mx-auto mb-3 opacity-80" />
          <h2 className="text-lg font-bold text-white">
            {search || category !== "All" || availableOnly
              ? "No matching events found"
              : "No published events yet"}
          </h2>
          <p className="text-sm text-slate-400 mt-1 max-w-md mx-auto">
            {search || category !== "All" || availableOnly
              ? "Try adjusting your search keywords or clearing category filters."
              : user?.role === "organiser"
                ? "Create your first ticketed event from the Organiser Hub."
                : "Check back shortly for upcoming events from our organisers."}
          </p>
          {user?.role === "organiser" && !search && category === "All" && (
            <Link
              to="/organiser"
              className="inline-flex items-center gap-2 mt-5 px-4 py-2.5 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-violet-600 to-blue-600"
            >
              Open Organiser Hub
            </Link>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredEvents.map((event, idx) => {
            const {
              available_seats,
              capacity,
              active_holds,
              confirmed_bookings,
            } = event.availability;
            const occupancyPct = Math.min(
              100,
              Math.round(((active_holds + confirmed_bookings) / capacity) * 100)
            );
            const soldOut = available_seats <= 0;

            return (
              <div
                key={event.id}
                className={`glass-card-hover rounded-2xl p-5 flex flex-col justify-between group animate-fade-slide-up stagger-${
                  (idx % 5) + 1
                }`}
              >
                <div>
                  <EventBanner
                    event={event}
                    priceLabel={formatPrice(event.price_cents)}
                  />

                  <div className="mt-4 flex items-center justify-between gap-2">
                    <span
                      className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold tabular-nums border ${
                        soldOut
                          ? "bg-rose-500/15 text-rose-300 border-rose-500/30"
                          : available_seats <= 5
                            ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                            : "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                      }`}
                    >
                      {soldOut ? "Sold Out" : `${available_seats} seats left`}
                    </span>
                    <span className="text-[11px] text-slate-400 tabular-nums flex items-center gap-1.5">
                      {(event.waitlist_waiting_count ?? 0) > 0 && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-violet-500/20 text-violet-200 border border-violet-400/35">
                          Waitlist ({event.waitlist_waiting_count})
                        </span>
                      )}
                      {event.seating_mode === "assigned" && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-indigo-500/15 text-indigo-200 border border-indigo-400/30">
                          Seat Map
                        </span>
                      )}
                      <span>{occupancyPct}% filled</span>
                    </span>
                  </div>

                  <h2 className="mt-2.5 text-lg font-bold text-white group-hover:text-violet-200 transition-colors line-clamp-2">
                    {event.title}
                  </h2>
                  <p className="text-xs text-slate-400 mt-1.5 line-clamp-2 min-h-[2rem]">
                    {event.description || "Guaranteed zero-oversell seating."}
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
                      className="h-full rounded-full bg-gradient-to-r from-violet-500 via-indigo-500 to-blue-500 transition-all duration-500"
                      style={{ width: `${occupancyPct}%` }}
                    />
                  </div>
                  <Link
                    to={`/events/${event.id}`}
                    className={`w-full inline-flex items-center justify-center py-2.5 px-4 rounded-xl text-sm font-semibold transition-all ${
                      soldOut
                        ? "bg-navy-800 text-slate-300 hover:bg-navy-700 border border-indigo-500/20"
                        : "bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 text-white shadow-md shadow-violet-700/25"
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

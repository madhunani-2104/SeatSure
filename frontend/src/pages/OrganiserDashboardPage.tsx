import {
  Activity,
  Ban,
  BarChart3,
  Calendar,
  Edit3,
  Grid3X3,
  Layers,
  PlusCircle,
  RefreshCw,
  ShieldCheck,
  Ticket,
  Users,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { AnimatedCounter } from "../components/AnimatedCounter";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { OrganiserInsightsSection } from "../components/OrganiserInsightsSection";
import { SeatMapPicker } from "../components/SeatMapPicker";
import { StatusBadge } from "../components/StatusBadge";
import type {
  EventItem,
  EventSeatMapResponse,
  EventSeatOut,
  OrganiserActivityItem,
  OrganiserInsightsResponse,
  SeatingMode,
} from "../types/api";
import {
  defaultDateTimeLocal,
  formatCurrency,
  formatEventDate,
  formatPrice,
  toDateTimeLocal,
} from "../utils/format";

export function OrganiserDashboardPage() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [activity, setActivity] = useState<OrganiserActivityItem[]>([]);
  const [insights, setInsights] = useState<OrganiserInsightsResponse | null>(null);
  const [insightsLoading, setInsightsLoading] = useState(false);
  const [insightFilters, setInsightFilters] = useState<{
    start_date?: string;
    end_date?: string;
    event_id?: string;
  }>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Create form state
  const [title, setTitle] = useState("");
  const [venue, setVenue] = useState("");
  const [startsAt, setStartsAt] = useState(defaultDateTimeLocal);
  const [capacity, setCapacity] = useState(50);
  const [priceUsd, setPriceUsd] = useState("25.00");
  const [seatingMode, setSeatingMode] = useState<SeatingMode>("general");
  const [layoutRows, setLayoutRows] = useState<string>("5");
  const [layoutCols, setLayoutCols] = useState<string>("10");
  const [description, setDescription] = useState("");
  const [creating, setCreating] = useState(false);

  // Seat map management modal state
  const [seatMapEvent, setSeatMapEvent] = useState<EventItem | null>(null);
  const [managedSeatMap, setManagedSeatMap] =
    useState<EventSeatMapResponse | null>(null);
  const [seatMapLoading, setSeatMapLoading] = useState(false);
  const [busySeatId, setBusySeatId] = useState<string | null>(null);
  const [cfgRows, setCfgRows] = useState<number>(5);
  const [cfgCols, setCfgCols] = useState<number>(8);

  // Edit modal state
  const [editingEvent, setEditingEvent] = useState<EventItem | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editVenue, setEditVenue] = useState("");
  const [editStartsAt, setEditStartsAt] = useState("");
  const [editCapacity, setEditCapacity] = useState(1);
  const [editPriceUsd, setEditPriceUsd] = useState("0.00");
  const [editDescription, setEditDescription] = useState("");

  // Cancel confirmation modal
  const [cancelTarget, setCancelTarget] = useState<EventItem | null>(null);
  const [statusFilter, setStatusFilter] = useState<"all" | "published" | "cancelled">("all");
  const [manageSearch, setManageSearch] = useState("");

  const loadMyEvents = useCallback(async () => {
    try {
      const [evData, actData, insightsData] = await Promise.all([
        api.listMyEvents(),
        api.listMyEventActivity(15),
        api.getMyInsights(insightFilters),
      ]);
      setEvents(evData);
      setActivity(actData);
      setInsights(insightsData);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Failed to load organiser events."
      );
    } finally {
      setLoading(false);
    }
  }, [insightFilters]);

  const handleApplyInsightFilters = useCallback(
    async (filters: {
      start_date?: string;
      end_date?: string;
      event_id?: string;
    }) => {
      setInsightFilters(filters);
      setInsightsLoading(true);
      try {
        const res = await api.getMyInsights(filters);
        setInsights(res);
      } catch (err) {
        setError(
          err instanceof ApiError
            ? err.message
            : "Failed to load filtered insights."
        );
      } finally {
        setInsightsLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    loadMyEvents();
  }, [loadMyEvents]);

  const metrics = useMemo(() => {
    return events.reduce(
      (acc, ev) => {
        acc.totalCapacity += ev.capacity;
        acc.availableSeats += ev.availability.available_seats;
        acc.activeHolds += ev.availability.active_holds;
        acc.confirmedBookings += ev.availability.confirmed_bookings;
        acc.confirmedRevenueCents +=
          ev.availability.confirmed_bookings * ev.price_cents;
        return acc;
      },
      {
        totalCapacity: 0,
        availableSeats: 0,
        activeHolds: 0,
        confirmedBookings: 0,
        confirmedRevenueCents: 0,
      }
    );
  }, [events]);

  const filteredManagedEvents = useMemo(() => {
    const q = manageSearch.trim().toLowerCase();
    return events.filter((ev) => {
      if (statusFilter !== "all" && ev.status !== statusFilter) return false;
      if (!q) return true;
      return (
        ev.title.toLowerCase().includes(q) ||
        ev.venue.toLowerCase().includes(q)
      );
    });
  }, [events, statusFilter, manageSearch]);

  const utilizationPct =
    metrics.totalCapacity > 0
      ? Math.round(
          ((metrics.confirmedBookings + metrics.activeHolds) /
            metrics.totalCapacity) *
            100
        )
      : 0;

  const handleCreateEvent = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);

    const parsedDate = new Date(startsAt);
    if (Number.isNaN(parsedDate.getTime())) {
      setError("Please select a valid event date and time.");
      return;
    }

    const parsedPrice = Math.round(Number.parseFloat(priceUsd || "0") * 100);
    if (Number.isNaN(parsedPrice) || parsedPrice < 0) {
      setError("Price must be a valid non-negative dollar amount.");
      return;
    }

    setCreating(true);
    try {
      const parsedRows =
        seatingMode === "assigned" && Number.parseInt(layoutRows, 10) > 0
          ? Number.parseInt(layoutRows, 10)
          : undefined;
      const parsedCols =
        seatingMode === "assigned" && Number.parseInt(layoutCols, 10) > 0
          ? Number.parseInt(layoutCols, 10)
          : undefined;
      const created = await api.createEvent({
        title: title.trim(),
        venue: venue.trim(),
        description: description.trim(),
        starts_at: parsedDate.toISOString(),
        capacity: Number(capacity),
        price_cents: parsedPrice,
        seating_mode: seatingMode,
        layout_rows: parsedRows,
        layout_cols: parsedCols,
      });
      setTitle("");
      setVenue("");
      setDescription("");
      setCapacity(50);
      setPriceUsd("25.00");
      setSeatingMode("general");
      setSuccess(`Created "${created.title}" with ${created.capacity} seats.`);
      await loadMyEvents();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Unable to create event."
      );
    } finally {
      setCreating(false);
    }
  };

  const openSeatMapModal = async (ev: EventItem) => {
    setSeatMapEvent(ev);
    setManagedSeatMap(null);
    setSeatMapLoading(true);
    setCfgRows(ev.layout_rows ?? 5);
    setCfgCols(ev.layout_cols ?? 8);
    try {
      const data = await api.getEventSeatMap(ev.id, 2);
      setManagedSeatMap(data);
      if (data.layout_rows) setCfgRows(data.layout_rows);
      if (data.layout_cols) setCfgCols(data.layout_cols);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load seat map."
      );
    } finally {
      setSeatMapLoading(false);
    }
  };

  const handleToggleManageSeat = async (seat: EventSeatOut) => {
    if (!seatMapEvent) return;
    setError(null);
    setBusySeatId(seat.id);
    try {
      await api.toggleEventSeatDisabled(
        seatMapEvent.id,
        seat.id,
        !seat.is_disabled
      );
      const updatedMap = await api.getEventSeatMap(seatMapEvent.id, 2);
      setManagedSeatMap(updatedMap);
      setSuccess(
        `Seat ${seat.seat_label} marked ${!seat.is_disabled ? "disabled" : "available"}.`
      );
      await loadMyEvents();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to update seat state."
      );
    } finally {
      setBusySeatId(null);
    }
  };

  const handleConfigureLayout = async (mode: SeatingMode) => {
    if (!seatMapEvent) return;
    setError(null);
    setBusyId(seatMapEvent.id);
    try {
      const updated = await api.configureSeatMap(seatMapEvent.id, {
        seating_mode: mode,
        layout_rows: mode === "assigned" ? cfgRows : undefined,
        layout_cols: mode === "assigned" ? cfgCols : undefined,
      });
      setManagedSeatMap(updated);
      setSeatMapEvent((prev) =>
        prev
          ? {
              ...prev,
              seating_mode: updated.seating_mode,
              layout_rows: updated.layout_rows,
              layout_cols: updated.layout_cols,
              capacity: updated.summary.enabled_seats,
            }
          : null
      );
      setSuccess(
        mode === "assigned"
          ? `Configured ${updated.layout_rows}×${updated.layout_cols} interactive seat map.`
          : "Switched event to General Admission seating."
      );
      await loadMyEvents();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Unable to configure seat map."
      );
    } finally {
      setBusyId(null);
    }
  };

  const openEditModal = (ev: EventItem) => {
    setEditingEvent(ev);
    setEditTitle(ev.title);
    setEditVenue(ev.venue);
    setEditStartsAt(toDateTimeLocal(ev.starts_at));
    setEditCapacity(ev.capacity);
    setEditPriceUsd((ev.price_cents / 100).toFixed(2));
    setEditDescription(ev.description);
  };

  const handleSaveEdit = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingEvent) return;
    setError(null);
    setSuccess(null);

    const parsedDate = new Date(editStartsAt);
    if (Number.isNaN(parsedDate.getTime())) {
      setError("Please select a valid event date and time.");
      return;
    }
    const parsedPrice = Math.round(Number.parseFloat(editPriceUsd || "0") * 100);
    if (Number.isNaN(parsedPrice) || parsedPrice < 0) {
      setError("Price must be a valid non-negative dollar amount.");
      return;
    }

    setBusyId(editingEvent.id);
    try {
      const updated = await api.updateEvent(editingEvent.id, {
        title: editTitle.trim(),
        venue: editVenue.trim(),
        starts_at: parsedDate.toISOString(),
        capacity: Number(editCapacity),
        price_cents: parsedPrice,
        description: editDescription.trim(),
      });
      setEditingEvent(null);
      setSuccess(`Updated "${updated.title}".`);
      await loadMyEvents();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to update event."
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleCancelEvent = async () => {
    if (!cancelTarget) return;
    setError(null);
    setSuccess(null);
    setBusyId(cancelTarget.id);
    try {
      await api.updateEvent(cancelTarget.id, { status: "cancelled" });
      setSuccess(`Cancelled "${cancelTarget.title}".`);
      setCancelTarget(null);
      await loadMyEvents();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to cancel event."
      );
      setCancelTarget(null);
    } finally {
      setBusyId(null);
    }
  };

  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset =
    circumference - (utilizationPct / 100) * circumference;

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-white tracking-tight">
            Organiser Hub
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Publish events, monitor live seat utilization analytics, and edit capacity safely.
          </p>
        </div>
        <button
          type="button"
          onClick={loadMyEvents}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium bg-navy-900 hover:bg-navy-800 text-slate-200 border border-indigo-500/25 self-start transition-colors"
        >
          <RefreshCw className="w-4 h-4 text-blue-400" />
          <span>Refresh Analytics</span>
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

      {/* 5 Animated KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        <div className="glass-card-hover rounded-2xl p-4 animate-fade-slide-up stagger-1">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Total Events</span>
            <Layers className="w-4 h-4 text-violet-400" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-white">
            <AnimatedCounter value={events.length} />
          </div>
        </div>

        <div className="glass-card-hover rounded-2xl p-4 animate-fade-slide-up stagger-2">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Total Capacity</span>
            <Users className="w-4 h-4 text-indigo-400" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-white">
            <AnimatedCounter value={metrics.totalCapacity} />
          </div>
        </div>

        <div className="glass-card-hover rounded-2xl p-4 animate-fade-slide-up stagger-3">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Available Seats</span>
            <Ticket className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-emerald-300">
            <AnimatedCounter value={metrics.availableSeats} />
          </div>
        </div>

        <div className="glass-card-hover rounded-2xl p-4 animate-fade-slide-up stagger-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Active Holds</span>
            <Activity className="w-4 h-4 text-amber-400" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-amber-300">
            <AnimatedCounter value={metrics.activeHolds} />
          </div>
        </div>

        <div className="glass-card-hover rounded-2xl p-4 animate-fade-slide-up stagger-5 col-span-2 sm:col-span-1 flex sm:block items-center justify-between">
          <div className="flex items-center justify-between gap-2 text-xs text-slate-400">
            <span>Confirmed Bookings</span>
            <ShieldCheck className="w-4 h-4 text-blue-400" />
          </div>
          <div className="sm:mt-2 text-2xl font-extrabold text-blue-300">
            <AnimatedCounter value={metrics.confirmedBookings} />
          </div>
        </div>
      </div>

      {/* Real-Data Analytics + Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 glass-card rounded-2xl p-6 space-y-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <BarChart3 className="w-5 h-5 text-violet-400" />
              <h2 className="text-base font-bold text-white">
                Live Seat Allocation Analytics
              </h2>
            </div>
            <div className="flex items-center gap-3 text-xs">
              <span className="font-semibold text-emerald-300 tabular-nums">
                {formatCurrency(metrics.confirmedRevenueCents)} confirmed rev
              </span>
              <span className="font-semibold text-indigo-300 tabular-nums">
                {utilizationPct}% committed
              </span>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row items-center gap-6">
            {/* SVG Utilization Ring */}
            <div className="relative w-28 h-28 shrink-0 flex items-center justify-center">
              <svg className="w-28 h-28 -rotate-90" viewBox="0 0 100 100">
                <circle
                  cx="50"
                  cy="50"
                  r={radius}
                  stroke="rgba(99,102,241,0.18)"
                  strokeWidth="10"
                  fill="none"
                />
                <circle
                  cx="50"
                  cy="50"
                  r={radius}
                  stroke="url(#seatSureGauge)"
                  strokeWidth="10"
                  strokeLinecap="round"
                  fill="none"
                  strokeDasharray={circumference}
                  strokeDashoffset={strokeDashoffset}
                  className="transition-all duration-700"
                />
                <defs>
                  <linearGradient id="seatSureGauge" x1="0" y1="0" x2="1" y2="1">
                    <stop offset="0%" stopColor="#8b5cf6" />
                    <stop offset="100%" stopColor="#3b82f6" />
                  </linearGradient>
                </defs>
              </svg>
              <div className="absolute text-center">
                <div className="text-xl font-extrabold text-white tabular-nums">
                  {utilizationPct}%
                </div>
                <div className="text-[10px] text-slate-400">Used</div>
              </div>
            </div>

            {/* Per-Event Stacked Allocation Bars */}
            <div className="flex-1 w-full space-y-3">
              {events.length === 0 ? (
                <p className="text-xs text-slate-400">
                  Publish an event to visualize per-event occupancy.
                </p>
              ) : (
                events.slice(0, 4).map((ev) => {
                  const confirmedW =
                    ev.capacity > 0
                      ? (ev.availability.confirmed_bookings / ev.capacity) * 100
                      : 0;
                  const heldW =
                    ev.capacity > 0
                      ? (ev.availability.active_holds / ev.capacity) * 100
                      : 0;
                  return (
                    <div key={ev.id} className="space-y-1">
                      <div className="flex items-center justify-between text-xs gap-2">
                        <span className="font-medium text-slate-200 truncate max-w-[50%]">
                          {ev.title}
                        </span>
                        <span className="text-slate-400 tabular-nums text-[11px]">
                          {ev.availability.confirmed_bookings} booked ·{" "}
                          {ev.availability.active_holds} held ·{" "}
                          {ev.availability.available_seats} open ·{" "}
                          <span className="text-emerald-300 font-semibold">
                            {formatCurrency(
                              ev.availability.confirmed_bookings * ev.price_cents
                            )}
                          </span>
                        </span>
                      </div>
                      <div className="w-full h-2.5 rounded-full bg-navy-950 overflow-hidden flex">
                        <div
                          className="h-full bg-blue-500 transition-all duration-500"
                          style={{ width: `${confirmedW}%` }}
                          title="Confirmed bookings"
                        />
                        <div
                          className="h-full bg-amber-400 transition-all duration-500"
                          style={{ width: `${heldW}%` }}
                          title="Active holds"
                        />
                      </div>
                    </div>
                  );
                })
              )}
              <div className="flex items-center gap-4 pt-1 text-[11px] text-slate-400">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-blue-500" />
                  Confirmed
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-amber-400" />
                  Active Holds
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-navy-950 border border-indigo-500/30" />
                  Available
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Recent Activity Feed */}
        <div className="lg:col-span-5 glass-card rounded-2xl p-6 space-y-4">
          <div className="flex items-center gap-2">
            <Activity className="w-5 h-5 text-blue-400" />
            <h2 className="text-base font-bold text-white">
              Recent Booking Activity
            </h2>
          </div>
          {activity.length === 0 ? (
            <div className="p-6 rounded-xl bg-navy-950/75 border border-indigo-500/15 text-center text-xs text-slate-400">
              No holds or bookings recorded across your events yet.
            </div>
          ) : (
            <div className="space-y-2.5 max-h-56 overflow-y-auto pr-1">
              {activity.slice(0, 8).map((item) => (
                <div
                  key={`${item.record_type}-${item.id}`}
                  className="p-3 rounded-xl bg-navy-950/80 border border-indigo-500/15 flex items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <div className="font-semibold text-white truncate">
                      {item.event_title}
                    </div>
                    <div className="text-[11px] text-slate-400">
                      {item.record_type === "booking"
                        ? "Booking"
                        : item.record_type === "waitlist"
                          ? "FairQueue Waitlist"
                          : "Seat Hold"}{" "}
                      · {item.seat_count} seat(s) · {formatEventDate(item.timestamp)}
                    </div>
                  </div>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase bg-indigo-500/20 text-indigo-200 border border-indigo-500/30 shrink-0">
                    {item.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <OrganiserInsightsSection
        insights={insights}
        events={events}
        loading={insightsLoading}
        onApplyFilters={handleApplyInsightFilters}
      />

      {/* Create Event + Manage Events */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 glass-card rounded-2xl p-6 h-fit">
          <div className="flex items-center gap-2 mb-5">
            <PlusCircle className="w-5 h-5 text-violet-400" />
            <h2 className="text-lg font-bold text-white">Create New Event</h2>
          </div>

          <form onSubmit={handleCreateEvent} className="space-y-4">
            <div>
              <label
                htmlFor="ev-title"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1"
              >
                Event Title
              </label>
              <input
                id="ev-title"
                type="text"
                required
                minLength={3}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Snovasys Tech Conference 2026"
                className="w-full px-3.5 py-2.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500"
              />
            </div>

            <div>
              <label
                htmlFor="ev-venue"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1"
              >
                Venue
              </label>
              <input
                id="ev-venue"
                type="text"
                required
                minLength={2}
                value={venue}
                onChange={(e) => setVenue(e.target.value)}
                placeholder="Grand Auditorium, Bengaluru"
                className="w-full px-3.5 py-2.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500"
              />
            </div>

            <div>
              <label
                htmlFor="ev-date"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1"
              >
                Starts At
              </label>
              <input
                id="ev-date"
                type="datetime-local"
                required
                value={startsAt}
                onChange={(e) => setStartsAt(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-sm text-white focus:outline-none focus:border-violet-500"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="ev-capacity"
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1"
                >
                  Seat Capacity
                </label>
                <input
                  id="ev-capacity"
                  type="number"
                  required
                  min={1}
                  max={100000}
                  value={capacity}
                  onChange={(e) => setCapacity(Number(e.target.value))}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-sm text-white tabular-nums focus:outline-none focus:border-violet-500"
                />
              </div>

              <div>
                <label
                  htmlFor="ev-price"
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1"
                >
                  Price (USD)
                </label>
                <input
                  id="ev-price"
                  type="number"
                  min={0}
                  step="0.01"
                  value={priceUsd}
                  onChange={(e) => setPriceUsd(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-sm text-white tabular-nums focus:outline-none focus:border-violet-500"
                />
              </div>
            </div>

            <div>
              <span className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
                Seating Layout
              </span>
              <div className="grid grid-cols-2 gap-2">
                {(
                  [
                    { id: "general", label: "General Admission" },
                    { id: "assigned", label: "Interactive Seat Map" },
                  ] as const
                ).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setSeatingMode(opt.id)}
                    className={`px-3 py-2 rounded-xl text-xs font-semibold border transition-all ${
                      seatingMode === opt.id
                        ? "bg-violet-600/25 border-violet-400 text-white"
                        : "bg-navy-950/90 border-indigo-500/20 text-slate-400 hover:text-white"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              {seatingMode === "assigned" && (
                <div className="mt-2.5 p-3 rounded-xl bg-navy-950/80 border border-indigo-500/20 space-y-2.5">
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      { label: "Small (40 · 5×8)", cap: 40, r: "5", c: "8" },
                      { label: "Medium (80 · 8×10)", cap: 80, r: "8", c: "10" },
                      { label: "Large (120 · 10×12)", cap: 120, r: "10", c: "12" },
                    ].map((preset) => (
                      <button
                        key={preset.label}
                        type="button"
                        onClick={() => {
                          setCapacity(preset.cap);
                          setLayoutRows(preset.r);
                          setLayoutCols(preset.c);
                        }}
                        className="px-2 py-1 rounded-lg text-[10px] font-semibold bg-indigo-500/15 hover:bg-violet-600/30 text-indigo-200 border border-indigo-400/25 transition-colors"
                      >
                        {preset.label}
                      </button>
                    ))}
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label
                        htmlFor="ev-rows"
                        className="block text-[10px] uppercase tracking-wider text-slate-400 mb-0.5"
                      >
                        Rows
                      </label>
                      <input
                        id="ev-rows"
                        type="number"
                        min={1}
                        max={50}
                        value={layoutRows}
                        onChange={(e) => setLayoutRows(e.target.value)}
                        className="w-full px-2.5 py-1.5 rounded-lg bg-navy-900 border border-indigo-500/25 text-xs text-white tabular-nums"
                      />
                    </div>
                    <div>
                      <label
                        htmlFor="ev-cols"
                        className="block text-[10px] uppercase tracking-wider text-slate-400 mb-0.5"
                      >
                        Seats / Row
                      </label>
                      <input
                        id="ev-cols"
                        type="number"
                        min={1}
                        max={30}
                        value={layoutCols}
                        onChange={(e) => setLayoutCols(e.target.value)}
                        className="w-full px-2.5 py-1.5 rounded-lg bg-navy-900 border border-indigo-500/25 text-xs text-white tabular-nums"
                      />
                    </div>
                  </div>
                </div>
              )}
            </div>

            <div>
              <label
                htmlFor="ev-desc"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1"
              >
                Description
              </label>
              <textarea
                id="ev-desc"
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Keynote sessions, live demos, and networking..."
                className="w-full px-3.5 py-2.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500"
              />
            </div>

            <button
              type="submit"
              disabled={creating}
              className="w-full py-2.5 px-4 rounded-xl font-semibold text-white bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 disabled:opacity-60 shadow-lg shadow-violet-700/25 transition-all"
            >
              {creating ? "Publishing Event..." : "Publish Event"}
            </button>
          </form>
        </div>

        <div className="lg:col-span-7 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-indigo-300">
              Manage Events ({filteredManagedEvents.length}/{events.length})
            </h2>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="search"
                value={manageSearch}
                onChange={(e) => setManageSearch(e.target.value)}
                placeholder="Filter your events..."
                className="px-3 py-1.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500"
              />
              {(["all", "published", "cancelled"] as const).map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setStatusFilter(st)}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold capitalize transition-colors ${
                    statusFilter === st
                      ? "bg-violet-600 text-white"
                      : "bg-navy-950/80 text-slate-400 hover:text-white border border-indigo-500/20"
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <div className="h-48 rounded-2xl skeleton-shimmer" />
          ) : filteredManagedEvents.length === 0 ? (
            <div className="glass-card rounded-2xl p-10 text-center">
              <Calendar className="w-9 h-9 text-indigo-400 mx-auto mb-3 opacity-80" />
              <div className="text-white font-semibold">
                {events.length === 0
                  ? "No events created yet"
                  : "No matching events"}
              </div>
              <p className="text-xs text-slate-400 mt-1">
                {events.length === 0
                  ? "Use the form on the left to publish your first event."
                  : "Try clearing your search or status filter."}
              </p>
            </div>
          ) : (
            filteredManagedEvents.map((ev) => {
              const isBusy = busyId === ev.id;
              const { available_seats, active_holds, confirmed_bookings } =
                ev.availability;
              return (
                <div
                  key={ev.id}
                  className="glass-card-hover rounded-2xl p-5 space-y-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2 mb-1">
                        <StatusBadge status={ev.status} />
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-indigo-500/15 text-indigo-200 border border-indigo-400/25">
                          {ev.seating_mode === "assigned"
                            ? `${ev.layout_rows ?? "?"}×${ev.layout_cols ?? "?"} Seat Map`
                            : "General"}
                        </span>
                        <span className="text-xs text-blue-300 font-semibold">
                          {formatPrice(ev.price_cents)}
                        </span>
                      </div>
                      <Link
                        to={`/events/${ev.id}`}
                        className="text-lg font-bold text-white hover:text-violet-200"
                      >
                        {ev.title}
                      </Link>
                      <div className="text-xs text-slate-400 mt-0.5">
                        {formatEventDate(ev.starts_at)} · {ev.venue}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => openSeatMapModal(ev)}
                        className="px-3 py-1.5 rounded-lg text-xs font-semibold text-violet-200 bg-violet-500/15 hover:bg-violet-500/25 border border-violet-500/35 inline-flex items-center gap-1.5"
                      >
                        <Grid3X3 className="w-3.5 h-3.5" />
                        <span>Seat Map</span>
                      </button>

                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => openEditModal(ev)}
                        className="px-3 py-1.5 rounded-lg text-xs font-semibold text-indigo-200 bg-indigo-500/15 hover:bg-indigo-500/25 border border-indigo-500/35 inline-flex items-center gap-1.5"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                        <span>Edit</span>
                      </button>

                      {ev.status === "published" && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => setCancelTarget(ev)}
                          className="px-3 py-1.5 rounded-lg text-xs font-semibold text-rose-200 bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/35 inline-flex items-center gap-1.5"
                        >
                          <Ban className="w-3.5 h-3.5" />
                          <span>Cancel</span>
                        </button>
                      )}
                    </div>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 text-center text-xs">
                    <div className="p-2.5 rounded-xl bg-navy-950/75 border border-indigo-500/15">
                      <div className="font-bold text-white tabular-nums">
                        {ev.capacity}
                      </div>
                      <div className="text-slate-400">Capacity</div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-navy-950/75 border border-indigo-500/15">
                      <div className="font-bold text-emerald-300 tabular-nums">
                        {available_seats}
                      </div>
                      <div className="text-slate-400">Available</div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-navy-950/75 border border-indigo-500/15">
                      <div className="font-bold text-amber-300 tabular-nums">
                        {active_holds}
                      </div>
                      <div className="text-slate-400">Holds</div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-navy-950/75 border border-indigo-500/15">
                      <div className="font-bold text-blue-300 tabular-nums">
                        {confirmed_bookings}
                      </div>
                      <div className="text-slate-400">Confirmed</div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-navy-950/75 border border-violet-500/20">
                      <div className="font-bold text-violet-300 tabular-nums">
                        {ev.waitlist_waiting_count ?? 0}
                      </div>
                      <div className="text-slate-400">Waiting</div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-navy-950/75 border border-indigo-500/20">
                      <div className="font-bold text-indigo-200 tabular-nums">
                        {ev.waitlist_promoted_count ?? 0}
                      </div>
                      <div className="text-slate-400">Promoted</div>
                    </div>
                  </div>

                  <div className="flex justify-end pt-1">
                    <Link
                      to={`/events/${ev.id}`}
                      className="text-xs font-semibold text-violet-300 hover:text-white"
                    >
                      Open Event Page →
                    </Link>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Edit Event Modal */}
      {editingEvent &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            className="fixed inset-0 z-50 flex items-center justify-center px-4 bg-black/70 backdrop-blur-sm animate-fade-slide-up"
            role="dialog"
            aria-modal="true"
          >
            <div className="w-full max-w-lg glass-card rounded-2xl p-6 border-indigo-500/35 max-h-[90vh] overflow-y-auto">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-lg font-bold text-white">Edit Event</h3>
                <button
                  type="button"
                  onClick={() => setEditingEvent(null)}
                  className="text-slate-400 hover:text-white"
                  aria-label="Close edit modal"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <form onSubmit={handleSaveEdit} className="space-y-3.5">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1">
                    Title
                  </label>
                  <input
                    type="text"
                    required
                    minLength={3}
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-xl bg-navy-950 border border-indigo-500/25 text-sm text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1">
                    Venue
                  </label>
                  <input
                    type="text"
                    required
                    minLength={2}
                    value={editVenue}
                    onChange={(e) => setEditVenue(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-xl bg-navy-950 border border-indigo-500/25 text-sm text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1">
                    Starts At
                  </label>
                  <input
                    type="datetime-local"
                    required
                    value={editStartsAt}
                    onChange={(e) => setEditStartsAt(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-xl bg-navy-950 border border-indigo-500/25 text-sm text-white"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1">
                      Capacity
                    </label>
                    <input
                      type="number"
                      required
                      min={1}
                      max={100000}
                      value={editCapacity}
                      onChange={(e) => setEditCapacity(Number(e.target.value))}
                      className="w-full px-3.5 py-2 rounded-xl bg-navy-950 border border-indigo-500/25 text-sm text-white tabular-nums"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1">
                      Price (USD)
                    </label>
                    <input
                      type="number"
                      min={0}
                      step="0.01"
                      value={editPriceUsd}
                      onChange={(e) => setEditPriceUsd(e.target.value)}
                      className="w-full px-3.5 py-2 rounded-xl bg-navy-950 border border-indigo-500/25 text-sm text-white tabular-nums"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1">
                    Description
                  </label>
                  <textarea
                    rows={3}
                    value={editDescription}
                    onChange={(e) => setEditDescription(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-xl bg-navy-950 border border-indigo-500/25 text-sm text-white"
                  />
                </div>

                <div className="flex justify-end gap-3 pt-2">
                  <button
                    type="button"
                    onClick={() => setEditingEvent(null)}
                    className="px-4 py-2 rounded-xl text-sm text-slate-300 bg-navy-950 border border-indigo-500/25"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={busyId === editingEvent.id}
                    className="px-4 py-2 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-violet-600 to-blue-600 disabled:opacity-60"
                  >
                    {busyId === editingEvent.id ? "Saving..." : "Save Changes"}
                  </button>
                </div>
              </form>
            </div>
          </div>,
          document.body
        )}

      {/* Seat Map Management Modal */}
      {seatMapEvent &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            className="fixed inset-0 z-50 flex items-center justify-center px-4 bg-black/75 backdrop-blur-sm animate-fade-slide-up"
            role="dialog"
            aria-modal="true"
          >
            <div className="w-full max-w-4xl glass-card rounded-2xl p-6 border-indigo-500/35 max-h-[90vh] overflow-y-auto space-y-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="text-lg font-bold text-white flex items-center gap-2">
                    <Grid3X3 className="w-5 h-5 text-violet-400" />
                    <span>Seat Map Manager — {seatMapEvent.title}</span>
                  </h3>
                  <p className="text-xs text-slate-400 mt-0.5">
                    Click any Available or Disabled seat to toggle availability, or configure grid dimensions when unbooked.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setSeatMapEvent(null)}
                  className="text-slate-400 hover:text-white"
                  aria-label="Close seat map modal"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              {seatMapLoading ? (
                <div className="h-64 rounded-2xl skeleton-shimmer" />
              ) : managedSeatMap ? (
                <div className="space-y-4">
                  <div className="p-3.5 rounded-xl bg-navy-950/85 border border-indigo-500/20 flex flex-wrap items-end justify-between gap-3">
                    <div className="flex flex-wrap items-end gap-3">
                      <div>
                        <label className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">
                          Rows
                        </label>
                        <input
                          type="number"
                          min={1}
                          max={50}
                          value={cfgRows}
                          onChange={(e) => setCfgRows(Number(e.target.value))}
                          className="w-20 px-2.5 py-1.5 rounded-lg bg-navy-900 border border-indigo-500/25 text-xs text-white tabular-nums"
                        />
                      </div>
                      <div>
                        <label className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">
                          Seats / Row
                        </label>
                        <input
                          type="number"
                          min={1}
                          max={30}
                          value={cfgCols}
                          onChange={(e) => setCfgCols(Number(e.target.value))}
                          className="w-20 px-2.5 py-1.5 rounded-lg bg-navy-900 border border-indigo-500/25 text-xs text-white tabular-nums"
                        />
                      </div>
                      <button
                        type="button"
                        disabled={busyId === seatMapEvent.id}
                        onClick={() => handleConfigureLayout("assigned")}
                        className="px-3.5 py-1.5 rounded-lg text-xs font-semibold text-white bg-gradient-to-r from-violet-600 to-blue-600 disabled:opacity-60"
                      >
                        Apply Assigned Grid
                      </button>
                      {managedSeatMap.seating_mode === "assigned" && (
                        <button
                          type="button"
                          disabled={busyId === seatMapEvent.id}
                          onClick={() => handleConfigureLayout("general")}
                          className="px-3 py-1.5 rounded-lg text-xs font-medium text-slate-300 bg-navy-900 hover:bg-navy-800 border border-indigo-500/25 disabled:opacity-60"
                        >
                          Switch to General
                        </button>
                      )}
                    </div>
                    <span className="text-[11px] font-mono text-indigo-300">
                      Capacity: {managedSeatMap.summary.enabled_seats}
                    </span>
                  </div>

                  {managedSeatMap.seating_mode === "assigned" ? (
                    <SeatMapPicker
                      seatMap={managedSeatMap}
                      mode="manage"
                      onToggleSeat={handleToggleManageSeat}
                      busySeatId={busySeatId}
                    />
                  ) : (
                    <div className="p-8 rounded-2xl bg-navy-950/75 border border-indigo-500/20 text-center text-sm text-slate-300">
                      This event currently uses General Admission. Click{" "}
                      <strong className="text-white">Apply Assigned Grid</strong> above to generate an interactive seat map.
                    </div>
                  )}
                </div>
              ) : null}
            </div>
          </div>,
          document.body
        )}

      <ConfirmDialog
        open={cancelTarget !== null}
        title="Cancel Published Event?"
        description={
          cancelTarget
            ? `Are you sure you want to cancel "${cancelTarget.title}"? New seat holds and confirmations will be blocked immediately.`
            : ""
        }
        confirmLabel="Cancel Event"
        busy={cancelTarget !== null && busyId === cancelTarget.id}
        onConfirm={handleCancelEvent}
        onCancel={() => setCancelTarget(null)}
      />
    </div>
  );
}

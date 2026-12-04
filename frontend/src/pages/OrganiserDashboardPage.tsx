import { Ban, Calendar, PlusCircle, RefreshCw, Save } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { StatusBadge } from "../components/StatusBadge";
import type { EventItem } from "../types/api";
import { formatEventDate, formatPrice } from "../utils/format";

function defaultDateTimeLocal(): string {
  const date = new Date(Date.now() + 7 * 24 * 60 * 60 * 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(
    date.getDate()
  )}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function OrganiserDashboardPage() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [title, setTitle] = useState("");
  const [venue, setVenue] = useState("");
  const [startsAt, setStartsAt] = useState(defaultDateTimeLocal);
  const [capacity, setCapacity] = useState(50);
  const [priceUsd, setPriceUsd] = useState("25.00");
  const [description, setDescription] = useState("");
  const [creating, setCreating] = useState(false);

  const [capacityEdits, setCapacityEdits] = useState<Record<string, number>>({});

  const loadMyEvents = useCallback(async () => {
    try {
      const data = await api.listMyEvents();
      setEvents(data);
      const nextCaps: Record<string, number> = {};
      for (const ev of data) {
        nextCaps[ev.id] = ev.capacity;
      }
      setCapacityEdits(nextCaps);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Failed to load organiser events."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadMyEvents();
  }, [loadMyEvents]);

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
      const created = await api.createEvent({
        title: title.trim(),
        venue: venue.trim(),
        description: description.trim(),
        starts_at: parsedDate.toISOString(),
        capacity: Number(capacity),
        price_cents: parsedPrice,
      });
      setTitle("");
      setVenue("");
      setDescription("");
      setCapacity(50);
      setPriceUsd("25.00");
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

  const handleUpdateCapacity = async (event: EventItem) => {
    const newCap = capacityEdits[event.id];
    if (!newCap || newCap === event.capacity) {
      return;
    }
    setError(null);
    setSuccess(null);
    setBusyId(event.id);
    try {
      await api.updateEvent(event.id, { capacity: newCap });
      setSuccess(`Updated capacity for "${event.title}" to ${newCap} seats.`);
      await loadMyEvents();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to update capacity."
      );
      await loadMyEvents();
    } finally {
      setBusyId(null);
    }
  };

  const handleCancelEvent = async (event: EventItem) => {
    setError(null);
    setSuccess(null);
    setBusyId(event.id);
    try {
      await api.updateEvent(event.id, { status: "cancelled" });
      setSuccess(`Cancelled "${event.title}".`);
      await loadMyEvents();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to cancel event."
      );
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-8">
        <div>
          <h1 className="text-3xl font-extrabold text-white">
            Organiser Dashboard
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Publish ticketed events, monitor live seat utilization, and manage capacity safely.
          </p>
        </div>
        <button
          type="button"
          onClick={loadMyEvents}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium bg-navy-800 hover:bg-navy-700 text-slate-200 border border-indigo-500/25 self-start"
        >
          <RefreshCw className="w-4 h-4 text-blue-400" />
          <span>Refresh Stats</span>
        </button>
      </div>

      {error && (
        <div className="mb-5">
          <AlertBanner
            type="error"
            message={error}
            onDismiss={() => setError(null)}
          />
        </div>
      )}
      {success && (
        <div className="mb-5">
          <AlertBanner
            type="success"
            message={success}
            onDismiss={() => setSuccess(null)}
          />
        </div>
      )}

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
          <h2 className="text-sm font-semibold uppercase tracking-wider text-indigo-300">
            Your Events ({events.length})
          </h2>

          {loading ? (
            <div className="glass-card rounded-2xl p-8 animate-pulse h-48" />
          ) : events.length === 0 ? (
            <div className="glass-card rounded-2xl p-10 text-center">
              <Calendar className="w-9 h-9 text-indigo-400 mx-auto mb-3 opacity-80" />
              <div className="text-white font-semibold">
                No events created yet
              </div>
              <p className="text-xs text-slate-400 mt-1">
                Use the form on the left to publish your first event.
              </p>
            </div>
          ) : (
            events.map((ev) => {
              const isBusy = busyId === ev.id;
              const { available_seats, active_holds, confirmed_bookings } =
                ev.availability;
              return (
                <div key={ev.id} className="glass-card rounded-2xl p-5 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2 mb-1">
                        <StatusBadge status={ev.status} />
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

                    {ev.status === "published" && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleCancelEvent(ev)}
                        className="px-3 py-1.5 rounded-lg text-xs font-semibold text-rose-200 bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/35 inline-flex items-center gap-1.5"
                      >
                        <Ban className="w-3.5 h-3.5" />
                        <span>Cancel Event</span>
                      </button>
                    )}
                  </div>

                  <div className="grid grid-cols-4 gap-2 text-center text-xs">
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
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-indigo-500/15">
                    <div className="flex items-center gap-2">
                      <label
                        htmlFor={`cap-${ev.id}`}
                        className="text-xs text-slate-300"
                      >
                        Update Capacity:
                      </label>
                      <input
                        id={`cap-${ev.id}`}
                        type="number"
                        min={1}
                        max={100000}
                        value={capacityEdits[ev.id] ?? ev.capacity}
                        onChange={(e) =>
                          setCapacityEdits((prev) => ({
                            ...prev,
                            [ev.id]: Number(e.target.value),
                          }))
                        }
                        className="w-24 px-2.5 py-1.5 rounded-lg bg-navy-950 border border-indigo-500/25 text-xs text-white tabular-nums"
                      />
                      <button
                        type="button"
                        disabled={
                          isBusy ||
                          (capacityEdits[ev.id] ?? ev.capacity) === ev.capacity
                        }
                        onClick={() => handleUpdateCapacity(ev)}
                        className="px-3 py-1.5 rounded-lg text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 inline-flex items-center gap-1"
                      >
                        <Save className="w-3.5 h-3.5" />
                        <span>Save</span>
                      </button>
                    </div>
                    <Link
                      to={`/events/${ev.id}`}
                      className="text-xs font-semibold text-violet-400 hover:text-violet-300"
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
    </div>
  );
}

import {
  Activity,
  AlertTriangle,
  BarChart3,
  CalendarRange,
  CheckCircle2,
  Flame,
  Info,
  Lightbulb,
  ListOrdered,
  TrendingUp,
  Users,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import type { EventItem, OrganiserInsightsResponse } from "../types/api";
import { formatCurrency } from "../utils/format";

interface OrganiserInsightsSectionProps {
  insights: OrganiserInsightsResponse | null;
  events: EventItem[];
  loading?: boolean;
  onApplyFilters: (filters: {
    start_date?: string;
    end_date?: string;
    event_id?: string;
  }) => void;
}

function heatColor(pct: number): string {
  if (pct >= 85) return "bg-emerald-500/25 border-emerald-400/45 text-emerald-100";
  if (pct >= 60) return "bg-blue-500/25 border-blue-400/45 text-blue-100";
  if (pct >= 25) return "bg-indigo-500/20 border-indigo-400/35 text-indigo-100";
  return "bg-slate-800/70 border-slate-600/35 text-slate-200";
}

function severityStyle(severity: "high" | "medium" | "positive" | "info"): string {
  switch (severity) {
    case "high":
      return "bg-rose-500/10 border-rose-400/35";
    case "medium":
      return "bg-amber-500/10 border-amber-400/35";
    case "positive":
      return "bg-emerald-500/10 border-emerald-400/35";
    default:
      return "bg-indigo-500/10 border-indigo-400/30";
  }
}

export function OrganiserInsightsSection({
  insights,
  events,
  loading = false,
  onApplyFilters,
}: OrganiserInsightsSectionProps) {
  const [startDate, setStartDate] = useState(insights?.filter_start_date ?? "");
  const [endDate, setEndDate] = useState(insights?.filter_end_date ?? "");
  const [eventId, setEventId] = useState(insights?.filter_event_id ?? "");

  const applyPreset = (days: number | null) => {
    if (days === null) {
      setStartDate("");
      setEndDate("");
      onApplyFilters({
        event_id: eventId || undefined,
      });
      return;
    }
    const end = new Date();
    const start = new Date();
    start.setUTCDate(end.getUTCDate() - (days - 1));
    const sStr = start.toISOString().slice(0, 10);
    const eStr = end.toISOString().slice(0, 10);
    setStartDate(sStr);
    setEndDate(eStr);
    onApplyFilters({
      start_date: sStr,
      end_date: eStr,
      event_id: eventId || undefined,
    });
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    onApplyFilters({
      start_date: startDate || undefined,
      end_date: endDate || undefined,
      event_id: eventId || undefined,
    });
  };

  const trends = insights?.trends ?? [];
  const maxTrendSeats = Math.max(
    1,
    ...trends.map((t) => Math.max(t.seats_booked, t.seats_cancelled))
  );

  return (
    <section
      aria-label="Organiser Smart Insights"
      className="glass-card rounded-3xl p-5 sm:p-6 border border-indigo-500/25 space-y-6"
    >
      {/* Header & Filter Controls */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Lightbulb className="w-5 h-5 text-amber-300" />
            <h2 className="text-lg font-extrabold text-white">
              Organiser Smart Insights
            </h2>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            Live PostgreSQL analytics, booking/cancellation velocity, occupancy heatmaps, and evidence-backed suggestions.
          </p>
        </div>

        <form
          onSubmit={handleSubmit}
          className="flex flex-wrap items-center gap-2 text-xs"
        >
          <div className="inline-flex rounded-xl bg-navy-950/90 border border-indigo-500/25 p-0.5">
            <button
              type="button"
              onClick={() => applyPreset(null)}
              className={`px-2.5 py-1 rounded-lg font-medium ${
                !startDate && !endDate
                  ? "bg-violet-600 text-white"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              All Time
            </button>
            <button
              type="button"
              onClick={() => applyPreset(7)}
              className="px-2.5 py-1 rounded-lg font-medium text-slate-300 hover:text-white"
            >
              7d
            </button>
            <button
              type="button"
              onClick={() => applyPreset(30)}
              className="px-2.5 py-1 rounded-lg font-medium text-slate-300 hover:text-white"
            >
              30d
            </button>
          </div>

          <label className="inline-flex items-center gap-1 text-slate-400">
            <CalendarRange className="w-3.5 h-3.5 text-indigo-300" />
            <input
              type="date"
              aria-label="Insights Start Date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-white"
            />
          </label>
          <span className="text-slate-500">to</span>
          <input
            type="date"
            aria-label="Insights End Date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="px-2.5 py-1.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-white"
          />

          <select
            aria-label="Filter Insights by Event"
            value={eventId}
            onChange={(e) => setEventId(e.target.value)}
            className="px-2.5 py-1.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-white max-w-[190px]"
          >
            <option value="">All My Events</option>
            {events.map((ev) => (
              <option key={ev.id} value={ev.id}>
                {ev.title}
              </option>
            ))}
          </select>

          <button
            type="submit"
            disabled={loading}
            className="px-3 py-1.5 rounded-xl font-semibold bg-indigo-600 hover:bg-indigo-500 text-white disabled:opacity-50"
          >
            {loading ? "Loading..." : "Apply"}
          </button>
        </form>
      </div>

      {!insights ? (
        <div className="h-40 rounded-2xl bg-navy-950/60 animate-pulse" />
      ) : (
        <>
          {/* Insights Metric Row */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <div className="rounded-2xl bg-navy-950/85 border border-indigo-500/20 p-3.5">
              <div className="text-[11px] text-slate-400">Live Occupancy</div>
              <div className="text-xl font-extrabold text-white mt-1 tabular-nums">
                {insights.summary.live_occupancy_pct}%
              </div>
              <div className="text-[10px] text-slate-400 mt-0.5 tabular-nums">
                {insights.summary.booked_seats} booked · {insights.summary.active_holds} held
              </div>
            </div>

            <div className="rounded-2xl bg-navy-950/85 border border-indigo-500/20 p-3.5">
              <div className="text-[11px] text-slate-400">Range Revenue</div>
              <div className="text-xl font-extrabold text-emerald-300 mt-1 tabular-nums">
                {formatCurrency(insights.summary.confirmed_revenue_cents)}
              </div>
              <div className="text-[10px] text-slate-400 mt-0.5 tabular-nums">
                {insights.summary.confirmed_bookings_count} confirmed booking(s)
              </div>
            </div>

            <div className="rounded-2xl bg-navy-950/85 border border-indigo-500/20 p-3.5">
              <div className="text-[11px] text-slate-400">Cancellation Rate</div>
              <div className="text-xl font-extrabold text-rose-300 mt-1 tabular-nums">
                {insights.summary.cancellation_rate_pct}%
              </div>
              <div className="text-[10px] text-slate-400 mt-0.5 tabular-nums">
                {insights.summary.cancelled_seats_in_range} cancelled seat(s)
              </div>
            </div>

            <div className="rounded-2xl bg-navy-950/85 border border-indigo-500/20 p-3.5">
              <div className="text-[11px] text-slate-400">Waitlist Queue</div>
              <div className="text-xl font-extrabold text-violet-300 mt-1 tabular-nums">
                {insights.waitlist.waiting_count}
              </div>
              <div className="text-[10px] text-slate-400 mt-0.5 tabular-nums">
                {insights.waitlist.promoted_count} promoted ({insights.waitlist.promotion_rate_pct}%)
              </div>
            </div>

            <div className="rounded-2xl bg-navy-950/85 border border-indigo-500/20 p-3.5">
              <div className="text-[11px] text-slate-400">Offer Conversion</div>
              <div className="text-xl font-extrabold text-blue-300 mt-1 tabular-nums">
                {insights.waitlist.acceptance_conversion_pct}%
              </div>
              <div className="text-[10px] text-slate-400 mt-0.5 tabular-nums">
                {insights.waitlist.accepted_count} accepted / {insights.waitlist.promoted_count}
              </div>
            </div>

            <div className="rounded-2xl bg-navy-950/85 border border-indigo-500/20 p-3.5">
              <div className="text-[11px] text-slate-400">Group Bookings</div>
              <div className="text-xl font-extrabold text-indigo-200 mt-1 tabular-nums">
                {insights.groups.total_groups}
              </div>
              <div className="text-[10px] text-slate-400 mt-0.5 tabular-nums">
                {insights.groups.confirmed_seats} confirmed · {insights.groups.claimed_seats} held
              </div>
            </div>
          </div>

          {/* Trends + Category Popularity */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            {/* Booking & Cancellation Trends */}
            <div className="lg:col-span-7 rounded-2xl bg-navy-950/80 border border-indigo-500/20 p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-sm font-bold text-white">
                  <TrendingUp className="w-4 h-4 text-blue-400" />
                  <span>Booking & Cancellation Trends</span>
                </div>
                <div className="flex items-center gap-3 text-[11px] text-slate-400">
                  <span className="inline-flex items-center gap-1">
                    <span className="w-2.5 h-2.5 rounded-sm bg-blue-500" />
                    Seats Booked
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="w-2.5 h-2.5 rounded-sm bg-rose-500" />
                    Seats Cancelled
                  </span>
                </div>
              </div>

              {trends.length === 0 ? (
                <p className="text-xs text-slate-400 py-8 text-center">
                  No booking or cancellation records fall within the selected date range.
                </p>
              ) : (
                <div className="overflow-x-auto pb-1">
                  <div className="flex items-end gap-2 min-w-[320px] h-40 pt-4 px-1">
                    {trends.slice(-14).map((pt) => {
                      const bookH = Math.max(
                        pt.seats_booked > 0 ? 10 : 2,
                        Math.round((pt.seats_booked / maxTrendSeats) * 100)
                      );
                      const cancelH = Math.max(
                        pt.seats_cancelled > 0 ? 8 : 0,
                        Math.round((pt.seats_cancelled / maxTrendSeats) * 100)
                      );
                      return (
                        <div
                          key={pt.date}
                          className="flex-1 min-w-[26px] flex flex-col items-center gap-1.5 group"
                          title={`${pt.date}: ${pt.seats_booked} booked, ${pt.seats_cancelled} cancelled, ${pt.waitlist_joins} waitlist`}
                        >
                          <div className="w-full h-24 flex items-end justify-center gap-1">
                            <div
                              className="w-2.5 rounded-t bg-blue-500/85 group-hover:bg-blue-400 transition-all"
                              style={{ height: `${bookH}%` }}
                            />
                            {pt.seats_cancelled > 0 && (
                              <div
                                className="w-2 rounded-t bg-rose-500/85"
                                style={{ height: `${cancelH}%` }}
                              />
                            )}
                          </div>
                          <span className="text-[10px] text-slate-400 tabular-nums whitespace-nowrap">
                            {pt.date.slice(5)}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            {/* Category Popularity & Waitlist Funnel */}
            <div className="lg:col-span-5 rounded-2xl bg-navy-950/80 border border-indigo-500/20 p-4 space-y-4">
              <div className="flex items-center gap-2 text-sm font-bold text-white">
                <BarChart3 className="w-4 h-4 text-violet-400" />
                <span>Category Popularity & Conversion</span>
              </div>

              {insights.category_breakdown.length === 0 ? (
                <p className="text-xs text-slate-400">No categories yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {insights.category_breakdown.map((cat) => (
                    <div key={cat.category} className="space-y-1 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-slate-200">
                          {cat.category}{" "}
                          <span className="text-[10px] text-slate-400">
                            ({cat.events_count} ev)
                          </span>
                        </span>
                        <span className="text-slate-300 tabular-nums text-[11px]">
                          Live: {cat.booked_seats}/{cat.total_capacity} ({cat.occupancy_pct}%)
                        </span>
                      </div>
                      <div className="text-[10px] text-slate-400 flex flex-wrap items-center justify-between gap-2 tabular-nums">
                        <span>
                          Range: {cat.confirmed_seats_in_range} booked · {cat.cancelled_seats} cancelled ({cat.cancellation_rate_pct}%)
                        </span>
                        <span className="text-emerald-300 font-semibold">
                          {formatCurrency(cat.revenue_cents)} rev
                        </span>
                      </div>
                      <div className="h-2 rounded-full bg-navy-900 overflow-hidden">
                        <div
                          className="h-full bg-gradient-to-r from-violet-500 to-blue-500"
                          style={{ width: `${Math.min(100, cat.occupancy_pct)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="pt-3 border-t border-indigo-500/15">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-200 mb-2">
                  <ListOrdered className="w-3.5 h-3.5 text-violet-300" />
                  <span>FairQueue Waitlist Conversion</span>
                </div>
                <div className="grid grid-cols-5 gap-1.5 text-center text-[10px]">
                  <div className="rounded-lg bg-navy-900/90 p-1.5 border border-indigo-500/15">
                    <div className="text-slate-400">Waiting</div>
                    <div className="font-bold text-violet-200 text-xs tabular-nums">
                      {insights.waitlist.waiting_count}
                    </div>
                  </div>
                  <div className="rounded-lg bg-navy-900/90 p-1.5 border border-indigo-500/15">
                    <div className="text-slate-400">Offered</div>
                    <div className="font-bold text-amber-200 text-xs tabular-nums">
                      {insights.waitlist.offered_count}
                    </div>
                  </div>
                  <div className="rounded-lg bg-navy-900/90 p-1.5 border border-indigo-500/15">
                    <div className="text-slate-400">Accepted</div>
                    <div className="font-bold text-emerald-300 text-xs tabular-nums">
                      {insights.waitlist.accepted_count}
                    </div>
                  </div>
                  <div className="rounded-lg bg-navy-900/90 p-1.5 border border-indigo-500/15">
                    <div className="text-slate-400">Expired</div>
                    <div className="font-bold text-rose-300 text-xs tabular-nums">
                      {insights.waitlist.expired_count}
                    </div>
                  </div>
                  <div className="rounded-lg bg-navy-900/90 p-1.5 border border-indigo-500/15">
                    <div className="text-slate-400">Left</div>
                    <div className="font-bold text-slate-300 text-xs tabular-nums">
                      {insights.waitlist.cancelled_count}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Seat Occupancy Heatmaps (Event Portfolio + Row-Level Seat Matrix) */}
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-bold text-white">
                <Flame className="w-4 h-4 text-amber-400" />
                <span>Seat Occupancy Heatmap</span>
              </div>
              <div className="flex items-center gap-2 text-[10px] text-slate-400">
                <span className="px-1.5 py-0.5 rounded bg-slate-800 border border-slate-600/40">
                  &lt;25%
                </span>
                <span className="px-1.5 py-0.5 rounded bg-indigo-500/20 border border-indigo-400/40">
                  25–59%
                </span>
                <span className="px-1.5 py-0.5 rounded bg-blue-500/25 border border-blue-400/45">
                  60–84%
                </span>
                <span className="px-1.5 py-0.5 rounded bg-emerald-500/25 border border-emerald-400/45">
                  85%+
                </span>
              </div>
            </div>

            {insights.occupancy_heatmap.length > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                {insights.occupancy_heatmap.map((evOcc) => (
                  <div
                    key={evOcc.event_id}
                    className={`rounded-2xl p-3.5 border ${heatColor(evOcc.occupancy_pct)} space-y-1.5`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-xs font-bold truncate">
                        {evOcc.title}
                      </span>
                      <span className="text-xs font-extrabold tabular-nums shrink-0">
                        {evOcc.occupancy_pct}%
                      </span>
                    </div>
                    <div className="text-[11px] opacity-85 tabular-nums">
                      {evOcc.booked_seats} booked · {evOcc.active_holds} held ·{" "}
                      {evOcc.available_seats} open
                    </div>
                    <div className="flex items-center justify-between text-[10px] opacity-80 pt-1 border-t border-white/10">
                      <span>Cancel: {evOcc.cancellation_rate_pct}%</span>
                      <span>
                        Waitlist: {evOcc.waitlist_waiting} ({evOcc.waitlist_promotion_rate_pct}% promo)
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {insights.row_heatmap.length > 0 && (
              <div className="rounded-2xl bg-navy-950/80 border border-indigo-500/20 p-4 space-y-2.5">
                <div className="text-xs font-semibold text-slate-300 flex items-center gap-2">
                  <Users className="w-3.5 h-3.5 text-indigo-300" />
                  <span>Assigned-Seat Row Density Heatmap</span>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-6 gap-2">
                  {insights.row_heatmap.slice(0, 18).map((row) => (
                    <div
                      key={`${row.event_id}-${row.row_label}`}
                      className={`rounded-xl p-2 border text-[11px] ${heatColor(row.occupancy_pct)}`}
                      title={`${row.event_title} · ${row.section} Row ${row.row_label}: ${row.booked_seats} booked, ${row.held_seats} held, ${row.available_seats} open`}
                    >
                      <div className="flex items-center justify-between font-bold">
                        <span>
                          Row {row.row_label}
                        </span>
                        <span className="tabular-nums">{row.occupancy_pct}%</span>
                      </div>
                      <div className="text-[10px] opacity-80 truncate">
                        {row.event_title}
                      </div>
                      <div className="text-[10px] opacity-85 tabular-nums mt-0.5">
                        {row.booked_seats + row.held_seats}/{row.enabled_seats} used
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Data-Driven Recommendations (Measured Facts vs Estimates) */}
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-sm font-bold text-white">
              <Activity className="w-4 h-4 text-emerald-400" />
              <span>Intelligent Recommendations</span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {insights.recommendations.map((rec) => (
                <div
                  key={rec.id}
                  className={`rounded-2xl p-4 border space-y-2 ${severityStyle(rec.severity)}`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs font-bold text-white">
                      {rec.severity === "high" ? (
                        <AlertTriangle className="w-4 h-4 text-rose-300 shrink-0" />
                      ) : rec.severity === "positive" ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-300 shrink-0" />
                      ) : (
                        <Info className="w-4 h-4 text-indigo-300 shrink-0" />
                      )}
                      <span>{rec.title}</span>
                    </div>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider border ${
                        rec.is_estimate
                          ? "bg-amber-500/20 text-amber-200 border-amber-400/40"
                          : "bg-slate-800/80 text-slate-200 border-slate-500/35"
                      }`}
                    >
                      {rec.is_estimate ? "Measured + Estimate" : "Measured Fact"}
                    </span>
                  </div>

                  <p className="text-xs text-slate-200">{rec.measured_facts}</p>
                  {rec.estimate_note && (
                    <p className="text-[11px] text-amber-200 bg-amber-500/10 rounded-xl px-2.5 py-1.5 border border-amber-400/25">
                      {rec.estimate_note}
                    </p>
                  )}
                  <p className="text-[11px] text-slate-400">
                    Suggested action: <span className="text-slate-200">{rec.recommended_action}</span>
                  </p>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </section>
  );
}

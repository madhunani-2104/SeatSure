import {
  CheckCircle2,
  Clock,
  Hourglass,
  ListOrdered,
  LogOut,
  ShieldCheck,
  Sparkles,
  XCircle,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import type { EventWaitlistSummary, WaitlistEntry } from "../types/api";
import { formatEventDate, formatPrice } from "../utils/format";
import { CountdownTimer } from "./CountdownTimer";
import { StatusBadge } from "./StatusBadge";

interface FairQueueEntryCardProps {
  entry: WaitlistEntry;
  busy?: boolean;
  onAccept?: (entry: WaitlistEntry) => void;
  onDecline?: (entryId: string) => void;
  onLeave?: (entryId: string) => void;
  onExpire?: () => void;
}

export function FairQueueEntryCard({
  entry,
  busy = false,
  onAccept,
  onDecline,
  onLeave,
  onExpire,
}: FairQueueEntryCardProps) {
  const isWaiting = entry.status === "waiting";
  const isOffered = entry.status === "offered";

  return (
    <div
      className={`rounded-2xl p-4 border transition-all space-y-3 ${
        isOffered
          ? "bg-amber-500/10 border-amber-400/45 shadow-lg shadow-amber-950/25"
          : isWaiting
            ? "bg-navy-950/85 border-violet-500/30"
            : "bg-navy-950/75 border-indigo-500/20 opacity-85"
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <StatusBadge status={entry.status} />
            {isWaiting && entry.queue_position !== null && (
              <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-violet-600/25 text-violet-100 border border-violet-400/40 tabular-nums">
                Queue #{entry.queue_position}
              </span>
            )}
            {entry.preferred_section && (
              <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-indigo-500/15 text-indigo-200 border border-indigo-400/25">
                Section: {entry.preferred_section}
              </span>
            )}
          </div>
          <Link
            to={`/events/${entry.event_id}`}
            className="text-sm sm:text-base font-bold text-white hover:text-violet-200 truncate block"
          >
            {entry.event_title ?? "Event"}
          </Link>
          <div className="text-[11px] text-slate-400 mt-0.5">
            {entry.seat_count} seat(s) requested
            {entry.event_price_cents !== null
              ? ` · ${formatPrice(entry.event_price_cents * entry.seat_count)}`
              : ""}
            {entry.event_starts_at
              ? ` · ${formatEventDate(entry.event_starts_at)}`
              : ""}
          </div>
        </div>

        {isOffered && entry.offer_expires_at && (
          <CountdownTimer
            expiresAt={entry.offer_expires_at}
            serverTime={entry.server_time}
            totalSeconds={180}
            onExpire={onExpire}
          />
        )}
      </div>

      {isWaiting && entry.people_ahead !== null && (
        <div className="flex items-center justify-between gap-2 text-xs text-slate-300 bg-navy-900/75 rounded-xl px-3 py-2 border border-indigo-500/15">
          <span className="inline-flex items-center gap-1.5">
            <Hourglass className="w-3.5 h-3.5 text-violet-400" />
            <span>
              <strong>{entry.people_ahead}</strong>{" "}
              {entry.people_ahead === 1 ? "person" : "people"} ahead of you
            </span>
          </span>
          <span className="text-[11px] text-slate-400 tabular-nums">
            {entry.total_waiting} waiting
          </span>
        </div>
      )}

      {isOffered && (
        <div className="space-y-2.5">
          <div className="text-xs text-amber-100 bg-amber-500/10 border border-amber-400/25 rounded-xl px-3 py-2 flex flex-wrap items-center gap-2">
            <Sparkles className="w-3.5 h-3.5 text-amber-300 shrink-0" />
            <span>
              Seats reserved temporarily for you! Accept before the offer expires.
            </span>
            {entry.offered_seat_labels.length > 0 && (
              <span className="inline-flex flex-wrap gap-1 ml-auto">
                {entry.offered_seat_labels.map((lbl) => (
                  <span
                    key={lbl}
                    className="px-1.5 py-0.5 rounded font-mono text-[10px] font-bold bg-amber-500/25 text-amber-100 border border-amber-400/40"
                  >
                    {lbl}
                  </span>
                ))}
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {onAccept && (
              <button
                type="button"
                disabled={busy}
                onClick={() => onAccept(entry)}
                className="flex-1 py-2 px-3 rounded-xl text-xs font-semibold text-white bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 disabled:opacity-60 inline-flex items-center justify-center gap-1.5 shadow-md shadow-emerald-950/30"
              >
                <ShieldCheck className="w-4 h-4" />
                <span>{busy ? "Processing..." : "Accept & Confirm"}</span>
              </button>
            )}
            {onDecline && (
              <button
                type="button"
                disabled={busy}
                onClick={() => onDecline(entry.id)}
                className="py-2 px-3 rounded-xl text-xs font-medium text-slate-300 hover:text-rose-200 bg-navy-950 hover:bg-rose-500/15 border border-indigo-500/20 disabled:opacity-60 inline-flex items-center gap-1.5"
              >
                <XCircle className="w-3.5 h-3.5" />
                <span>Decline</span>
              </button>
            )}
          </div>
        </div>
      )}

      {isWaiting && onLeave && (
        <div className="flex justify-end">
          <button
            type="button"
            disabled={busy}
            onClick={() => onLeave(entry.id)}
            className="px-3 py-1.5 rounded-lg text-xs font-medium text-slate-300 hover:text-rose-200 bg-navy-900 hover:bg-rose-500/15 border border-indigo-500/20 disabled:opacity-60 inline-flex items-center gap-1.5"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>{busy ? "Leaving..." : "Leave Queue"}</span>
          </button>
        </div>
      )}

      {entry.status === "accepted" && (
        <div className="flex items-center gap-1.5 text-xs text-emerald-300">
          <CheckCircle2 className="w-3.5 h-3.5" />
          <span>Promoted offer accepted and confirmed into a booking.</span>
        </div>
      )}
    </div>
  );
}

interface EventFairQueueBoxProps {
  summary: EventWaitlistSummary;
  availableSeats: number;
  requestedSeats: number;
  busy?: boolean;
  onJoin: (seatCount: number, preferredSection: string | null) => void;
  onAcceptOffer: (entry: WaitlistEntry) => void;
  onDeclineOffer: (entryId: string) => void;
  onLeave: (entryId: string) => void;
  onRefresh: () => void;
}

export function EventFairQueueBox({
  summary,
  availableSeats,
  requestedSeats,
  busy = false,
  onJoin,
  onAcceptOffer,
  onDeclineOffer,
  onLeave,
  onRefresh,
}: EventFairQueueBoxProps) {
  const [section, setSection] = useState<string>("");
  const myEntry = summary.my_entry;
  const canJoinDirect =
    availableSeats < requestedSeats || Boolean(section);

  return (
    <div className="rounded-2xl bg-navy-950/90 border border-violet-500/30 p-4 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-violet-500/20 border border-violet-400/35 flex items-center justify-center">
            <ListOrdered className="w-4 h-4 text-violet-300" />
          </div>
          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-violet-200">
              FairQueue Smart Waitlist
            </h3>
            <p className="text-[11px] text-slate-400">
              Strict FIFO promotion when holds expire or bookings cancel.
            </p>
          </div>
        </div>
        <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-indigo-500/15 text-indigo-200 border border-indigo-400/25 tabular-nums">
          {summary.waiting_count} waiting
        </span>
      </div>

      {myEntry ? (
        <FairQueueEntryCard
          entry={myEntry}
          busy={busy}
          onAccept={onAcceptOffer}
          onDecline={onDeclineOffer}
          onLeave={onLeave}
          onExpire={onRefresh}
        />
      ) : (
        <div className="space-y-3">
          {summary.available_sections.length > 0 && (
            <div>
              <label
                htmlFor="fq-section"
                className="block text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1"
              >
                Preferred Section (optional)
              </label>
              <select
                id="fq-section"
                value={section}
                onChange={(e) => setSection(e.target.value)}
                className="w-full px-3 py-2 rounded-xl bg-navy-900 border border-indigo-500/25 text-xs text-white focus:outline-none focus:border-violet-500"
              >
                <option value="">Any available section</option>
                {summary.available_sections.map((sec) => (
                  <option key={sec} value={sec}>
                    {sec}
                  </option>
                ))}
              </select>
            </div>
          )}

          {canJoinDirect ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => onJoin(requestedSeats, section || null)}
              className="w-full py-2.5 px-4 rounded-xl text-xs font-semibold text-white bg-gradient-to-r from-violet-600 to-indigo-600 hover:from-violet-500 hover:to-indigo-500 disabled:opacity-50 inline-flex items-center justify-center gap-1.5 shadow-md shadow-violet-900/30"
            >
              <Clock className="w-3.5 h-3.5" />
              <span>
                {busy
                  ? "Joining FairQueue..."
                  : `Join FairQueue for ${requestedSeats} Seat${requestedSeats > 1 ? "s" : ""}`}
              </span>
            </button>
          ) : (
            <p className="text-[11px] text-slate-400">
              {availableSeats} seat(s) are currently available to hold directly above.
            </p>
          )}
        </div>
      )}
    </div>
  );
}

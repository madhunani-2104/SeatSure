import {
  Check,
  CheckCircle2,
  Copy,
  Link2,
  LogOut,
  MailPlus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Trash2,
  UserMinus,
  Users,
  XCircle,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import type { EventSeatOut, GroupBooking } from "../types/api";
import { formatEventDate, formatPrice } from "../utils/format";
import { CountdownTimer } from "./CountdownTimer";
import { StatusBadge } from "./StatusBadge";

interface CreateGroupBoxProps {
  availableSeats: number;
  busy?: boolean;
  onCreate: (payload: {
    name: string;
    target_size: number;
    expiry_minutes: number;
    invite_emails: string[];
  }) => Promise<void> | void;
}

export function CreateGroupBox({
  availableSeats,
  busy = false,
  onCreate,
}: CreateGroupBoxProps) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [targetSize, setTargetSize] = useState(() =>
    Math.min(Math.max(2, availableSeats), 4)
  );
  const [expiryMinutes, setExpiryMinutes] = useState(60);
  const [emailsRaw, setEmailsRaw] = useState("");

  if (availableSeats < 2) {
    return null;
  }

  const maxAllowed = Math.min(20, availableSeats);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const cleanedEmails = emailsRaw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    await onCreate({
      name: name.trim(),
      target_size: Math.min(Math.max(2, targetSize), maxAllowed),
      expiry_minutes: expiryMinutes,
      invite_emails: cleanedEmails,
    });
  };

  return (
    <div className="rounded-2xl bg-navy-950/85 border border-indigo-500/25 p-4 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-indigo-500/20 border border-indigo-400/35 flex items-center justify-center">
            <Users className="w-4 h-4 text-indigo-300" />
          </div>
          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-indigo-200">
              Group Booking
            </h3>
            <p className="text-[11px] text-slate-400">
              Share an invite link so teammates claim adjacent seats together.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-indigo-500/20 hover:bg-indigo-500/30 text-indigo-200 border border-indigo-400/30"
        >
          {open ? "Hide" : "Start Group"}
        </button>
      </div>

      {open && (
        <form onSubmit={handleSubmit} className="space-y-2.5 pt-1">
          <div>
            <label
              htmlFor="gb-name"
              className="block text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1"
            >
              Group Name
            </label>
            <input
              id="gb-name"
              type="text"
              required
              minLength={2}
              maxLength={120}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Engineering Crew"
              className="w-full px-3 py-2 rounded-xl bg-navy-900 border border-indigo-500/25 text-xs text-white focus:outline-none focus:border-violet-500"
            />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label
                htmlFor="gb-size"
                className="block text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1"
              >
                Group Size (2–{maxAllowed})
              </label>
              <input
                id="gb-size"
                type="number"
                min={2}
                max={maxAllowed}
                value={targetSize}
                onChange={(e) => setTargetSize(Number(e.target.value) || 2)}
                className="w-full px-3 py-2 rounded-xl bg-navy-900 border border-indigo-500/25 text-xs text-white focus:outline-none focus:border-violet-500"
              />
            </div>

            <div>
              <label
                htmlFor="gb-expiry"
                className="block text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1"
              >
                Window
              </label>
              <select
                id="gb-expiry"
                value={expiryMinutes}
                onChange={(e) => setExpiryMinutes(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-xl bg-navy-900 border border-indigo-500/25 text-xs text-white focus:outline-none focus:border-violet-500"
              >
                <option value={15}>15 minutes</option>
                <option value={30}>30 minutes</option>
                <option value={60}>60 minutes</option>
                <option value={180}>3 hours</option>
                <option value={720}>12 hours</option>
              </select>
            </div>
          </div>

          <div>
            <label
              htmlFor="gb-emails"
              className="block text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1"
            >
              Invite Emails (optional, comma-separated)
            </label>
            <input
              id="gb-emails"
              type="text"
              value={emailsRaw}
              onChange={(e) => setEmailsRaw(e.target.value)}
              placeholder="teammate@example.com, alex@example.com"
              className="w-full px-3 py-2 rounded-xl bg-navy-900 border border-indigo-500/25 text-xs text-white focus:outline-none focus:border-violet-500"
            />
          </div>

          <button
            type="submit"
            disabled={busy || name.trim().length < 2}
            className="w-full py-2.5 px-4 rounded-xl text-xs font-semibold text-white bg-gradient-to-r from-indigo-600 to-blue-600 hover:from-indigo-500 hover:to-blue-500 disabled:opacity-50 inline-flex items-center justify-center gap-1.5"
          >
            <Users className="w-3.5 h-3.5" />
            <span>{busy ? "Creating Group..." : "Create Group & Invite Link"}</span>
          </button>
        </form>
      )}
    </div>
  );
}

interface GroupDetailCardProps {
  group: GroupBooking;
  availableSeatsForPicker?: EventSeatOut[];
  busy?: boolean;
  onClaimSeat: (groupId: string, seatId?: string) => void;
  onReleaseClaim: (groupId: string) => void;
  onConfirmSeat: (group: GroupBooking) => void;
  onInviteEmail: (groupId: string, email: string) => Promise<void> | void;
  onRotateToken: (groupId: string) => void;
  onRemoveMember: (groupId: string, memberId: string) => void;
  onLeaveGroup: (groupId: string) => void;
  onCancelGroup: (groupId: string) => void;
  onRefresh: () => void;
}

export function GroupDetailCard({
  group,
  availableSeatsForPicker = [],
  busy = false,
  onClaimSeat,
  onReleaseClaim,
  onConfirmSeat,
  onInviteEmail,
  onRotateToken,
  onRemoveMember,
  onLeaveGroup,
  onCancelGroup,
  onRefresh,
}: GroupDetailCardProps) {
  const [inviteEmail, setInviteEmail] = useState("");
  const [selectedSeatId, setSelectedSeatId] = useState("");
  const [copied, setCopied] = useState(false);

  const shareUrl =
    group.invite_token && typeof window !== "undefined"
      ? `${window.location.origin}/groups/join/${group.invite_token}`
      : null;

  const isGroupOpen = group.status === "open";
  const myStatus = group.my_member?.status ?? null;
  const progressPct = Math.min(
    100,
    Math.round((group.confirmed_count / Math.max(group.target_size, 1)) * 100)
  );

  const handleCopy = async () => {
    if (!shareUrl) return;
    try {
      await navigator.clipboard.writeText(shareUrl);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard fallback not fatal
    }
  };

  const handleInviteSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = inviteEmail.trim();
    if (!cleaned) return;
    await onInviteEmail(group.id, cleaned);
    setInviteEmail("");
  };

  return (
    <div className="glass-card rounded-3xl p-5 sm:p-6 border border-indigo-500/25 space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1.5">
            <StatusBadge status={group.status} />
            <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-indigo-500/15 text-indigo-200 border border-indigo-400/25 tabular-nums">
              {group.active_member_count}/{group.target_size} members
            </span>
            {group.is_creator && (
              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-violet-500/20 text-violet-200 border border-violet-400/35">
                Group Creator
              </span>
            )}
          </div>
          <h2 className="text-xl font-extrabold text-white">{group.name}</h2>
          <div className="text-xs text-slate-400 mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
            <Link
              to={`/events/${group.event_id}`}
              className="font-semibold text-violet-300 hover:text-violet-200"
            >
              {group.event_title ?? "Event"}
            </Link>
            {group.event_venue && <span>· {group.event_venue}</span>}
            {group.event_starts_at && (
              <span>· {formatEventDate(group.event_starts_at)}</span>
            )}
            {group.event_price_cents !== null && (
              <span>· {formatPrice(group.event_price_cents)}/seat</span>
            )}
          </div>
        </div>

        {isGroupOpen && (
          <CountdownTimer
            expiresAt={group.expires_at}
            serverTime={group.server_time}
            totalSeconds={3600}
            onExpire={onRefresh}
          />
        )}
      </div>

      {/* Confirmation progress */}
      <div className="rounded-2xl bg-navy-950/85 border border-indigo-500/20 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="font-semibold text-slate-200">
            Group Confirmation Progress
          </span>
          <span className="text-emerald-300 font-bold tabular-nums">
            {group.confirmed_count} / {group.target_size} confirmed ({progressPct}%)
          </span>
        </div>
        <div className="h-2.5 rounded-full bg-navy-900 overflow-hidden flex border border-indigo-500/15">
          <div
            className="bg-emerald-500 transition-all"
            style={{
              width: `${(group.confirmed_count / Math.max(group.target_size, 1)) * 100}%`,
            }}
          />
          <div
            className="bg-amber-400 transition-all"
            style={{
              width: `${(group.claimed_count / Math.max(group.target_size, 1)) * 100}%`,
            }}
          />
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-[11px] pt-1">
          <div className="rounded-xl bg-navy-900/75 px-2.5 py-2 border border-indigo-500/15">
            <div className="text-slate-400">Confirmed</div>
            <div className="text-sm font-bold text-emerald-300 tabular-nums">
              {group.confirmed_count}
            </div>
          </div>
          <div className="rounded-xl bg-navy-900/75 px-2.5 py-2 border border-indigo-500/15">
            <div className="text-slate-400">Seat Claims (Hold)</div>
            <div className="text-sm font-bold text-amber-300 tabular-nums">
              {group.claimed_count}
            </div>
          </div>
          <div className="rounded-xl bg-navy-900/75 px-2.5 py-2 border border-indigo-500/15">
            <div className="text-slate-400">Joined</div>
            <div className="text-sm font-bold text-blue-300 tabular-nums">
              {group.joined_count}
            </div>
          </div>
          <div className="rounded-xl bg-navy-900/75 px-2.5 py-2 border border-indigo-500/15">
            <div className="text-slate-400">Remaining Slots</div>
            <div className="text-sm font-bold text-white tabular-nums">
              {group.remaining_member_slots}
            </div>
          </div>
          <div className="rounded-xl bg-navy-900/75 px-2.5 py-2 border border-indigo-500/15">
            <div className="text-slate-400">Event Seats Open</div>
            <div className="text-sm font-bold text-emerald-200 tabular-nums">
              {group.event_available_seats}
            </div>
          </div>
        </div>
        <p className="text-[11px] text-slate-400">
          Note: A <strong className="text-amber-300">claimed seat</strong> is a temporary group reservation hold. Each member must click <strong className="text-emerald-300">Confirm Booking</strong> before expiration to issue a confirmed ticket.
        </p>
      </div>

      {/* Share Invite Link */}
      {shareUrl && isGroupOpen && (
        <div className="rounded-2xl bg-indigo-500/10 border border-indigo-400/25 p-4 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-indigo-200">
              <Link2 className="w-3.5 h-3.5" />
              <span>Group Invitation Link</span>
            </span>
            {group.is_creator && (
              <button
                type="button"
                disabled={busy}
                onClick={() => onRotateToken(group.id)}
                className="text-[11px] font-medium text-slate-300 hover:text-white inline-flex items-center gap-1 disabled:opacity-50"
              >
                <RefreshCw className="w-3 h-3" />
                <span>Rotate Link</span>
              </button>
            )}
          </div>
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
            <input
              type="text"
              readOnly
              aria-label="Group invitation URL"
              value={shareUrl}
              className="flex-1 px-3 py-2 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-xs font-mono text-slate-200 select-all"
            />
            <button
              type="button"
              onClick={handleCopy}
              className="px-3.5 py-2 rounded-xl text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white inline-flex items-center justify-center gap-1.5 shrink-0"
            >
              {copied ? (
                <>
                  <Check className="w-3.5 h-3.5 text-emerald-300" />
                  <span>Copied</span>
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5" />
                  <span>Copy Link</span>
                </>
              )}
            </button>
          </div>
        </div>
      )}

      {/* Member's personal action area */}
      {isGroupOpen && myStatus === "joined" && (
        <div className="rounded-2xl bg-violet-500/10 border border-violet-400/30 p-4 space-y-3">
          <div className="flex items-center gap-2 text-xs font-bold text-violet-200">
            <Sparkles className="w-4 h-4 text-violet-300" />
            <span>Claim Your Seat in This Group</span>
          </div>
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5">
            {group.event_seating_mode === "assigned" &&
              availableSeatsForPicker.length > 0 && (
                <select
                  aria-label="Choose specific seat (optional)"
                  value={selectedSeatId}
                  onChange={(e) => setSelectedSeatId(e.target.value)}
                  className="px-3 py-2.5 rounded-xl bg-navy-950 border border-indigo-500/25 text-xs text-white"
                >
                  <option value="">
                    Smart Pick (Adjacent to Group)
                  </option>
                  {availableSeatsForPicker.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.seat_label} · {s.section}
                    </option>
                  ))}
                </select>
              )}
            <button
              type="button"
              disabled={busy || group.event_available_seats < 1}
              onClick={() => onClaimSeat(group.id, selectedSeatId || undefined)}
              className="flex-1 py-2.5 px-4 rounded-xl text-xs font-semibold text-white bg-gradient-to-r from-violet-600 to-indigo-600 hover:from-violet-500 hover:to-indigo-500 disabled:opacity-50 inline-flex items-center justify-center gap-1.5"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>
                {busy
                  ? "Reserving Seat..."
                  : selectedSeatId
                    ? "Claim Selected Seat"
                    : "Smart-Claim Group Seat"}
              </span>
            </button>
          </div>
        </div>
      )}

      {myStatus === "claimed" && group.my_member && (
        <div className="rounded-2xl bg-amber-500/12 border border-amber-400/40 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs text-amber-100">
              <strong className="text-amber-300 uppercase tracking-wider">
                Group Reservation Hold (Unconfirmed):
              </strong>{" "}
              {group.my_member.seat_labels.length > 0
                ? `Seat ${group.my_member.seat_labels.join(", ")}`
                : "1 General Admission seat"}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => onConfirmSeat(group)}
              className="flex-1 py-2.5 px-4 rounded-xl text-xs font-semibold text-white bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 disabled:opacity-50 inline-flex items-center justify-center gap-1.5"
            >
              <ShieldCheck className="w-4 h-4" />
              <span>{busy ? "Confirming..." : "Confirm Booking"}</span>
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => onReleaseClaim(group.id)}
              className="py-2.5 px-3.5 rounded-xl text-xs font-medium text-slate-200 bg-navy-950 hover:bg-rose-500/15 hover:text-rose-200 border border-indigo-500/20 disabled:opacity-50 inline-flex items-center gap-1.5"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>Release Claim</span>
            </button>
          </div>
        </div>
      )}

      {myStatus === "confirmed" && (
        <div className="rounded-2xl bg-emerald-500/12 border border-emerald-400/35 px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs text-emerald-200">
          <span className="inline-flex items-center gap-2 font-semibold">
            <CheckCircle2 className="w-4 h-4 text-emerald-300" />
            <span>
              Your group seat is confirmed!
              {group.my_member?.seat_labels.length
                ? ` (${group.my_member.seat_labels.join(", ")})`
                : ""}
            </span>
          </span>
          <Link to="/bookings" className="font-semibold underline text-white">
            View in My Bookings →
          </Link>
        </div>
      )}

      {/* Creator Invite Form */}
      {group.is_creator && isGroupOpen && group.remaining_member_slots > 0 && (
        <form onSubmit={handleInviteSubmit} className="flex flex-col sm:flex-row gap-2">
          <input
            type="email"
            required
            value={inviteEmail}
            onChange={(e) => setInviteEmail(e.target.value)}
            placeholder="Invite teammate by email (tracks as invited)..."
            className="flex-1 px-3 py-2 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-xs text-white focus:outline-none focus:border-violet-500"
          />
          <button
            type="submit"
            disabled={busy || !inviteEmail.trim()}
            className="px-4 py-2 rounded-xl text-xs font-semibold bg-violet-600/25 hover:bg-violet-600/40 text-violet-100 border border-violet-400/35 inline-flex items-center justify-center gap-1.5 disabled:opacity-50"
          >
            <MailPlus className="w-3.5 h-3.5" />
            <span>Invite Email</span>
          </button>
        </form>
      )}

      {/* Members List */}
      <div className="space-y-2">
        <div className="text-xs font-bold uppercase tracking-wider text-slate-400">
          Group Members ({group.members.length})
        </div>
        <div className="space-y-2">
          {group.members.map((m) => (
            <div
              key={m.id}
              className="rounded-xl bg-navy-950/80 border border-indigo-500/15 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs"
            >
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-white truncate">
                    {m.user_name ?? m.invited_email ?? "Pending Invitee"}
                  </span>
                  {m.user_id === group.creator_id && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-violet-500/20 text-violet-200 border border-violet-400/30">
                      Creator
                    </span>
                  )}
                  <StatusBadge status={m.status} />
                  {m.seat_labels.map((lbl) => (
                    <span
                      key={lbl}
                      className="px-1.5 py-0.5 rounded font-mono text-[10px] font-bold bg-indigo-500/20 text-indigo-100 border border-indigo-400/30"
                    >
                      {lbl}
                    </span>
                  ))}
                </div>
                {m.invited_email && m.user_name && (
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    {m.invited_email}
                  </div>
                )}
              </div>

              {group.is_creator &&
                isGroupOpen &&
                m.user_id !== group.creator_id &&
                m.status !== "confirmed" &&
                m.status !== "cancelled" &&
                m.status !== "expired" && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onRemoveMember(group.id, m.id)}
                    className="px-2.5 py-1 rounded-lg text-[11px] font-medium text-slate-300 hover:text-rose-200 bg-navy-900 hover:bg-rose-500/15 border border-indigo-500/20 inline-flex items-center gap-1 disabled:opacity-50"
                  >
                    <UserMinus className="w-3 h-3" />
                    <span>Remove</span>
                  </button>
                )}
            </div>
          ))}
        </div>
      </div>

      {/* Footer Actions */}
      {isGroupOpen && (
        <div className="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-indigo-500/15">
          {!group.is_creator &&
            myStatus &&
            myStatus !== "confirmed" &&
            myStatus !== "cancelled" && (
              <button
                type="button"
                disabled={busy}
                onClick={() => onLeaveGroup(group.id)}
                className="px-3 py-1.5 rounded-xl text-xs font-medium text-slate-300 hover:text-rose-200 bg-navy-950 hover:bg-rose-500/15 border border-indigo-500/20 inline-flex items-center gap-1.5 disabled:opacity-50"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>Leave Group</span>
              </button>
            )}
          {group.is_creator && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onCancelGroup(group.id)}
              className="px-3 py-1.5 rounded-xl text-xs font-medium text-rose-200 bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/35 inline-flex items-center gap-1.5 disabled:opacity-50"
            >
              <XCircle className="w-3.5 h-3.5" />
              <span>Cancel Group</span>
            </button>
          )}
        </div>
      )}
    </div>
  );
}

import type {
  BookingStatus,
  EventStatus,
  GroupBookingStatus,
  GroupMemberStatus,
  HoldStatus,
  WaitlistStatus,
} from "../types/api";

type AnyStatus =
  | HoldStatus
  | BookingStatus
  | EventStatus
  | WaitlistStatus
  | GroupBookingStatus
  | GroupMemberStatus;

const STATUS_STYLES: Record<AnyStatus, string> = {
  active:
    "bg-amber-500/15 text-amber-300 border-amber-500/35",
  confirmed:
    "bg-emerald-500/15 text-emerald-300 border-emerald-500/35",
  published:
    "bg-blue-500/15 text-blue-300 border-blue-500/35",
  released:
    "bg-slate-500/15 text-slate-300 border-slate-500/30",
  expired:
    "bg-rose-500/15 text-rose-300 border-rose-500/30",
  cancelled:
    "bg-rose-500/15 text-rose-300 border-rose-500/30",
  waiting:
    "bg-violet-500/15 text-violet-200 border-violet-400/35",
  offered:
    "bg-amber-500/20 text-amber-200 border-amber-400/45",
  accepted:
    "bg-emerald-500/15 text-emerald-300 border-emerald-500/35",
  open:
    "bg-indigo-500/20 text-indigo-200 border-indigo-400/40",
  completed:
    "bg-emerald-500/15 text-emerald-300 border-emerald-500/35",
  invited:
    "bg-slate-500/20 text-slate-200 border-slate-400/35",
  joined:
    "bg-blue-500/15 text-blue-200 border-blue-400/35",
  claimed:
    "bg-amber-500/20 text-amber-200 border-amber-400/45",
};

export function StatusBadge({ status }: { status: AnyStatus }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold uppercase tracking-wider border ${STATUS_STYLES[status]}`}
    >
      {status}
    </span>
  );
}

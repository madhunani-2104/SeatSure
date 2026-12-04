import type { BookingStatus, EventStatus, HoldStatus } from "../types/api";

type AnyStatus = HoldStatus | BookingStatus | EventStatus;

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

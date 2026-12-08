import { Check, Info, Lock, Sparkles, Wand2 } from "lucide-react";
import { useMemo } from "react";
import type {
  EventSeatMapResponse,
  EventSeatOut,
  SeatSuggestionOut,
} from "../types/api";

interface SeatMapPickerProps {
  seatMap: EventSeatMapResponse;
  selectedSeatIds?: string[];
  onToggleSeat?: (seat: EventSeatOut) => void;
  onApplySuggestion?: (suggestion: SeatSuggestionOut) => void;
  mode?: "select" | "manage";
  disabled?: boolean;
  maxSelectable?: number;
  busySeatId?: string | null;
}

const LEGEND_ITEMS = [
  {
    label: "Available",
    swatch: "bg-navy-900 border-indigo-400/50",
  },
  {
    label: "Selected",
    swatch: "bg-gradient-to-br from-violet-500 to-blue-500 border-violet-300",
  },
  {
    label: "Held",
    swatch: "bg-amber-500/25 border-amber-400/60",
  },
  {
    label: "Booked",
    swatch: "bg-rose-500/20 border-rose-400/45",
  },
  {
    label: "Disabled",
    swatch: "bg-slate-800/70 border-slate-600/40 opacity-60",
  },
];

export function SeatMapPicker({
  seatMap,
  selectedSeatIds = [],
  onToggleSeat,
  onApplySuggestion,
  mode = "select",
  disabled = false,
  maxSelectable = 50,
  busySeatId = null,
}: SeatMapPickerProps) {
  const selectedSet = useMemo(
    () => new Set(selectedSeatIds),
    [selectedSeatIds]
  );

  const recommendedSeatSet = useMemo(() => {
    const first = seatMap.suggestions[0];
    return new Set(first ? first.seat_ids : []);
  }, [seatMap.suggestions]);

  const rowsGrouped = useMemo(() => {
    const groups: Array<{
      rowIndex: number;
      rowLabel: string;
      section: string;
      seats: EventSeatOut[];
    }> = [];
    const byIdx = new Map<number, (typeof groups)[number]>();

    for (const seat of seatMap.seats) {
      let group = byIdx.get(seat.row_index);
      if (!group) {
        group = {
          rowIndex: seat.row_index,
          rowLabel: seat.row_label,
          section: seat.section,
          seats: [],
        };
        byIdx.set(seat.row_index, group);
        groups.push(group);
      }
      group.seats.push(seat);
    }

    groups.sort((a, b) => a.rowIndex - b.rowIndex);
    for (const g of groups) {
      g.seats.sort((a, b) => a.seat_number - b.seat_number);
    }
    return groups;
  }, [seatMap.seats]);

  const selectionLimitReached =
    mode === "select" && selectedSeatIds.length >= maxSelectable;

  return (
    <div className="space-y-5">
      {/* Smart Seat Suggestions (attendee selection mode) */}
      {mode === "select" && (
        <div className="rounded-2xl bg-navy-950/85 border border-violet-500/25 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-violet-500/30 to-blue-500/30 border border-violet-400/40 flex items-center justify-center">
                <Sparkles className="w-3.5 h-3.5 text-violet-300" />
              </div>
              <div>
                <h3 className="text-xs font-bold uppercase tracking-wider text-violet-200">
                  Smart Seat Suggestions
                </h3>
                <p className="text-[11px] text-slate-400">
                  Ranked live by center-stage proximity and contiguous row availability.
                </p>
              </div>
            </div>
            <span className="text-[11px] font-mono text-indigo-300">
              {seatMap.summary.available_seats} open / {seatMap.summary.enabled_seats} active
            </span>
          </div>

          {seatMap.suggestion_note && (
            <div className="flex items-start gap-2 rounded-xl bg-indigo-500/10 border border-indigo-400/25 px-3 py-2 text-xs text-indigo-200">
              <Info className="w-4 h-4 text-blue-300 shrink-0 mt-0.5" />
              <span>{seatMap.suggestion_note}</span>
            </div>
          )}

          {seatMap.suggestions.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
              {seatMap.suggestions.map((sug, idx) => {
                const isApplied =
                  sug.seat_ids.length > 0 &&
                  sug.seat_ids.length === selectedSeatIds.length &&
                  sug.seat_ids.every((id) => selectedSet.has(id));
                return (
                  <div
                    key={`${sug.kind}-${idx}`}
                    className={`rounded-xl p-3 border transition-all flex flex-col justify-between gap-2.5 ${
                      isApplied
                        ? "bg-violet-600/20 border-violet-400/60 shadow-md shadow-violet-950/40"
                        : "bg-navy-900/75 border-indigo-500/20 hover:border-violet-400/40"
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="flex items-center justify-between gap-1.5">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider border ${
                            sug.is_adjacent
                              ? "bg-emerald-500/15 text-emerald-300 border-emerald-400/35"
                              : "bg-amber-500/15 text-amber-200 border-amber-400/35"
                          }`}
                        >
                          {sug.is_adjacent ? "Adjacent" : "Alternative"}
                        </span>
                        <span className="text-[11px] font-mono text-violet-300">
                          {Math.round(sug.average_score)}% match
                        </span>
                      </div>
                      <div className="text-xs font-bold text-white">
                        {sug.seat_labels.join(", ")}
                      </div>
                      <p className="text-[11px] text-slate-400 leading-snug">
                        {sug.reason}
                      </p>
                    </div>

                    {onApplySuggestion && !disabled && (
                      <button
                        type="button"
                        onClick={() => onApplySuggestion(sug)}
                        className={`w-full py-1.5 px-2.5 rounded-lg text-[11px] font-semibold inline-flex items-center justify-center gap-1.5 transition-all ${
                          isApplied
                            ? "bg-violet-500 text-white"
                            : "bg-indigo-500/20 hover:bg-violet-600 text-indigo-100 border border-indigo-400/30"
                        }`}
                      >
                        {isApplied ? (
                          <>
                            <Check className="w-3.5 h-3.5" />
                            <span>Selected</span>
                          </>
                        ) : (
                          <>
                            <Wand2 className="w-3.5 h-3.5" />
                            <span>Apply Pick</span>
                          </>
                        )}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Stage Banner & Legend */}
      <div className="rounded-2xl bg-navy-950/90 border border-indigo-500/20 p-4 sm:p-5 space-y-4">
        <div className="space-y-1.5 text-center">
          <div className="mx-auto max-w-md h-2 rounded-full bg-gradient-to-r from-transparent via-violet-500/75 to-transparent shadow-lg shadow-violet-500/30" />
          <div className="text-[10px] font-bold uppercase tracking-[0.22em] text-indigo-300/85">
            Stage / Front View
          </div>
        </div>

        <div
          className="flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-[11px] text-slate-300"
          aria-label="Seat map legend"
        >
          {LEGEND_ITEMS.map((item) => (
            <span key={item.label} className="inline-flex items-center gap-1.5">
              <span
                className={`w-3.5 h-3.5 rounded border inline-block ${item.swatch}`}
              />
              <span>{item.label}</span>
            </span>
          ))}
        </div>

        {/* Scrollable Responsive Seat Grid */}
        <div className="overflow-x-auto pb-2">
          <div className="inline-flex flex-col gap-2 min-w-full items-center">
            {rowsGrouped.map((row, rIdx) => {
              const prevSection =
                rIdx > 0 ? rowsGrouped[rIdx - 1].section : null;
              const showSectionHeader = row.section !== prevSection;

              return (
                <div key={row.rowLabel} className="w-full flex flex-col items-center">
                  {showSectionHeader && (
                    <div className="w-full max-w-2xl flex items-center gap-2 my-1">
                      <div className="flex-1 h-px bg-indigo-500/15" />
                      <span className="text-[10px] font-semibold uppercase tracking-widest text-indigo-300/75">
                        {row.section}
                      </span>
                      <div className="flex-1 h-px bg-indigo-500/15" />
                    </div>
                  )}

                  <div className="flex items-center gap-1.5 sm:gap-2">
                    <span className="w-6 text-right font-mono text-[11px] font-bold text-slate-400 shrink-0">
                      {row.rowLabel}
                    </span>

                    <div className="flex items-center gap-1 sm:gap-1.5">
                      {row.seats.map((seat) => {
                        const isSelected = selectedSet.has(seat.id);
                        const isSuggested =
                          mode === "select" &&
                          seat.status === "available" &&
                          recommendedSeatSet.has(seat.id);
                        const isBusy = busySeatId === seat.id;

                        const canClickInSelect =
                          mode === "select" &&
                          !disabled &&
                          seat.status === "available" &&
                          (isSelected || !selectionLimitReached);

                        const canClickInManage =
                          mode === "manage" &&
                          !disabled &&
                          !isBusy &&
                          (seat.status === "available" ||
                            seat.status === "disabled");

                        const interactive =
                          canClickInSelect || canClickInManage;

                        let seatClasses =
                          "bg-navy-900 text-slate-200 border-indigo-400/45 hover:border-violet-400 hover:bg-violet-500/20 hover:scale-105";
                        if (isSelected) {
                          seatClasses =
                            "bg-gradient-to-br from-violet-500 to-blue-500 text-white border-violet-200 ring-2 ring-violet-400/50 scale-105 shadow-md shadow-violet-600/40";
                        } else if (seat.status === "held") {
                          seatClasses = seat.held_by_current_user
                            ? "bg-amber-500/35 text-amber-100 border-amber-300 ring-1 ring-amber-400/40 cursor-not-allowed"
                            : "bg-amber-500/20 text-amber-300/90 border-amber-500/45 cursor-not-allowed";
                        } else if (seat.status === "booked") {
                          seatClasses = seat.booked_by_current_user
                            ? "bg-emerald-500/25 text-emerald-200 border-emerald-400/60 cursor-not-allowed"
                            : "bg-rose-500/18 text-rose-300/75 border-rose-500/35 cursor-not-allowed";
                        } else if (seat.status === "disabled") {
                          seatClasses =
                            mode === "manage"
                              ? "bg-slate-800/80 text-slate-400 border-slate-500/50 hover:border-emerald-400/60 hover:text-emerald-200"
                              : "bg-slate-900/70 text-slate-600 border-slate-700/50 opacity-55 cursor-not-allowed line-through";
                        } else if (isSuggested) {
                          seatClasses =
                            "bg-violet-950/90 text-violet-100 border-violet-400/80 ring-1 ring-violet-400/45 hover:bg-violet-600/35 hover:scale-105";
                        }

                        if (!interactive && seat.status === "available" && selectionLimitReached) {
                          seatClasses =
                            "bg-navy-900/60 text-slate-500 border-indigo-500/20 cursor-not-allowed opacity-70";
                        }

                        const statusLabel = isSelected
                          ? "selected"
                          : seat.status;

                        return (
                          <button
                            key={seat.id}
                            type="button"
                            disabled={!interactive}
                            aria-label={`Seat ${seat.seat_label} (${seat.section}, ${statusLabel})`}
                            aria-pressed={
                              mode === "select"
                                ? isSelected
                                : seat.is_disabled
                            }
                            title={`${seat.seat_label} · ${seat.section} · ${statusLabel}${
                              seat.held_by_current_user ? " (your hold)" : ""
                            }`}
                            onClick={() => interactive && onToggleSeat?.(seat)}
                            className={`relative min-w-[32px] h-8 sm:min-w-[36px] sm:h-9 px-1 rounded-lg border text-[10px] sm:text-[11px] font-mono font-semibold transition-all duration-150 flex items-center justify-center ${seatClasses}`}
                          >
                            {isBusy ? (
                              "…"
                            ) : seat.status === "booked" ? (
                              <Lock className="w-3 h-3 opacity-75" />
                            ) : (
                              seat.seat_label
                            )}
                          </button>
                        );
                      })}
                    </div>

                    <span className="w-6 text-left font-mono text-[11px] font-bold text-slate-400 shrink-0">
                      {row.rowLabel}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Summary Counters */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-2 border-t border-indigo-500/15 text-center text-[11px]">
          <div className="rounded-lg bg-navy-900/70 px-2.5 py-1.5 border border-emerald-500/20">
            <span className="font-bold text-emerald-300 tabular-nums">
              {seatMap.summary.available_seats}
            </span>{" "}
            <span className="text-slate-400">Available</span>
          </div>
          <div className="rounded-lg bg-navy-900/70 px-2.5 py-1.5 border border-amber-500/20">
            <span className="font-bold text-amber-300 tabular-nums">
              {seatMap.summary.held_seats}
            </span>{" "}
            <span className="text-slate-400">Held</span>
          </div>
          <div className="rounded-lg bg-navy-900/70 px-2.5 py-1.5 border border-rose-500/20">
            <span className="font-bold text-rose-300 tabular-nums">
              {seatMap.summary.booked_seats}
            </span>{" "}
            <span className="text-slate-400">Booked</span>
          </div>
          <div className="rounded-lg bg-navy-900/70 px-2.5 py-1.5 border border-slate-500/20">
            <span className="font-bold text-slate-300 tabular-nums">
              {seatMap.summary.disabled_seats}
            </span>{" "}
            <span className="text-slate-400">Disabled</span>
          </div>
        </div>
      </div>
    </div>
  );
}

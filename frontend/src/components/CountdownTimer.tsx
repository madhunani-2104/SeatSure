import { Clock } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { formatCountdown } from "../utils/format";

interface CountdownTimerProps {
  expiresAt: string;
  serverTime: string;
  onExpire?: () => void;
  showProgress?: boolean;
  totalSeconds?: number;
}

export function CountdownTimer({
  expiresAt,
  serverTime,
  onExpire,
  showProgress = false,
  totalSeconds = 120,
}: CountdownTimerProps) {
  // Compute clock skew once per server snapshot so countdown tracks backend UTC time.
  const serverOffsetMs = useMemo(() => {
    const serverMs = Date.parse(serverTime);
    if (Number.isNaN(serverMs)) {
      return 0;
    }
    return serverMs - Date.now();
  }, [serverTime]);

  const expiresMs = useMemo(() => Date.parse(expiresAt), [expiresAt]);

  const [remainingMs, setRemainingMs] = useState<number>(() =>
    Math.max(0, expiresMs - (Date.now() + serverOffsetMs))
  );

  const expiredFiredRef = useRef(false);

  useEffect(() => {
    expiredFiredRef.current = false;
    const update = () => {
      const next = Math.max(0, expiresMs - (Date.now() + serverOffsetMs));
      setRemainingMs(next);
      if (next <= 0 && !expiredFiredRef.current) {
        expiredFiredRef.current = true;
        onExpire?.();
      }
    };
    update();
    const timer = window.setInterval(update, 500);
    return () => window.clearInterval(timer);
  }, [expiresMs, serverOffsetMs, onExpire]);

  const secondsLeft = Math.ceil(remainingMs / 1000);
  const isUrgent = secondsLeft > 0 && secondsLeft <= 30;
  const isExpired = secondsLeft <= 0;
  const progressPct = Math.min(
    100,
    Math.max(0, (remainingMs / (totalSeconds * 1000)) * 100)
  );

  return (
    <div className={showProgress ? "w-full space-y-1.5" : "inline-block"}>
      <span
        className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-mono text-xs font-semibold tabular-nums border transition-all ${
          isExpired
            ? "bg-rose-500/15 text-rose-300 border-rose-500/35"
            : isUrgent
              ? "bg-rose-500/20 text-rose-200 border-rose-400/50 animate-pulse shadow-sm shadow-rose-500/30"
              : "bg-amber-500/15 text-amber-200 border-amber-500/30"
        }`}
      >
        {!isExpired && (
          <span
            className={`w-1.5 h-1.5 rounded-full animate-ping ${
              isUrgent ? "bg-rose-400" : "bg-amber-400"
            }`}
          />
        )}
        <Clock className="w-3.5 h-3.5" />
        {isExpired ? "00:00 (Expired)" : `${formatCountdown(remainingMs)} left`}
      </span>

      {showProgress && (
        <div className="w-full h-1.5 rounded-full bg-navy-950 overflow-hidden border border-indigo-500/15">
          <div
            className={`h-full rounded-full transition-all duration-500 ${
              isUrgent
                ? "bg-gradient-to-r from-rose-500 to-orange-500"
                : "bg-gradient-to-r from-amber-400 to-violet-500"
            }`}
            style={{ width: `${progressPct}%` }}
          />
        </div>
      )}
    </div>
  );
}

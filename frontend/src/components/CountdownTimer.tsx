import { Clock } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { formatCountdown } from "../utils/format";

interface CountdownTimerProps {
  expiresAt: string;
  serverTime: string;
  onExpire?: () => void;
}

export function CountdownTimer({
  expiresAt,
  serverTime,
  onExpire,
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

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-mono text-xs font-semibold tabular-nums border ${
        isExpired
          ? "bg-rose-500/15 text-rose-300 border-rose-500/35"
          : isUrgent
            ? "bg-rose-500/15 text-rose-200 border-rose-500/40 animate-pulse"
            : "bg-amber-500/15 text-amber-200 border-amber-500/30"
      }`}
    >
      <Clock className="w-3.5 h-3.5" />
      {isExpired ? "00:00 (Expired)" : `${formatCountdown(remainingMs)} left`}
    </span>
  );
}

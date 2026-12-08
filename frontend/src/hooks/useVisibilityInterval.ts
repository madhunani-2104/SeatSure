import { useEffect, useRef } from "react";

/**
 * Run an interval callback only when enabled and the browser tab is visible,
 * triggering an immediate sync when returning to the tab.
 */
export function useVisibilityInterval(
  callback: () => void,
  intervalMs: number,
  enabled = true
): void {
  const savedCallback = useRef(callback);

  useEffect(() => {
    savedCallback.current = callback;
  }, [callback]);

  useEffect(() => {
    if (!enabled) {
      return;
    }

    const tick = () => {
      if (typeof document !== "undefined" && document.hidden) {
        return;
      }
      savedCallback.current();
    };

    const timer = window.setInterval(tick, intervalMs);
    const onVisibilityChange = () => {
      if (!document.hidden) {
        savedCallback.current();
      }
    };

    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [intervalMs, enabled]);
}

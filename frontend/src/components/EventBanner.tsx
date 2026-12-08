import { Sparkles } from "lucide-react";
import type { EventItem } from "../types/api";
import { inferEventCategory } from "../utils/eventVisuals";

interface EventBannerProps {
  event: Pick<EventItem, "title" | "description" | "venue" | "price_cents" | "category">;
  heightClass?: string;
  priceLabel?: string;
}

export function EventBanner({
  event,
  heightClass = "h-36",
  priceLabel,
}: EventBannerProps) {
  const theme = inferEventCategory(event);

  return (
    <div
      className={`relative overflow-hidden rounded-xl bg-navy-950 border border-indigo-500/20 ${heightClass}`}
    >
      <div
        className={`absolute inset-0 bg-gradient-to-br ${theme.gradient} animated-gradient-wave transition-transform duration-500 ease-out group-hover:scale-110`}
      />
      {/* Futuristic geometric SVG wave */}
      <svg
        viewBox="0 0 400 160"
        preserveAspectRatio="none"
        className="absolute inset-0 w-full h-full opacity-35 transition-transform duration-700 ease-out group-hover:scale-105"
      >
        <defs>
          <linearGradient id={`grad-${theme.category}`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor={theme.accent} stopOpacity="0.6" />
            <stop offset="100%" stopColor="#3b82f6" stopOpacity="0.05" />
          </linearGradient>
        </defs>
        <path
          d="M0,115 C90,70 180,150 280,90 C330,60 370,75 400,60 L400,160 L0,160 Z"
          fill={`url(#grad-${theme.category})`}
        />
        <circle cx="330" cy="42" r="28" fill={theme.accent} fillOpacity="0.16" />
        <circle cx="72" cy="36" r="18" fill="#60a5fa" fillOpacity="0.14" />
      </svg>

      <div className="relative z-10 h-full p-3.5 flex flex-col justify-between">
        <div className="flex items-center justify-between gap-2">
          <span
            className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border backdrop-blur-md ${theme.badgeClass}`}
          >
            <Sparkles className="w-3 h-3" />
            {theme.category}
          </span>
          {priceLabel && (
            <span className="px-2.5 py-0.5 rounded-lg text-xs font-bold bg-navy-950/80 text-white border border-indigo-400/30 backdrop-blur-md">
              {priceLabel}
            </span>
          )}
        </div>
        <div className="text-[11px] font-mono text-indigo-200/80 truncate">
          {event.venue}
        </div>
      </div>
    </div>
  );
}

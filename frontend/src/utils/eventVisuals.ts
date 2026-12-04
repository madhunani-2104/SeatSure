import type { EventItem } from "../types/api";

export type EventCategory =
  | "Technology"
  | "Conference"
  | "Workshop"
  | "Music & Arts"
  | "Business"
  | "Community";

export interface CategoryTheme {
  category: EventCategory;
  gradient: string;
  accent: string;
  badgeClass: string;
}

const THEMES: Record<EventCategory, CategoryTheme> = {
  Technology: {
    category: "Technology",
    gradient: "from-violet-600/35 via-indigo-600/25 to-cyan-500/25",
    accent: "#8b5cf6",
    badgeClass: "bg-violet-500/20 text-violet-200 border-violet-400/35",
  },
  Conference: {
    category: "Conference",
    gradient: "from-blue-600/35 via-indigo-600/25 to-purple-600/25",
    accent: "#3b82f6",
    badgeClass: "bg-blue-500/20 text-blue-200 border-blue-400/35",
  },
  Workshop: {
    category: "Workshop",
    gradient: "from-cyan-500/30 via-blue-600/25 to-violet-600/25",
    accent: "#06b6d4",
    badgeClass: "bg-cyan-500/20 text-cyan-200 border-cyan-400/35",
  },
  "Music & Arts": {
    category: "Music & Arts",
    gradient: "from-fuchsia-600/35 via-purple-600/25 to-indigo-600/25",
    accent: "#d946ef",
    badgeClass: "bg-fuchsia-500/20 text-fuchsia-200 border-fuchsia-400/35",
  },
  Business: {
    category: "Business",
    gradient: "from-indigo-600/35 via-blue-700/25 to-emerald-500/20",
    accent: "#6366f1",
    badgeClass: "bg-indigo-500/20 text-indigo-200 border-indigo-400/35",
  },
  Community: {
    category: "Community",
    gradient: "from-emerald-500/25 via-teal-600/25 to-blue-600/25",
    accent: "#10b981",
    badgeClass: "bg-emerald-500/20 text-emerald-200 border-emerald-400/35",
  },
};

export function inferEventCategory(event: Pick<EventItem, "title" | "description" | "venue">): CategoryTheme {
  const haystack = `${event.title} ${event.description} ${event.venue}`.toLowerCase();
  if (/(tech|ai|cloud|software|code|dev|cyber|data|api|hackathon|engineering)/.test(haystack)) {
    return THEMES.Technology;
  }
  if (/(workshop|bootcamp|lab|hands-on|training)/.test(haystack)) {
    return THEMES.Workshop;
  }
  if (/(music|concert|jazz|festival|art|band|dj|live)/.test(haystack)) {
    return THEMES["Music & Arts"];
  }
  if (/(startup|founder|business|finance|product|leadership)/.test(haystack)) {
    return THEMES.Business;
  }
  if (/(summit|conference|expo|symposium|keynote|forum|launch)/.test(haystack)) {
    return THEMES.Conference;
  }
  return THEMES.Community;
}

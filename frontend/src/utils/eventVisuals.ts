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

export function inferEventCategory(
  event: Pick<EventItem, "title" | "description" | "venue" | "category">
): CategoryTheme {
  if (event.category && event.category in THEMES) {
    return THEMES[event.category as EventCategory];
  }
  const titleLower = event.title.toLowerCase();
  const fullLower = `${event.title} ${event.description} ${event.venue}`.toLowerCase();

  // Check primary format keywords in title first with word boundaries so
  // substrings inside unrelated words (e.g. "open-air" or "Jayamahal") never hijack categories.
  if (/\b(concert|festival|synthwave|electronic|music|jazz|band|dj)\b/.test(titleLower)) {
    return THEMES["Music & Arts"];
  }
  if (/\b(workshop|bootcamp|hands-on|lab|training)\b/.test(titleLower)) {
    return THEMES.Workshop;
  }
  if (/\b(founders|roundtable|business|startup|finance|leadership)\b/.test(titleLower)) {
    return THEMES.Business;
  }
  if (/\b(meetup|lightning talks|community|open source)\b/.test(titleLower)) {
    return THEMES.Community;
  }
  if (/\b(expo|conference|symposium|forum|fintech)\b/.test(titleLower)) {
    return THEMES.Conference;
  }
  if (/\b(tech|ai|cloud|software|code|dev|cyber|data|api|hackathon|engineering|kubernetes|postgresql|typescript|summit)\b/.test(titleLower)) {
    return THEMES.Technology;
  }

  // Fallback to full text with strict word boundaries
  if (/\b(concert|festival|music|jazz|band|dj)\b/.test(fullLower)) {
    return THEMES["Music & Arts"];
  }
  if (/\b(workshop|bootcamp|hands-on|lab|training)\b/.test(fullLower)) {
    return THEMES.Workshop;
  }
  if (/\b(founders|roundtable|business|startup|finance|leadership)\b/.test(fullLower)) {
    return THEMES.Business;
  }
  if (/\b(meetup|community|open source|lightning talks)\b/.test(fullLower)) {
    return THEMES.Community;
  }
  if (/\b(conference|expo|symposium|keynote|forum|summit)\b/.test(fullLower)) {
    return THEMES.Conference;
  }
  if (/\b(tech|technology|ai|cloud|software|developer|cyber|data|hackathon|engineering)\b/.test(fullLower)) {
    return THEMES.Technology;
  }
  return THEMES.Community;
}

import {
  ArrowRight,
  Armchair,
  Bot,
  Calendar,
  Info,
  MapPin,
  RotateCcw,
  Send,
  ShieldAlert,
  Sparkles,
  Ticket,
  Timer,
  Users,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import type { AssistantAction, AssistantQueryResponse } from "../types/api";
import { formatEventDate, formatPrice } from "../utils/format";

interface ChatMessage {
  id: string;
  sender: "user" | "assistant";
  text: string;
  data?: AssistantQueryResponse;
}

const PROMPT_GROUPS = [
  {
    title: "Discover Events",
    prompts: [
      "Find technology events",
      "Find free events",
      "Show workshops",
      "Show events with at least 3 seats available",
      "Recommend workshops under $40 next week",
    ],
  },
  {
    title: "Seats, FairQueue & Groups",
    prompts: [
      "Suggest the best seats",
      "How does FairQueue work?",
      "Show my FairQueue status",
      "Show my group bookings",
    ],
  },
  {
    title: "Availability & Booking",
    prompts: [
      "How many seats are available?",
      "I want to book 2 seats",
    ],
  },
  {
    title: "Your Bookings & Policy",
    prompts: [
      "Show my upcoming bookings",
      "How do cancellations work?",
    ],
  },
];

export function AssistantPage() {
  const navigate = useNavigate();
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [limitationNote, setLimitationNote] = useState(
    "Event discovery uses live PostgreSQL inventory. Private booking, queue, and group data stays scoped to your account."
  );
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "intro",
      sender: "assistant",
      text: "Welcome to the dedicated SeatSure Booking Assistant. Ask me to search live events, check exact seat availability, inspect your upcoming bookings, or guide you into a hold & checkout flow.",
    },
  ]);

  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, sending]);

  const sendPrompt = async (promptText: string) => {
    const trimmed = promptText.trim();
    if (!trimmed || sending) return;

    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, sender: "user", text: trimmed },
    ]);
    const conversationHistory = messages
      .filter((message) => message.id !== "intro")
      .slice(-12)
      .map((message) => ({
        role: message.sender,
        content: message.text.slice(0, 500),
      }));
    setInput("");
    setSending(true);

    try {
      const response = await api.queryAssistant({
        message: trimmed,
        conversation_history: conversationHistory,
      });
      if (response.limitation_note) {
        setLimitationNote(response.limitation_note);
      }
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          sender: "assistant",
          text: response.reply,
          data: response,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          sender: "assistant",
          text:
            err instanceof ApiError
              ? err.message
              : "Unable to reach the SeatSure Assistant endpoint.",
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    sendPrompt(input);
  };

  const handleActionClick = (action: AssistantAction) => {
    if (action.kind === "confirm_hold_intent" && action.seat_count) {
      navigate(`${action.target_path}?seats=${action.seat_count}`);
    } else {
      navigate(action.target_path);
    }
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-violet-500/15 border border-violet-400/30 text-violet-200 text-xs font-semibold mb-2">
            <Sparkles className="w-3.5 h-3.5 text-violet-300" />
            <span>AI Concierge · Live PostgreSQL Inventory</span>
          </div>
          <h1 className="text-3xl font-extrabold text-white tracking-tight">
            SeatSure AI Booking Assistant
          </h1>
        </div>
      </div>

      {/* Honest LLM Limitation Notice */}
      <div className="glass-card rounded-2xl px-4 py-3 border-blue-500/30 flex items-start gap-3 text-xs text-blue-100">
        <Info className="w-4 h-4 text-blue-400 shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold text-white">Assistant Mode:</span>{" "}
          <span>{limitationNote}</span>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Prompts & Guardrails */}
        <div className="lg:col-span-4 space-y-4">
          <div className="glass-card rounded-2xl p-5 space-y-4">
            <h2 className="text-xs font-bold uppercase tracking-wider text-indigo-300">
              Try Asking
            </h2>
            {PROMPT_GROUPS.map((group) => (
              <div key={group.title} className="space-y-2">
                <div className="text-[11px] font-semibold text-slate-400">
                  {group.title}
                </div>
                <div className="flex flex-col gap-1.5">
                  {group.prompts.map((p) => (
                    <button
                      key={p}
                      type="button"
                      disabled={sending}
                      onClick={() => sendPrompt(p)}
                      className="text-left px-3 py-2 rounded-xl text-xs text-slate-200 bg-navy-950/85 hover:bg-violet-600/20 border border-indigo-500/20 hover:border-violet-400/40 transition-all"
                    >
                      {p}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>

          <div className="glass-card rounded-2xl p-5 space-y-2 border-amber-500/25">
            <div className="flex items-center gap-2 text-xs font-bold text-amber-300">
              <ShieldAlert className="w-4 h-4" />
              <span>Safety Guardrails</span>
            </div>
            <ul className="text-xs text-slate-300 space-y-1.5 leading-relaxed">
              <li>• Queries real PostgreSQL events, seats, FairQueue entries, groups, and bookings scoped to your JWT.</li>
              <li>• Never invents events, prices, or fake booking confirmations.</li>
              <li>• Read-only: holds and cancellations always require your explicit confirmation.</li>
            </ul>
          </div>
        </div>

        {/* Right Chat Workspace */}
        <div className="lg:col-span-8 glass-card rounded-3xl border-violet-500/30 flex flex-col h-[600px] max-h-[75vh] overflow-hidden">
          <div className="px-5 py-3.5 border-b border-indigo-500/20 bg-gradient-to-r from-violet-950/70 via-navy-900/90 to-blue-950/70 flex items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-violet-500 to-blue-600 flex items-center justify-center shadow-md shadow-violet-600/30">
                <Bot className="w-5 h-5 text-white" />
              </div>
              <div>
                <div className="text-sm font-bold text-white">
                  SeatSure Assistant
                </div>
                <div className="text-[11px] text-violet-300">
                  {messages.slice().reverse().find((message) => message.data)?.data?.model_label ??
                    "OpenRouter when available · rule-based fallback always ready"}
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() =>
                setMessages([
                  {
                    id: `intro-${Date.now()}`,
                    sender: "assistant",
                    text: "Chat cleared. Ask me to search live events, check exact seat availability, inspect your upcoming bookings, or guide you into a hold & checkout flow.",
                  },
                ])
              }
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-medium text-slate-300 hover:text-white bg-navy-950/80 border border-indigo-500/25 transition-colors"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Clear</span>
            </button>
          </div>

          <div
            ref={scrollRef}
            className="flex-1 overflow-y-auto p-5 space-y-4"
          >
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col ${
                  msg.sender === "user" ? "items-end" : "items-start"
                }`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-line ${
                    msg.sender === "user"
                      ? "bg-gradient-to-r from-violet-600 to-blue-600 text-white rounded-br-sm"
                      : "bg-navy-950/90 border border-indigo-500/20 text-slate-100 rounded-bl-sm"
                  }`}
                >
                  {msg.text}
                </div>

                {msg.data && msg.data.events.length > 0 && (
                  <div className="mt-3 w-full max-w-xl grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {msg.data.events.map((ev) => (
                      <button
                        key={ev.id}
                        type="button"
                        onClick={() => navigate(`/events/${ev.id}`)}
                        className="text-left p-3.5 rounded-2xl bg-navy-950/90 hover:bg-navy-800/90 border border-indigo-500/25 hover:border-violet-400/50 transition-all"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="font-bold text-xs text-white line-clamp-1">
                            {ev.title}
                          </span>
                          <span className="text-[11px] font-semibold text-emerald-300 shrink-0 tabular-nums">
                            {ev.availability.available_seats} left
                          </span>
                        </div>
                        <div className="mt-1.5 space-y-1 text-[11px] text-slate-400">
                          <div className="flex items-center gap-1.5">
                            <Calendar className="w-3 h-3 text-violet-400" />
                            <span>{formatEventDate(ev.starts_at)}</span>
                          </div>
                          <div className="flex items-center justify-between">
                            <span className="inline-flex items-center gap-1 truncate">
                              <MapPin className="w-3 h-3 text-blue-400" />
                              {ev.venue}
                            </span>
                            <span className="font-semibold text-blue-300">
                              {formatPrice(ev.price_cents)}
                            </span>
                          </div>
                        </div>
                      </button>
                    ))}
                  </div>
                )}

                {msg.data && msg.data.bookings.length > 0 && (
                  <div className="mt-3 w-full max-w-xl space-y-2">
                    {msg.data.bookings.map((b) => (
                      <div
                        key={b.id}
                        className="p-3.5 rounded-2xl bg-navy-950/90 border border-indigo-500/20 flex items-center justify-between gap-3 text-xs"
                      >
                        <div>
                          <div className="flex items-center gap-2">
                            <Ticket className="w-3.5 h-3.5 text-violet-400" />
                            <span className="font-bold text-white">
                              {b.event_title ?? "Event"}
                            </span>
                          </div>
                          <div className="text-slate-400 mt-0.5">
                            {b.seat_count} seat(s) · Ref #{b.id.slice(0, 8)} ·{" "}
                            {formatEventDate(b.event_starts_at)}
                          </div>
                        </div>
                        <StatusBadge status={b.status} />
                      </div>
                    ))}
                  </div>
                )}

                {msg.data && msg.data.holds.length > 0 && (
                  <div className="mt-3 w-full max-w-xl space-y-2">
                    {msg.data.holds.map((hold) => (
                      <div
                        key={hold.id}
                        className="flex items-center justify-between gap-3 rounded-2xl border border-amber-500/25 bg-amber-950/20 p-3.5 text-xs"
                      >
                        <div>
                          <div className="flex items-center gap-2 font-bold text-white">
                            <Timer className="h-3.5 w-3.5 text-amber-300" />
                            {hold.event_title ?? "Event"} · {hold.seat_count} seat(s)
                          </div>
                          <div className="mt-1 text-[11px] text-slate-400">
                            {hold.seat_labels?.length
                              ? hold.seat_labels.join(", ")
                              : "General admission"}
                          </div>
                        </div>
                        <StatusBadge status={hold.status} />
                      </div>
                    ))}
                  </div>
                )}

                {msg.data && msg.data.seat_suggestions.length > 0 && (
                  <div className="mt-3 w-full max-w-xl space-y-2">
                    {msg.data.seat_suggestions.map((suggestion) => (
                      <div
                        key={`${suggestion.kind}-${suggestion.seat_ids.join("-")}`}
                        className="flex items-start gap-3 rounded-2xl border border-violet-400/25 bg-gradient-to-r from-violet-950/60 to-blue-950/50 p-3.5"
                      >
                        <Armchair className="mt-0.5 h-4 w-4 shrink-0 text-violet-300" />
                        <div>
                          <div className="text-xs font-bold text-white">
                            {suggestion.label}
                          </div>
                          <div className="mt-1 text-[11px] text-slate-400">
                            {suggestion.reason}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {msg.data && msg.data.waitlist_entries.length > 0 && (
                  <div className="mt-3 w-full max-w-xl space-y-2">
                    {msg.data.waitlist_entries.slice(0, 4).map((entry) => (
                      <div
                        key={entry.id}
                        className="flex items-center justify-between gap-3 rounded-2xl border border-indigo-500/20 bg-navy-950/90 p-3 text-xs"
                      >
                        <div>
                          <div className="font-semibold text-white">
                            {entry.event_title ?? "Event"} · {entry.seat_count} seat(s)
                          </div>
                          <div className="mt-1 text-[11px] text-slate-400">
                            {entry.queue_position
                              ? `Queue position ${entry.queue_position}`
                              : "Offer or queue status"}
                          </div>
                        </div>
                        <span className="rounded-full bg-violet-500/15 px-2.5 py-1 text-[10px] font-bold uppercase text-violet-200">
                          {entry.status}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                {msg.data && msg.data.groups.length > 0 && (
                  <div className="mt-3 w-full max-w-xl space-y-2">
                    {msg.data.groups.slice(0, 4).map((group) => (
                      <button
                        key={group.id}
                        type="button"
                        onClick={() => navigate(`/groups/${group.id}`)}
                        className="flex w-full items-center justify-between gap-3 rounded-2xl border border-indigo-500/20 bg-navy-950/90 p-3 text-left transition-colors hover:border-violet-400/40"
                      >
                        <div>
                          <div className="flex items-center gap-2 text-xs font-semibold text-white">
                            <Users className="h-3.5 w-3.5 text-violet-300" />
                            {group.name}
                          </div>
                          <div className="mt-1 text-[11px] text-slate-400">
                            {group.event_title ?? "Event"} · {group.active_member_count}/
                            {group.target_size} members
                          </div>
                        </div>
                        <span className="text-[10px] font-bold uppercase text-emerald-300">
                          {group.status}
                        </span>
                      </button>
                    ))}
                  </div>
                )}

                {msg.data && msg.data.actions.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {msg.data.actions.map((action, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => handleActionClick(action)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-violet-600/25 hover:bg-violet-600/40 text-violet-100 border border-violet-500/40 transition-colors"
                      >
                        <span>{action.label}</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}

            {sending && (
              <div className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-navy-950/85 border border-indigo-500/20 text-xs text-slate-300">
                <span className="w-2 h-2 rounded-full bg-violet-400 animate-ping" />
                <span>Checking live inventory and your account data...</span>
              </div>
            )}
          </div>

          <form
            onSubmit={handleSubmit}
            className="p-4 border-t border-indigo-500/20 bg-navy-950/90 flex items-center gap-2.5"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask SeatSure AI..."
              className="flex-1 min-w-0 px-4 py-2.5 rounded-xl bg-navy-900 border border-indigo-500/25 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500"
            />
            <button
              type="submit"
              disabled={!input.trim() || sending}
              className="px-3.5 sm:px-4 py-2.5 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 text-white font-semibold text-sm disabled:opacity-50 inline-flex items-center gap-1.5 shrink-0 transition-all"
              aria-label="Send message"
            >
              <span className="hidden sm:inline">Send</span>
              <Send className="w-4 h-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}

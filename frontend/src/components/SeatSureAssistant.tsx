import {
  ArrowRight,
  Armchair,
  Bot,
  Calendar,
  Maximize2,
  Send,
  ShieldAlert,
  Sparkles,
  Ticket,
  Timer,
  Users,
  X,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useMatch, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { AssistantAction, AssistantQueryResponse } from "../types/api";
import { formatEventDate, formatPrice } from "../utils/format";

interface ChatMessage {
  id: string;
  sender: "user" | "assistant";
  text: string;
  data?: AssistantQueryResponse;
}

const QUICK_PROMPTS = [
  "Recommend events under $40 next week",
  "Suggest the best seats",
  "How does FairQueue work?",
  "Show my group bookings",
  "Show my upcoming bookings",
];

export function SeatSureAssistant() {
  const navigate = useNavigate();
  const eventMatch = useMatch("/events/:eventId");
  const currentEventId = eventMatch?.params.eventId ?? null;

  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      sender: "assistant",
      text: "Hi! I'm your SeatSure AI Concierge. I can find events by category, budget, or date, suggest available seats, and help with FairQueue, group bookings, and your tickets.",
    },
  ]);

  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (open && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, open]);

  const sendPrompt = async (promptText: string) => {
    const trimmed = promptText.trim();
    if (!trimmed || sending) {
      return;
    }

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      sender: "user",
      text: trimmed,
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setSending(true);
    const conversationHistory = messages
      .filter((message) => message.id !== "welcome")
      .slice(-12)
      .map((message) => ({
        role: message.sender,
        content: message.text.slice(0, 500),
      }));

    try {
      const response = await api.queryAssistant({
        message: trimmed,
        current_event_id: currentEventId,
        conversation_history: conversationHistory,
      });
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
              : "Unable to query SeatSure Assistant right now.",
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
    setOpen(false);
  };

  return (
    <div className="fixed bottom-20 md:bottom-6 right-4 sm:right-6 z-40 flex flex-col items-end">
      {open && (
        <div
          role="dialog"
          aria-label="SeatSure Assistant"
          className="w-[calc(100vw-2rem)] sm:w-[400px] h-[520px] max-h-[72vh] glass-popover rounded-2xl border-violet-500/40 flex flex-col overflow-hidden animate-fade-slide-up"
        >
          {/* Header */}
          <div className="px-4 py-3 border-b border-indigo-500/20 bg-gradient-to-r from-violet-950/80 via-navy-900/90 to-blue-950/80 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-violet-500 to-blue-500 flex items-center justify-center shadow-md shadow-violet-600/30">
                <Bot className="w-4 h-4 text-white" />
              </div>
              <div>
                <div className="text-sm font-bold text-white flex items-center gap-1.5">
                  <span>SeatSure Assistant</span>
                </div>
                <div className="text-[10px] font-medium text-violet-300 flex items-center gap-1">
                  <Sparkles className="w-2.5 h-2.5" />
                  <span>
                    {messages.slice().reverse().find((message) => message.data)?.data
                      ?.model_label ?? "AI Concierge · Live event data"}
                  </span>
                </div>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => {
                  setOpen(false);
                  navigate("/assistant");
                }}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/5 transition-colors"
                aria-label="Open full assistant page"
                title="Open full AI workspace"
              >
                <Maximize2 className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/5 transition-colors"
                aria-label="Close assistant"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Safety notice */}
          <div className="px-3.5 py-1.5 bg-indigo-950/60 border-b border-indigo-500/15 text-[11px] text-indigo-200/80 flex items-center gap-1.5">
            <ShieldAlert className="w-3.5 h-3.5 text-blue-400 shrink-0" />
            <span>Read-only guide: holds & cancellations require your explicit confirmation.</span>
          </div>

          {/* Messages */}
          <div
            ref={scrollRef}
            className="flex-1 overflow-y-auto p-3.5 space-y-3"
          >
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col ${
                  msg.sender === "user" ? "items-end" : "items-start"
                }`}
              >
                <div
                  className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed whitespace-pre-line ${
                    msg.sender === "user"
                      ? "bg-gradient-to-r from-violet-600 to-blue-600 text-white rounded-br-sm"
                      : "bg-navy-950/90 border border-indigo-500/20 text-slate-200 rounded-bl-sm"
                  }`}
                >
                  {msg.text}
                </div>

                {msg.data && msg.data.events.length > 0 && (
                  <div className="mt-2 w-full space-y-1.5">
                    {msg.data.events.slice(0, 3).map((ev) => (
                      <button
                        key={ev.id}
                        type="button"
                        onClick={() => {
                          navigate(`/events/${ev.id}`);
                          setOpen(false);
                        }}
                        className="w-full text-left p-2.5 rounded-xl bg-navy-950/85 hover:bg-navy-800/90 border border-indigo-500/20 hover:border-violet-400/40 transition-all"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-xs text-white truncate">
                            {ev.title}
                          </span>
                          <span className="text-[11px] font-semibold text-emerald-300 shrink-0 tabular-nums">
                            {ev.availability.available_seats} left
                          </span>
                        </div>
                        <div className="mt-1 flex items-center justify-between text-[11px] text-slate-400">
                          <span className="inline-flex items-center gap-1 truncate">
                            <Calendar className="w-3 h-3 text-violet-400" />
                            {formatEventDate(ev.starts_at)}
                          </span>
                          <span className="text-blue-300 font-medium">
                            {formatPrice(ev.price_cents)}
                          </span>
                        </div>
                      </button>
                    ))}
                  </div>
                )}

                {msg.data && msg.data.bookings.length > 0 && (
                  <div className="mt-2 w-full space-y-1.5">
                    {msg.data.bookings.slice(0, 3).map((b) => (
                      <div
                        key={b.id}
                        className="p-2.5 rounded-xl bg-navy-950/85 border border-indigo-500/20 text-[11px]"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-white inline-flex items-center gap-1">
                            <Ticket className="w-3 h-3 text-violet-400" />
                            {b.event_title ?? "Event"}
                          </span>
                          <span className="uppercase font-semibold text-[10px] text-emerald-300">
                            {b.status}
                          </span>
                        </div>
                        <div className="text-slate-400 mt-0.5">
                          {b.seat_count} seat(s) · #{b.id.slice(0, 8)}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {msg.data && msg.data.holds.length > 0 && (
                  <div className="mt-2 w-full space-y-1.5">
                    {msg.data.holds.slice(0, 3).map((hold) => (
                      <div
                        key={hold.id}
                        className="flex items-center justify-between gap-2 rounded-xl border border-amber-500/25 bg-amber-950/20 p-2.5 text-[11px]"
                      >
                        <span className="inline-flex min-w-0 items-center gap-1.5 truncate text-slate-200">
                          <Timer className="h-3 w-3 shrink-0 text-amber-300" />
                          {hold.event_title ?? "Event"} · {hold.seat_count} seat(s)
                        </span>
                        <span className="shrink-0 font-semibold text-amber-200">
                          {hold.status}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                {msg.data && msg.data.seat_suggestions.length > 0 && (
                  <div className="mt-2 w-full space-y-1.5">
                    {msg.data.seat_suggestions.map((suggestion) => (
                      <div
                        key={`${suggestion.kind}-${suggestion.seat_ids.join("-")}`}
                        className="flex items-start gap-2 rounded-xl border border-violet-500/25 bg-violet-950/30 p-2.5 text-[11px]"
                      >
                        <Armchair className="mt-0.5 h-3.5 w-3.5 shrink-0 text-violet-300" />
                        <div>
                          <div className="font-semibold text-white">{suggestion.label}</div>
                          <div className="mt-0.5 text-slate-400">{suggestion.reason}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {msg.data && msg.data.waitlist_entries.length > 0 && (
                  <div className="mt-2 w-full space-y-1.5">
                    {msg.data.waitlist_entries.slice(0, 3).map((entry) => (
                      <div
                        key={entry.id}
                        className="flex items-center justify-between rounded-xl border border-indigo-500/20 bg-navy-950/85 p-2.5 text-[11px]"
                      >
                        <span className="truncate text-slate-200">
                          {entry.event_title ?? "Event"} ·{" "}
                          {entry.queue_position
                            ? `#${entry.queue_position}`
                            : entry.status}
                        </span>
                        <span className="ml-2 shrink-0 font-semibold text-violet-300">
                          {entry.status}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                {msg.data && msg.data.groups.length > 0 && (
                  <div className="mt-2 w-full space-y-1.5">
                    {msg.data.groups.slice(0, 3).map((group) => (
                      <button
                        key={group.id}
                        type="button"
                        onClick={() => {
                          navigate(`/groups/${group.id}`);
                          setOpen(false);
                        }}
                        className="flex w-full items-center justify-between rounded-xl border border-indigo-500/20 bg-navy-950/85 p-2.5 text-left text-[11px] hover:border-violet-400/40"
                      >
                        <span className="inline-flex min-w-0 items-center gap-1.5 truncate text-slate-200">
                          <Users className="h-3 w-3 shrink-0 text-violet-300" />
                          {group.name} · {group.active_member_count}/{group.target_size}
                        </span>
                        <span className="ml-2 shrink-0 text-emerald-300">{group.status}</span>
                      </button>
                    ))}
                  </div>
                )}

                {msg.data && msg.data.actions.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {msg.data.actions.map((action, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => handleActionClick(action)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold bg-violet-600/25 hover:bg-violet-600/40 text-violet-100 border border-violet-500/40 transition-colors"
                      >
                        <span>{action.label}</span>
                        <ArrowRight className="w-3 h-3" />
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}

            {sending && (
              <div className="inline-flex items-center gap-2 px-3 py-2 rounded-xl bg-navy-950/80 border border-indigo-500/20 text-xs text-slate-300">
                <span className="w-2 h-2 rounded-full bg-violet-400 animate-ping" />
                <span>Querying live inventory...</span>
              </div>
            )}
          </div>

          {/* Quick Prompts */}
          <div className="px-3 py-2 border-t border-indigo-500/15 flex gap-1.5 overflow-x-auto no-scrollbar">
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q}
                type="button"
                disabled={sending}
                onClick={() => sendPrompt(q)}
                className="shrink-0 px-2.5 py-1 rounded-full text-[11px] bg-navy-800/80 hover:bg-violet-600/25 text-slate-300 hover:text-white border border-indigo-500/25 transition-colors"
              >
                {q}
              </button>
            ))}
          </div>

          {/* Input */}
          <form
            onSubmit={handleSubmit}
            className="p-3 border-t border-indigo-500/20 bg-navy-950/85 flex items-center gap-2"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about events, seats, bookings..."
              className="flex-1 px-3 py-2 rounded-xl bg-navy-900 border border-indigo-500/25 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500"
            />
            <button
              type="submit"
              disabled={!input.trim() || sending}
              className="p-2 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 text-white disabled:opacity-50 transition-all"
              aria-label="Send message"
            >
              <Send className="w-4 h-4" />
            </button>
          </form>
        </div>
      )}

      {!open && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="group inline-flex items-center gap-2.5 px-4 py-3 rounded-2xl font-semibold text-sm text-white bg-gradient-to-r from-violet-600 via-indigo-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 shadow-xl shadow-violet-900/45 border border-violet-400/35 animate-glow-pulse transition-all hover:scale-105"
          aria-label="Toggle SeatSure Assistant"
        >
          <Bot className="w-5 h-5" />
          <span className="hidden sm:inline">SeatSure AI</span>
        </button>
      )}
    </div>
  );
}

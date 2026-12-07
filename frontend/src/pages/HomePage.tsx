import {
  ArrowRight,
  Bot,
  Calendar,
  CheckCircle2,
  Clock,
  KeyRound,
  Lock,
  ShieldCheck,
  Sparkles,
  Ticket,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { EventItem } from "../types/api";

const GUARANTEES = [
  {
    icon: Lock,
    title: "Zero Overselling (G1)",
    desc: "PostgreSQL row-level SELECT FOR UPDATE serializes every seat hold, confirmation, and cancellation.",
  },
  {
    icon: Clock,
    title: "Automatic Hold Expiry (G2)",
    desc: "Server-synced UTC countdowns and background expiry sweeps return unclaimed seats in 2 minutes.",
  },
  {
    icon: KeyRound,
    title: "Idempotent Checkout (G3)",
    desc: "Unique per-user Idempotency-Keys guarantee network retries return the original booking without duplicates.",
  },
  {
    icon: ShieldCheck,
    title: "Strict Ownership & Roles (G4–G5)",
    desc: "Backend-enforced ownership and exact live reconciliation: capacity - active holds - confirmed bookings.",
  },
];

const WORKFLOW = [
  {
    step: "01",
    title: "Lock 1 to N Seats",
    desc: "Pick seats from live PostgreSQL availability with instant row-level protection.",
  },
  {
    step: "02",
    title: "Watch the Live Countdown",
    desc: "Your seats stay reserved exclusively for 2 minutes with a server-synchronized UTC timer.",
  },
  {
    step: "03",
    title: "Confirm Idempotently",
    desc: "Finalize your booking with an Idempotency-Key or cancel anytime to restore inventory.",
  },
];

const CATEGORIES_PREVIEW = [
  "Technology",
  "Conference",
  "Workshop",
  "Music & Arts",
  "Business",
  "Community",
];

export function HomePage() {
  const { user } = useAuth();
  const dashboardPath = user?.role === "organiser" ? "/organiser" : "/dashboard";
  const [liveEvents, setLiveEvents] = useState<EventItem[] | null>(null);

  useEffect(() => {
    if (!user) {
      setLiveEvents(null);
      return;
    }
    let cancelled = false;
    api
      .listEvents(false)
      .then((data) => {
        if (!cancelled) setLiveEvents(data);
      })
      .catch(() => {
        // Non-blocking live metric preview
      });
    return () => {
      cancelled = true;
    };
  }, [user]);

  const totalOpenSeats = liveEvents
    ? liveEvents.reduce((sum, ev) => sum + ev.availability.available_seats, 0)
    : null;

  return (
    <div className="min-h-screen flex flex-col">
      {/* Top Header */}
      <header className="sticky top-0 z-30 border-b border-indigo-500/20 bg-navy-950/80 backdrop-blur-xl">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-violet-500 via-indigo-500 to-blue-500 flex items-center justify-center shadow-lg shadow-violet-600/30">
              <ShieldCheck className="w-5 h-5 text-white" />
            </div>
            <div className="leading-tight">
              <span className="font-bold text-lg tracking-tight bg-gradient-to-r from-white via-violet-200 to-blue-200 bg-clip-text text-transparent">
                SeatSure
              </span>
              <span className="hidden sm:block text-[10px] text-indigo-300/80">
                Smart Event Booking System
              </span>
            </div>
          </Link>

          <div className="flex items-center gap-2 sm:gap-2.5 shrink-0">
            {user ? (
              <>
                <Link
                  to="/events"
                  className="hidden sm:inline-flex whitespace-nowrap px-3.5 py-2 rounded-xl text-sm font-medium text-slate-300 hover:text-white hover:bg-white/5 transition-colors"
                >
                  Explore Events
                </Link>
                <Link
                  to={dashboardPath}
                  className="inline-flex items-center gap-1.5 whitespace-nowrap px-3 sm:px-4 py-1.5 sm:py-2 rounded-xl text-xs sm:text-sm font-semibold text-white bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 shadow-lg shadow-violet-700/25 transition-all"
                >
                  <span>Dashboard</span>
                  <ArrowRight className="w-4 h-4" />
                </Link>
              </>
            ) : (
              <>
                <Link
                  to="/login"
                  className="whitespace-nowrap px-3 sm:px-3.5 py-1.5 sm:py-2 rounded-xl text-xs sm:text-sm font-medium text-slate-300 hover:text-white transition-colors"
                >
                  Sign In
                </Link>
                <Link
                  to="/register"
                  className="inline-flex items-center gap-1.5 whitespace-nowrap px-3 sm:px-4 py-1.5 sm:py-2 rounded-xl text-xs sm:text-sm font-semibold text-white bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 shadow-lg shadow-violet-700/25 transition-all"
                >
                  <span>Get Started</span>
                  <ArrowRight className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <main className="flex-1">
        <section className="max-w-6xl mx-auto px-4 sm:px-6 pt-12 sm:pt-16 pb-12">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
            <div className="lg:col-span-7 space-y-6 animate-fade-slide-up">
              <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-violet-500/15 border border-violet-400/35 text-xs font-semibold text-violet-200">
                <Sparkles className="w-3.5 h-3.5 text-violet-300" />
                <span>Every Seat Counts. Every Booking Matters.</span>
              </div>

              <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight text-white leading-[1.12]">
                Smart Event Booking with{" "}
                <span className="bg-gradient-to-r from-violet-400 via-indigo-300 to-blue-400 bg-clip-text text-transparent">
                  Zero-Oversell Guarantees
                </span>
              </h1>

              <p className="text-base text-slate-300 leading-relaxed max-w-2xl">
                Reserve timed seat holds, confirm bookings with idempotency protection, manage live events, and discover availability through our PostgreSQL-backed SeatSure Assistant.
              </p>

              {liveEvents !== null && totalOpenSeats !== null && (
                <div className="inline-flex flex-wrap items-center gap-3 px-4 py-2 rounded-2xl bg-navy-900/85 border border-emerald-500/30 text-xs text-emerald-200">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                  <span className="font-semibold tabular-nums">
                    {liveEvents.length} Live Published Events
                  </span>
                  <span className="text-slate-500">·</span>
                  <span className="tabular-nums">
                    {totalOpenSeats} Seats Open Now
                  </span>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-3.5 pt-1">
                {user ? (
                  <>
                    <Link
                      to="/events"
                      className="inline-flex items-center gap-2 px-5 py-3 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-violet-600 via-indigo-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 shadow-xl shadow-violet-700/30 transition-all"
                    >
                      <Calendar className="w-4 h-4" />
                      <span>Browse Live Events</span>
                    </Link>
                    <Link
                      to="/assistant"
                      className="inline-flex items-center gap-2 px-5 py-3 rounded-xl text-sm font-semibold text-slate-100 bg-navy-900/90 hover:bg-navy-800 border border-indigo-500/30 transition-all"
                    >
                      <Bot className="w-4 h-4 text-violet-300" />
                      <span>Open SeatSure AI</span>
                    </Link>
                  </>
                ) : (
                  <>
                    <Link
                      to="/register"
                      className="inline-flex items-center gap-2 px-5 py-3 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-violet-600 via-indigo-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 shadow-xl shadow-violet-700/30 transition-all"
                    >
                      <span>Create Free Account</span>
                      <ArrowRight className="w-4 h-4" />
                    </Link>
                    <Link
                      to="/login"
                      className="inline-flex items-center gap-2 px-5 py-3 rounded-xl text-sm font-semibold text-slate-200 bg-navy-900/90 hover:bg-navy-800 border border-indigo-500/30 transition-all"
                    >
                      <span>Sign In</span>
                    </Link>
                  </>
                )}
              </div>
            </div>

            {/* Interactive Architecture Preview Card */}
            <div className="lg:col-span-5 glass-card rounded-3xl p-6 border-violet-500/30 space-y-4 animate-fade-slide-up stagger-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-indigo-300">
                  Engineered Guarantees
                </span>
                <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-300">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  PostgreSQL Verified
                </span>
              </div>

              <div className="space-y-2.5">
                {GUARANTEES.map((g) => {
                  const Icon = g.icon;
                  return (
                    <div
                      key={g.title}
                      className="p-3.5 rounded-2xl bg-navy-950/85 border border-indigo-500/20 flex items-start gap-3"
                    >
                      <div className="w-8 h-8 rounded-xl bg-violet-500/15 border border-violet-400/30 flex items-center justify-center shrink-0">
                        <Icon className="w-4 h-4 text-violet-300" />
                      </div>
                      <div>
                        <div className="text-xs font-bold text-white">
                          {g.title}
                        </div>
                        <div className="text-[11px] text-slate-400 mt-0.5 leading-relaxed">
                          {g.desc}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </section>

        {/* 3-Step Workflow */}
        <section className="max-w-6xl mx-auto px-4 sm:px-6 py-10">
          <div className="text-center max-w-xl mx-auto mb-8">
            <h2 className="text-2xl font-extrabold text-white">
              How SeatSure Protects Every Seat
            </h2>
            <p className="text-sm text-slate-400 mt-1">
              Deterministic three-stage reservation flow backed by PostgreSQL transactions.
            </p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {WORKFLOW.map((item) => (
              <div
                key={item.step}
                className="glass-card-hover rounded-2xl p-6 space-y-2.5"
              >
                <div className="text-xs font-mono font-bold text-violet-300">
                  STEP {item.step}
                </div>
                <h3 className="text-lg font-bold text-white">{item.title}</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  {item.desc}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Category Browse Strip */}
        <section className="max-w-6xl mx-auto px-4 sm:px-6 pb-8">
          <div className="glass-card rounded-2xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <div className="text-xs font-bold uppercase tracking-wider text-indigo-300">
                Explore by Category
              </div>
              <div className="text-xs text-slate-400 mt-0.5">
                Jump straight into live curated categories
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              {CATEGORIES_PREVIEW.map((cat) => (
                <Link
                  key={cat}
                  to={
                    user
                      ? `/events?category=${encodeURIComponent(cat)}`
                      : "/login"
                  }
                  className="px-3 py-1.5 rounded-full text-xs font-semibold bg-navy-950/85 hover:bg-violet-600/25 text-slate-200 hover:text-white border border-indigo-500/25 transition-all"
                >
                  {cat}
                </Link>
              ))}
            </div>
          </div>
        </section>

        {/* AI Assistant & Role CTA */}
        <section className="max-w-6xl mx-auto px-4 sm:px-6 pb-16 pt-4">
          <div className="glass-card rounded-3xl p-6 sm:p-8 border-blue-500/25 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
            <div className="space-y-2 max-w-2xl">
              <div className="inline-flex items-center gap-2 text-xs font-semibold text-blue-300">
                <Bot className="w-4 h-4" />
                <span>SeatSure Assistant · Live Database Queries</span>
              </div>
              <h2 className="text-xl sm:text-2xl font-bold text-white">
                Ask natural-language questions about events, seats, and bookings
              </h2>
              <p className="text-xs sm:text-sm text-slate-400">
                Search technology events, filter by minimum seat availability, review upcoming bookings, and jump straight to confirmation—with zero fabricated inventory.
              </p>
            </div>
            <div className="flex flex-wrap gap-3 shrink-0">
              <Link
                to={user ? "/assistant" : "/login"}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 shadow-lg shadow-violet-700/25 transition-all"
              >
                <Ticket className="w-4 h-4" />
                <span>{user ? "Launch AI Agent" : "Sign In to Explore"}</span>
              </Link>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}

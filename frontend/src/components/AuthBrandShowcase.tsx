import { CheckCircle2, Clock, KeyRound, Lock, ShieldCheck } from "lucide-react";

const GUARANTEES = [
  {
    icon: Lock,
    title: "Row-Locked Zero Oversell",
    desc: "PostgreSQL SELECT FOR UPDATE serializes every seat reservation.",
  },
  {
    icon: Clock,
    title: "2-Minute Timed Holds",
    desc: "Server-synchronized UTC countdowns automatically release expired seats.",
  },
  {
    icon: KeyRound,
    title: "Idempotent Checkout",
    desc: "Unique per-user Idempotency-Keys ensure retries never double-book.",
  },
];

export function AuthBrandShowcase({ mode }: { mode: "login" | "register" }) {
  return (
    <div className="relative hidden lg:flex flex-col justify-between p-10 xl:p-14 overflow-hidden bg-gradient-to-br from-navy-900 via-indigo-950/90 to-navy-950 border-r border-indigo-500/20">
      {/* Animated gradient wave backdrop */}
      <div className="absolute inset-0 bg-gradient-to-tr from-violet-600/20 via-transparent to-blue-500/20 animated-gradient-wave pointer-events-none" />
      <div className="absolute -top-24 -left-24 w-80 h-80 rounded-full bg-violet-500/25 blur-[95px] animate-orb-float pointer-events-none" />
      <div className="absolute -bottom-24 -right-24 w-80 h-80 rounded-full bg-blue-500/25 blur-[95px] animate-orb-float-reverse pointer-events-none" />

      <div className="relative z-10">
        <div className="inline-flex items-center gap-3">
          <div className="w-11 h-11 rounded-2xl bg-gradient-to-br from-violet-500 via-indigo-500 to-blue-500 flex items-center justify-center shadow-lg shadow-violet-600/40">
            <ShieldCheck className="w-6 h-6 text-white" />
          </div>
          <div>
            <div className="text-2xl font-extrabold tracking-tight bg-gradient-to-r from-white via-violet-200 to-blue-200 bg-clip-text text-transparent">
              SeatSure
            </div>
            <div className="text-xs font-medium text-indigo-300">
              Smart Event Booking System
            </div>
          </div>
        </div>

        <div className="mt-12 max-w-lg animate-fade-slide-up">
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-violet-500/15 text-violet-200 border border-violet-400/30 mb-5">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
            <span>Every Seat Counts. Every Booking Matters.</span>
          </span>
          <h2 className="text-4xl font-extrabold tracking-tight text-white leading-tight">
            {mode === "login"
              ? "Precision seat reservations built for peak demand."
              : "Launch or attend events with deterministic seat guarantees."}
          </h2>
          <p className="mt-4 text-sm text-slate-300 leading-relaxed">
            Backed by transactional PostgreSQL row locking, live server-synced hold timers, and strict role-based security.
          </p>
        </div>
      </div>

      <div className="relative z-10 space-y-3.5 max-w-lg">
        {GUARANTEES.map((g, idx) => {
          const Icon = g.icon;
          return (
            <div
              key={g.title}
              className={`glass-card rounded-2xl p-4 flex items-start gap-3.5 animate-fade-slide-up stagger-${idx + 1}`}
            >
              <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-violet-600/30 to-blue-600/30 border border-violet-400/30 flex items-center justify-center shrink-0">
                <Icon className="w-4 h-4 text-violet-200" />
              </div>
              <div>
                <div className="text-sm font-semibold text-white">{g.title}</div>
                <div className="text-xs text-slate-400 mt-0.5">{g.desc}</div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

import {
  Bot,
  Calendar,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  LayoutDashboard,
  Lock,
  LogOut,
  Mail,
  Shield,
  Ticket,
  User as UserIcon,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { AnimatedCounter } from "../components/AnimatedCounter";
import { useAuth } from "../context/AuthContext";
import type { EventItem, SeatHold, Booking, User } from "../types/api";
import { formatEventDate } from "../utils/format";

export function ProfilePage() {
  const { user, logout } = useAuth();

  const [profile, setProfile] = useState<User | null>(user);
  const [holds, setHolds] = useState<SeatHold[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [myEvents, setMyEvents] = useState<EventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [copiedId, setCopiedId] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadProfile = useCallback(async () => {
    setError(null);
    try {
      const [me, myBookings] = await Promise.all([
        api.me(),
        api.getMyBookings(),
      ]);
      setProfile(me);
      setHolds(myBookings.holds);
      setBookings(myBookings.bookings);

      if (me.role === "organiser") {
        const orgEvents = await api.listMyEvents();
        setMyEvents(orgEvents);
      }
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load profile data."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  const handleLogout = () => {
    logout();
  };

  const activeUser = profile ?? user;
  if (!activeUser) {
    return null;
  }

  const confirmedCount = bookings.filter((b) => b.status === "confirmed").length;
  const activeHoldCount = holds.filter((h) => h.status === "active").length;
  const initials = activeUser.full_name
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-white tracking-tight">
            Account Profile
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Verified identity, role permissions, and personal booking summary.
          </p>
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold text-rose-200 bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/35 self-start sm:self-auto transition-colors"
        >
          <LogOut className="w-4 h-4" />
          <span>Sign Out</span>
        </button>
      </div>

      {error && (
        <AlertBanner
          type="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}

      {/* Identity Card */}
      <div className="glass-card rounded-3xl p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center justify-between gap-6 border-violet-500/30">
        <div className="flex items-center gap-4">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-violet-500 via-indigo-500 to-blue-600 text-white text-xl font-extrabold flex items-center justify-center shadow-lg shadow-violet-700/30 shrink-0">
            {initials || <UserIcon className="w-7 h-7" />}
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-xl sm:text-2xl font-bold text-white">
                {activeUser.full_name}
              </h2>
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold uppercase tracking-wider bg-violet-500/20 text-violet-200 border border-violet-400/35">
                {activeUser.role}
              </span>
            </div>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-300">
              <span className="inline-flex items-center gap-1.5">
                <Mail className="w-3.5 h-3.5 text-blue-400" />
                {activeUser.email}
              </span>
              <span className="inline-flex items-center gap-1.5 text-slate-400">
                <Calendar className="w-3.5 h-3.5 text-violet-400" />
                Joined {formatEventDate(activeUser.created_at)}
              </span>
            </div>
            <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] font-mono text-slate-500">
              <span>User ID: {activeUser.id}</span>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard?.writeText(activeUser.id).catch(() => {});
                  setCopiedId(true);
                  window.setTimeout(() => setCopiedId(false), 1800);
                }}
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-navy-950/90 hover:bg-navy-800 text-slate-300 border border-indigo-500/20 transition-colors"
                aria-label="Copy User ID"
              >
                {copiedId ? (
                  <>
                    <Check className="w-3 h-3 text-emerald-400" />
                    <span className="text-emerald-300">Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="w-3 h-3" />
                    <span>Copy</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>

        <div className="p-3.5 rounded-2xl bg-navy-950/85 border border-emerald-500/25 flex items-center gap-2.5 text-xs text-emerald-200 shrink-0">
          <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          <span>JWT Session Active</span>
        </div>
      </div>

      {/* Activity Stats */}
      {loading ? (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-28 rounded-2xl skeleton-shimmer" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
          <div className="glass-card-hover rounded-2xl p-5">
            <div className="flex items-start justify-between gap-2 min-h-[2rem] text-xs text-slate-400">
              <span>Confirmed Bookings</span>
              <Ticket className="w-4 h-4 text-emerald-400 shrink-0" />
            </div>
            <div className="mt-2 text-3xl font-extrabold text-white">
              <AnimatedCounter value={confirmedCount} />
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              {bookings.length} total booking records
            </div>
          </div>

          <div className="glass-card-hover rounded-2xl p-5">
            <div className="flex items-start justify-between gap-2 min-h-[2rem] text-xs text-slate-400">
              <span>Active Holds</span>
              <Clock className="w-4 h-4 text-amber-400 shrink-0" />
            </div>
            <div className="mt-2 text-3xl font-extrabold text-amber-300">
              <AnimatedCounter value={activeHoldCount} />
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              {holds.length} total holds created
            </div>
          </div>

          <div className="glass-card-hover rounded-2xl p-5 col-span-2 md:col-span-1">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>
                {activeUser.role === "organiser"
                  ? "Managed Events"
                  : "Account Permissions"}
              </span>
              <Shield className="w-4 h-4 text-violet-400" />
            </div>
            <div className="mt-2 text-3xl font-extrabold text-violet-200">
              {activeUser.role === "organiser" ? (
                <AnimatedCounter value={myEvents.length} />
              ) : (
                "Attendee"
              )}
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              {activeUser.role === "organiser"
                ? "Create & manage events + book seats"
                : "Browse events, hold & book seats"}
            </div>
          </div>
        </div>
      )}

      {/* Quick Navigation */}
      <div className="glass-card rounded-2xl p-6 space-y-4">
        <h3 className="text-sm font-bold uppercase tracking-wider text-indigo-300">
          Quick Workspace Links
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          <Link
            to="/bookings"
            className="p-4 rounded-xl bg-navy-950/80 hover:bg-navy-800/80 border border-indigo-500/20 flex items-center gap-3 transition-colors"
          >
            <Ticket className="w-5 h-5 text-violet-400" />
            <div>
              <div className="text-sm font-semibold text-white">My Bookings</div>
              <div className="text-[11px] text-slate-400">
                Manage holds & cancellations
              </div>
            </div>
          </Link>

          <Link
            to="/assistant"
            className="p-4 rounded-xl bg-navy-950/80 hover:bg-navy-800/80 border border-indigo-500/20 flex items-center gap-3 transition-colors"
          >
            <Bot className="w-5 h-5 text-blue-400" />
            <div>
              <div className="text-sm font-semibold text-white">
                SeatSure AI Agent
              </div>
              <div className="text-[11px] text-slate-400">
                Ask about events & live seats
              </div>
            </div>
          </Link>

          {activeUser.role === "organiser" ? (
            <Link
              to="/organiser"
              className="p-4 rounded-xl bg-navy-950/80 hover:bg-navy-800/80 border border-violet-500/30 flex items-center gap-3 transition-colors"
            >
              <LayoutDashboard className="w-5 h-5 text-indigo-300" />
              <div>
                <div className="text-sm font-semibold text-white">
                  Organiser Hub
                </div>
                <div className="text-[11px] text-slate-400">
                  Publish & analyze events
                </div>
              </div>
            </Link>
          ) : (
            <Link
              to="/events"
              className="p-4 rounded-xl bg-navy-950/80 hover:bg-navy-800/80 border border-indigo-500/20 flex items-center gap-3 transition-colors"
            >
              <Calendar className="w-5 h-5 text-emerald-400" />
              <div>
                <div className="text-sm font-semibold text-white">
                  Explore Events
                </div>
                <div className="text-[11px] text-slate-400">
                  Discover live seat availability
                </div>
              </div>
            </Link>
          )}
        </div>
      </div>

      {/* Security & Session Details */}
      <div className="glass-card rounded-2xl p-6 space-y-3">
        <div className="flex items-center gap-2 text-sm font-bold text-white">
          <Lock className="w-4 h-4 text-violet-400" />
          <span>Account Security & Guarantees</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div className="p-3.5 rounded-xl bg-navy-950/80 border border-indigo-500/15">
            <div className="text-slate-400">Password Protection</div>
            <div className="font-semibold text-slate-100 mt-0.5">
              Argon2id Salted Hash
            </div>
          </div>
          <div className="p-3.5 rounded-xl bg-navy-950/80 border border-indigo-500/15">
            <div className="text-slate-400">Session Token</div>
            <div className="font-semibold text-slate-100 mt-0.5">
              Signed HS256 JWT
            </div>
          </div>
          <div className="p-3.5 rounded-xl bg-navy-950/80 border border-indigo-500/15">
            <div className="text-slate-400">Booking Ownership</div>
            <div className="font-semibold text-emerald-300 mt-0.5">
              Backend Enforced (G4)
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

import {
  ArrowRight,
  CalendarPlus,
  CheckCircle2,
  Eye,
  EyeOff,
  Lock,
  Mail,
  Ticket,
  User as UserIcon,
  UserPlus,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { AuthBrandShowcase } from "../components/AuthBrandShowcase";
import { useAuth } from "../context/AuthContext";
import type { UserRole } from "../types/api";

export function RegisterPage() {
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const requestedFrom = (
    location.state as { from?: { pathname?: string } } | null
  )?.from?.pathname;

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [role, setRole] = useState<UserRole>("attendee");
  const [submitting, setSubmitting] = useState(false);
  const [regSuccess, setRegSuccess] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (user && !regSuccess) {
    return (
      <Navigate
        to={requestedFrom || (user.role === "organiser" ? "/organiser" : "/dashboard")}
        replace
      />
    );
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (fullName.trim().length < 2) {
      setError("Full name must be at least 2 characters.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters long.");
      return;
    }
    setSubmitting(true);
    try {
      const created = await register({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        role,
      });
      setRegSuccess(true);
      window.setTimeout(() => {
        navigate(
          requestedFrom ||
            (created.role === "organiser" ? "/organiser" : "/dashboard"),
          {
            replace: true,
          }
        );
      }, 450);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Registration failed. Please check your details."
      );
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-2">
      <AuthBrandShowcase mode="register" />

      <div className="flex items-center justify-center px-4 sm:px-8 py-10">
        <div className="w-full max-w-md glass-card rounded-3xl p-7 sm:p-9 animate-fade-slide-up">
          <div className="flex items-center gap-3 mb-6">
            <div className="w-11 h-11 rounded-2xl bg-gradient-to-br from-blue-500 to-violet-600 flex items-center justify-center shadow-lg shadow-blue-600/30 lg:hidden">
              <UserPlus className="w-6 h-6 text-white" />
            </div>
            <div>
              <h1 className="text-2xl font-extrabold text-white tracking-tight">
                Create your account
              </h1>
              <p className="text-xs sm:text-sm text-slate-400 mt-0.5">
                Choose your role to tailor your SeatSure experience
              </p>
            </div>
          </div>

          {error && (
            <div className="mb-5 animate-fade-slide-up">
              <AlertBanner
                type="error"
                message={error}
                onDismiss={() => setError(null)}
              />
            </div>
          )}

          {regSuccess ? (
            <div className="py-10 text-center space-y-3 animate-check-pop">
              <div className="w-14 h-14 mx-auto rounded-full bg-emerald-500/20 border border-emerald-400/40 flex items-center justify-center">
                <CheckCircle2 className="w-8 h-8 text-emerald-400" />
              </div>
              <div className="text-lg font-bold text-white">
                Account Created!
              </div>
              <p className="text-xs text-slate-400">
                Preparing your {role} workspace...
              </p>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <span className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-2">
                  Select Experience
                </span>
                <div className="grid grid-cols-2 gap-3 items-stretch">
                  <button
                    type="button"
                    onClick={() => setRole("attendee")}
                    className={`flex flex-col items-start justify-start h-full p-3.5 rounded-2xl border text-left transition-all ${
                      role === "attendee"
                        ? "bg-violet-600/25 border-violet-400 text-white shadow-md shadow-violet-950/40"
                        : "bg-navy-950/75 border-indigo-500/20 text-slate-300 hover:border-indigo-400/40"
                    }`}
                  >
                    <Ticket className="w-4 h-4 text-violet-300 mb-1.5" />
                    <div className="text-sm font-semibold">Attendee</div>
                    <div className="text-[11px] text-slate-400 mt-0.5">
                      Book live events
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => setRole("organiser")}
                    className={`flex flex-col items-start justify-start h-full p-3.5 rounded-2xl border text-left transition-all ${
                      role === "organiser"
                        ? "bg-blue-600/25 border-blue-400 text-white shadow-md shadow-blue-950/40"
                        : "bg-navy-950/75 border-indigo-500/20 text-slate-300 hover:border-indigo-400/40"
                    }`}
                  >
                    <CalendarPlus className="w-4 h-4 text-blue-300 mb-1.5" />
                    <div className="text-sm font-semibold">Organiser</div>
                    <div className="text-[11px] text-slate-400 mt-0.5">
                      Host & track events
                    </div>
                  </button>
                </div>
                <div className="mt-2 px-3 py-2 rounded-xl bg-navy-950/70 border border-indigo-500/15 text-[11px] text-slate-400">
                  {role === "organiser"
                    ? "Organisers get full access to event publishing, capacity management, live utilization charts, and booking activity feeds."
                    : "Attendees get instant seat holds with live countdowns, idempotent checkout, and the SeatSure AI booking guide."}
                </div>
              </div>

              <div>
                <label
                  htmlFor="register-name"
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5"
                >
                  Full Name
                </label>
                <div className="relative">
                  <UserIcon className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    id="register-name"
                    type="text"
                    required
                    minLength={2}
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Priya Sharma"
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500 focus:ring-1 focus:ring-violet-500"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="register-email"
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5"
                >
                  Email Address
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    id="register-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="priya@example.com"
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500 focus:ring-1 focus:ring-violet-500"
                  />
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label
                    htmlFor="register-password"
                    className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
                  >
                    Password
                  </label>
                  <span
                    className={`text-[11px] font-medium ${
                      password.length >= 8 ? "text-emerald-400" : "text-slate-500"
                    }`}
                  >
                    {password.length}/8+ chars
                  </span>
                </div>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    id="register-password"
                    type={showPassword ? "text" : "password"}
                    required
                    minLength={8}
                    autoComplete="new-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="At least 8 characters"
                    className="w-full pl-10 pr-11 py-2.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500 focus:ring-1 focus:ring-violet-500"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((s) => !s)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white transition-colors"
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? (
                      <EyeOff className="w-4 h-4" />
                    ) : (
                      <Eye className="w-4 h-4" />
                    )}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full mt-2 py-3 px-4 rounded-xl font-semibold text-white bg-gradient-to-r from-violet-600 via-indigo-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 disabled:opacity-60 disabled:cursor-not-allowed shadow-lg shadow-violet-700/30 flex items-center justify-center gap-2 transition-all"
              >
                {submitting ? (
                  <>
                    <span className="w-4 h-4 rounded-full border-2 border-white/40 border-t-white animate-spin" />
                    <span>Creating account...</span>
                  </>
                ) : (
                  <>
                    <span>Create {role === "organiser" ? "Organiser" : "Attendee"} Account</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>
          )}

          <p className="mt-6 text-center text-sm text-slate-400">
            Already have an account?{" "}
            <Link
              to="/login"
              className="font-semibold text-violet-400 hover:text-violet-300 transition-colors"
            >
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}

import {
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  Lock,
  Mail,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { AlertBanner } from "../components/AlertBanner";
import { AuthBrandShowcase } from "../components/AuthBrandShowcase";
import { useAuth } from "../context/AuthContext";

export function LoginPage() {
  const { user, login, clearSignedOut } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const requestedFrom = (
    location.state as { from?: { pathname?: string } } | null
  )?.from?.pathname;

  useEffect(() => {
    clearSignedOut();
  }, [clearSignedOut]);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [loginSuccess, setLoginSuccess] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (user && !loginSuccess) {
    const defaultHome = user.role === "organiser" ? "/organiser" : "/dashboard";
    return <Navigate to={requestedFrom || defaultHome} replace />;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!email.trim() || !password) {
      setError("Please enter both your email address and password.");
      return;
    }
    setSubmitting(true);
    try {
      const signedIn = await login(email.trim(), password);
      setLoginSuccess(true);
      const target =
        requestedFrom ||
        (signedIn.role === "organiser" ? "/organiser" : "/dashboard");
      window.setTimeout(() => {
        navigate(target, { replace: true });
      }, 450);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to sign in. Please try again."
      );
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-2">
      <AuthBrandShowcase mode="login" />

      <div className="flex items-center justify-center px-4 sm:px-8 py-12">
        <div className="w-full max-w-md glass-card rounded-3xl p-7 sm:p-9 animate-fade-slide-up">
          <div className="flex items-center gap-3 mb-7">
            <div className="w-11 h-11 rounded-2xl bg-gradient-to-br from-violet-500 to-blue-600 flex items-center justify-center shadow-lg shadow-violet-600/30 lg:hidden">
              <ShieldCheck className="w-6 h-6 text-white" />
            </div>
            <div>
              <h1 className="text-2xl font-extrabold text-white tracking-tight">
                Sign in to SeatSure
              </h1>
              <p className="text-xs sm:text-sm text-slate-400 mt-0.5">
                Every Seat Counts. Every Booking Matters.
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

          {loginSuccess ? (
            <div className="py-10 text-center space-y-3 animate-check-pop">
              <div className="w-14 h-14 mx-auto rounded-full bg-emerald-500/20 border border-emerald-400/40 flex items-center justify-center">
                <CheckCircle2 className="w-8 h-8 text-emerald-400" />
              </div>
              <div className="text-lg font-bold text-white">
                Authenticated!
              </div>
              <p className="text-xs text-slate-400">
                Loading your SeatSure workspace...
              </p>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label
                  htmlFor="login-email"
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5"
                >
                  Email Address
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    id="login-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500 focus:ring-1 focus:ring-violet-500 transition-colors"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="login-password"
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5"
                >
                  Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    id="login-password"
                    type={showPassword ? "text" : "password"}
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full pl-10 pr-11 py-2.5 rounded-xl bg-navy-950/90 border border-indigo-500/25 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-violet-500 focus:ring-1 focus:ring-violet-500 transition-colors"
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
                    <span>Signing in...</span>
                  </>
                ) : (
                  <>
                    <span>Sign In</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>
          )}

          <p className="mt-6 text-center text-sm text-slate-400">
            New to SeatSure?{" "}
            <Link
              to="/register"
              state={location.state}
              className="font-semibold text-violet-400 hover:text-violet-300 transition-colors"
            >
              Create an account
            </Link>
          </p>

          <div className="mt-5 pt-5 border-t border-indigo-500/20">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-2">
              Demo Account Quick-Fill
            </div>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setEmail("demo.attendee@seatsure.dev")}
                className="px-2.5 py-2 rounded-xl text-[11px] font-medium bg-navy-950/85 hover:bg-violet-600/20 text-slate-200 border border-indigo-500/25 transition-colors text-left"
              >
                <div className="font-semibold text-violet-200">Demo Attendee</div>
                <div className="text-[10px] text-slate-400 truncate">
                  demo.attendee@seatsure.dev
                </div>
              </button>
              <button
                type="button"
                onClick={() => setEmail("demo.organiser@seatsure.dev")}
                className="px-2.5 py-2 rounded-xl text-[11px] font-medium bg-navy-950/85 hover:bg-blue-600/20 text-slate-200 border border-indigo-500/25 transition-colors text-left"
              >
                <div className="font-semibold text-blue-200">Demo Organiser</div>
                <div className="text-[10px] text-slate-400 truncate">
                  demo.organiser@seatsure.dev
                </div>
              </button>
            </div>
            <p className="mt-2 text-[10px] text-slate-500">
              Seeded via <code className="text-indigo-300">python -m app.seed</code> (password configured via <code className="text-indigo-300">SEATSURE_DEMO_PASSWORD</code>).
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

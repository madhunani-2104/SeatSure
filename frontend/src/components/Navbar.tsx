import { Calendar, LayoutDashboard, LogOut, ShieldCheck, Ticket } from "lucide-react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export function Navbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    `inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium transition-all ${
      isActive
        ? "bg-violet-600/25 text-white border border-violet-500/40 shadow-sm shadow-violet-950/50"
        : "text-slate-300 hover:text-white hover:bg-white/5 border border-transparent"
    }`;

  return (
    <header className="sticky top-0 z-40 border-b border-indigo-500/20 bg-navy-950/85 backdrop-blur-xl">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
        <Link to="/events" className="flex items-center gap-2.5 group">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-violet-500 via-indigo-500 to-blue-500 flex items-center justify-center shadow-lg shadow-violet-600/30 group-hover:scale-105 transition-transform">
            <ShieldCheck className="w-5 h-5 text-white" />
          </div>
          <div className="leading-tight">
            <span className="font-bold text-lg tracking-tight bg-gradient-to-r from-white via-violet-200 to-blue-200 bg-clip-text text-transparent">
              SeatSure
            </span>
            <span className="hidden sm:block text-[10px] uppercase tracking-widest text-indigo-300/75">
              Zero-Oversell Booking
            </span>
          </div>
        </Link>

        {user && (
          <nav className="flex items-center gap-1 sm:gap-2">
            <NavLink to="/events" className={navLinkClass}>
              <Calendar className="w-4 h-4 text-blue-400" />
              <span>Events</span>
            </NavLink>
            <NavLink to="/bookings" className={navLinkClass}>
              <Ticket className="w-4 h-4 text-violet-400" />
              <span>My Bookings</span>
            </NavLink>
            {user.role === "organiser" && (
              <NavLink to="/organiser" className={navLinkClass}>
                <LayoutDashboard className="w-4 h-4 text-indigo-300" />
                <span className="hidden md:inline">Organiser</span>
              </NavLink>
            )}
          </nav>
        )}

        <div className="flex items-center gap-3">
          {user ? (
            <>
              <div className="hidden sm:flex flex-col items-end">
                <span className="text-xs font-medium text-slate-200">
                  {user.full_name}
                </span>
                <span className="text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                  {user.role}
                </span>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-slate-300 hover:text-white bg-navy-800/80 hover:bg-rose-500/20 border border-indigo-500/20 hover:border-rose-500/40 transition-all"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Sign Out</span>
              </button>
            </>
          ) : (
            <div className="flex items-center gap-2">
              <Link
                to="/login"
                className="px-3 py-1.5 rounded-lg text-sm font-medium text-slate-300 hover:text-white transition-colors"
              >
                Sign In
              </Link>
              <Link
                to="/register"
                className="px-3.5 py-1.5 rounded-lg text-sm font-semibold text-white bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 shadow-md shadow-violet-600/25 transition-all"
              >
                Get Started
              </Link>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}

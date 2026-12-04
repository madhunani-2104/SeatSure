import {
  Bell,
  Bot,
  Calendar,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Compass,
  Home,
  LayoutDashboard,
  LogOut,
  Menu,
  ShieldCheck,
  Ticket,
  User as UserIcon,
  X,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { SeatHold } from "../types/api";
import { CountdownTimer } from "./CountdownTimer";
import { SeatSureAssistant } from "./SeatSureAssistant";

export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [activeHolds, setActiveHolds] = useState<SeatHold[]>([]);

  const notifRef = useRef<HTMLDivElement | null>(null);
  const profileRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setMobileOpen(false);
    setNotifOpen(false);
    setProfileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!user) {
      return;
    }
    let mounted = true;
    const fetchActive = () => {
      api
        .getMyBookings()
        .then((res) => {
          if (mounted) {
            setActiveHolds(res.holds.filter((h) => h.status === "active"));
          }
        })
        .catch(() => {
          // Non-blocking notification refresh
        });
    };
    fetchActive();
    const timer = window.setInterval(fetchActive, 20000);
    return () => {
      mounted = false;
      window.clearInterval(timer);
    };
  }, [user, location.pathname]);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
      if (profileRef.current && !profileRef.current.contains(e.target as Node)) {
        setProfileOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  if (!user) {
    return <>{children}</>;
  }

  const navItems = [
    {
      to: "/",
      label: "Home",
      shortLabel: "Home",
      icon: Home,
    },
    {
      to: "/dashboard",
      label: "Dashboard",
      shortLabel: "Dash",
      icon: Compass,
    },
    {
      to: "/events",
      label: "Explore Events",
      shortLabel: "Events",
      icon: Calendar,
    },
    {
      to: "/bookings",
      label: "My Bookings",
      shortLabel: "Bookings",
      icon: Ticket,
    },
    {
      to: "/assistant",
      label: "SeatSure AI",
      shortLabel: "AI",
      icon: Bot,
    },
    ...(user.role === "organiser"
      ? [
          {
            to: "/organiser",
            label: "Organiser Hub",
            shortLabel: "Organiser",
            icon: LayoutDashboard,
          },
        ]
      : []),
    {
      to: "/profile",
      label: "Profile",
      shortLabel: "Profile",
      icon: UserIcon,
    },
  ];

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  const initials = user.full_name
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="min-h-screen flex">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden md:flex flex-col border-r border-indigo-500/20 bg-navy-950/85 backdrop-blur-xl transition-all duration-300 sticky top-0 h-screen z-30 ${
          collapsed ? "w-20" : "w-64"
        }`}
      >
        <div className="h-16 px-4 flex items-center justify-between border-b border-indigo-500/15">
          <Link
            to={user.role === "organiser" ? "/organiser" : "/dashboard"}
            className="flex items-center gap-2.5 overflow-hidden"
          >
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-violet-500 via-indigo-500 to-blue-500 flex items-center justify-center shadow-lg shadow-violet-600/30 shrink-0">
              <ShieldCheck className="w-5 h-5 text-white" />
            </div>
            {!collapsed && (
              <div className="leading-tight truncate">
                <span className="font-bold text-base tracking-tight bg-gradient-to-r from-white via-violet-200 to-blue-200 bg-clip-text text-transparent">
                  SeatSure
                </span>
                <span className="block text-[10px] text-indigo-300/75 truncate">
                  Every Seat Counts
                </span>
              </div>
            )}
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/5 transition-colors"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? (
              <ChevronRight className="w-4 h-4" />
            ) : (
              <ChevronLeft className="w-4 h-4" />
            )}
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1.5">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all ${
                    isActive
                      ? "bg-gradient-to-r from-violet-600/30 to-blue-600/20 text-white border border-violet-500/40 shadow-md shadow-violet-950/30"
                      : "text-slate-300 hover:text-white hover:bg-white/5 border border-transparent"
                  }`
                }
              >
                <Icon className="w-4 h-4 text-violet-300 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        <div className="p-3 border-t border-indigo-500/15">
          {!collapsed && (
            <div className="p-3 rounded-xl bg-navy-900/90 border border-indigo-500/20 mb-2.5">
              <div className="text-[11px] font-semibold text-white truncate">
                {user.full_name}
              </div>
              <div className="text-[10px] text-slate-400 truncate mt-0.5">
                {user.email}
              </div>
              <span className="inline-block mt-2 px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider bg-violet-500/20 text-violet-200 border border-violet-500/30">
                {user.role}
              </span>
            </div>
          )}
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-xl text-xs font-semibold text-slate-300 hover:text-rose-200 bg-navy-900/70 hover:bg-rose-500/15 border border-indigo-500/20 hover:border-rose-500/35 transition-all"
          >
            <LogOut className="w-3.5 h-3.5 shrink-0" />
            {!collapsed && <span>Sign Out</span>}
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative w-72 max-w-[85vw] bg-navy-950 border-r border-indigo-500/25 h-full p-4 flex flex-col z-10 animate-fade-slide-up">
            <div className="flex items-center justify-between pb-4 border-b border-indigo-500/15">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-violet-500 to-blue-500 flex items-center justify-center">
                  <ShieldCheck className="w-5 h-5 text-white" />
                </div>
                <div>
                  <div className="font-bold text-white">SeatSure</div>
                  <div className="text-[10px] text-indigo-300">
                    Every Seat Counts
                  </div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="p-1.5 text-slate-400 hover:text-white"
                aria-label="Close navigation menu"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <nav className="flex-1 py-4 space-y-1.5">
              {navItems.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    className={({ isActive }) =>
                      `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium ${
                        isActive
                          ? "bg-violet-600/25 text-white border border-violet-500/40"
                          : "text-slate-300 hover:text-white hover:bg-white/5"
                      }`
                    }
                  >
                    <Icon className="w-4 h-4 text-violet-300" />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}
            </nav>

            <button
              type="button"
              onClick={handleLogout}
              className="w-full py-2.5 rounded-xl text-sm font-semibold text-rose-200 bg-rose-500/15 border border-rose-500/30 flex items-center justify-center gap-2"
            >
              <LogOut className="w-4 h-4" />
              <span>Sign Out</span>
            </button>
          </div>
        </div>
      )}

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0 pb-24 md:pb-16">
        {/* Top Navbar */}
        <header className="sticky top-0 z-20 h-16 border-b border-indigo-500/20 bg-navy-950/80 backdrop-blur-xl px-4 sm:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="md:hidden p-2 rounded-lg text-slate-300 hover:text-white bg-navy-900 border border-indigo-500/20"
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="hidden sm:block text-xs text-slate-400">
              <span className="text-indigo-300 font-semibold">SeatSure</span>{" "}
              <span className="mx-1.5 text-slate-600">/</span>
              <span className="text-slate-200">
                Every Seat Counts. Every Booking Matters.
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {/* Notifications Bell */}
            <div className="relative" ref={notifRef}>
              <button
                type="button"
                onClick={() => setNotifOpen((o) => !o)}
                className="relative p-2 rounded-xl bg-navy-900/90 hover:bg-navy-800 border border-indigo-500/20 text-slate-300 hover:text-white transition-colors"
                aria-label="Active hold notifications"
              >
                <Bell className="w-4 h-4" />
                {activeHolds.length > 0 && (
                  <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-amber-500 text-navy-950 text-[10px] font-bold flex items-center justify-center">
                    {activeHolds.length}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="fixed inset-x-4 top-[4.25rem] sm:absolute sm:inset-auto sm:right-0 sm:mt-2 sm:w-80 glass-popover rounded-2xl p-4 z-50 animate-fade-slide-up">
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-xs font-bold uppercase tracking-wider text-white">
                      Active Hold Alerts
                    </span>
                    <Link
                      to="/bookings"
                      className="text-[11px] text-violet-300 hover:text-white"
                    >
                      View all
                    </Link>
                  </div>
                  {activeHolds.length === 0 ? (
                    <p className="text-xs text-slate-400 py-2">
                      No active seat holds right now.
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {activeHolds.map((h) => (
                        <Link
                          key={h.id}
                          to={`/events/${h.event_id}`}
                          className="block p-2.5 rounded-xl bg-navy-950/85 border border-amber-500/25 hover:border-amber-400/50 transition-colors"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-white truncate">
                              {h.event_title ?? "Event Hold"}
                            </span>
                            <CountdownTimer
                              expiresAt={h.expires_at}
                              serverTime={h.server_time}
                            />
                          </div>
                          <div className="text-[11px] text-slate-400 mt-1">
                            {h.seat_count} seat(s) waiting confirmation
                          </div>
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Profile Menu */}
            <div className="relative" ref={profileRef}>
              <button
                type="button"
                onClick={() => setProfileOpen((o) => !o)}
                className="flex items-center gap-2 pl-2 pr-3 py-1.5 rounded-xl bg-navy-900/90 hover:bg-navy-800 border border-indigo-500/20 transition-colors"
              >
                <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-violet-500 to-blue-600 text-white text-xs font-bold flex items-center justify-center">
                  {initials || <UserIcon className="w-3.5 h-3.5" />}
                </div>
                <div className="hidden sm:block text-left leading-tight">
                  <div className="text-xs font-semibold text-white">
                    {user.full_name}
                  </div>
                  <div className="text-[10px] uppercase tracking-wider text-indigo-300">
                    {user.role}
                  </div>
                </div>
                <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
              </button>

              {profileOpen && (
                <div className="absolute right-0 mt-2 w-60 glass-popover rounded-2xl p-3 z-50 animate-fade-slide-up">
                  <div className="px-2.5 py-2 border-b border-indigo-500/15 mb-2">
                    <div className="text-xs font-bold text-white truncate">
                      {user.full_name}
                    </div>
                    <div className="text-[11px] text-slate-400 truncate">
                      {user.email}
                    </div>
                  </div>
                  <Link
                    to="/profile"
                    className="block px-2.5 py-2 rounded-lg text-xs text-slate-200 hover:bg-white/5"
                  >
                    Profile & Account
                  </Link>
                  <Link
                    to="/dashboard"
                    className="block px-2.5 py-2 rounded-lg text-xs text-slate-200 hover:bg-white/5"
                  >
                    Attendee Dashboard
                  </Link>
                  <Link
                    to="/bookings"
                    className="block px-2.5 py-2 rounded-lg text-xs text-slate-200 hover:bg-white/5"
                  >
                    My Bookings
                  </Link>
                  <Link
                    to="/assistant"
                    className="block px-2.5 py-2 rounded-lg text-xs text-slate-200 hover:bg-white/5"
                  >
                    SeatSure AI Agent
                  </Link>
                  {user.role === "organiser" && (
                    <Link
                      to="/organiser"
                      className="block px-2.5 py-2 rounded-lg text-xs text-violet-200 hover:bg-white/5"
                    >
                      Organiser Hub
                    </Link>
                  )}
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="w-full text-left mt-1 px-2.5 py-2 rounded-lg text-xs font-semibold text-rose-300 hover:bg-rose-500/15 flex items-center gap-2"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    <span>Sign Out</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Page Content with smooth transition */}
        <main
          key={location.pathname}
          className="flex-1 animate-fade-slide-up"
        >
          {children}
        </main>
      </div>

      {/* Mobile Bottom Nav */}
      <nav className="md:hidden fixed bottom-0 inset-x-0 z-30 h-14 bg-navy-950/95 backdrop-blur-xl border-t border-indigo-500/20 flex items-center justify-around px-1">
        {navItems
          .filter((item) => item.to !== "/" && item.to !== "/profile")
          .map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `flex flex-col items-center justify-center gap-0.5 px-2.5 py-1 rounded-lg text-[10px] font-medium ${
                    isActive ? "text-violet-300" : "text-slate-400"
                  }`
                }
              >
                <Icon className="w-4 h-4" />
                <span>{item.shortLabel}</span>
              </NavLink>
            );
          })}
      </nav>

      {location.pathname !== "/assistant" && <SeatSureAssistant />}
    </div>
  );
}

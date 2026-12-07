import {
  Activity,
  Bell,
  LayoutDashboard,
  LogOut,
  Menu,
  Server,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { NavLink, useNavigate } from "react-router-dom";

import { useAuth } from "../context/AuthContext";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/machines", label: "Machines", icon: Server, end: false },
  { to: "/alerts", label: "Alerts", icon: Bell, end: false },
  { to: "/settings", label: "Thresholds", icon: SlidersHorizontal, end: false },
];

export function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  const renderNavLinks = (onSelect?: () => void) =>
    NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
      <NavLink
        key={to}
        to={to}
        end={end}
        onClick={onSelect}
        className={({ isActive }) =>
          `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
            isActive
              ? "border border-indigo-500/30 bg-indigo-500/15 text-indigo-300"
              : "border border-transparent text-slate-400 hover:bg-panel hover:text-slate-200"
          }`
        }
      >
        <Icon className="h-4 w-4 shrink-0" />
        <span>{label}</span>
      </NavLink>
    ));

  return (
    <div className="min-h-screen bg-canvas text-slate-100 lg:flex">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-800 bg-surface lg:flex">
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-800 px-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <Activity className="h-4 w-4" />
          </div>
          <div>
            <span className="text-sm font-semibold tracking-tight text-slate-100">CloudPulse</span>
            <p className="text-[11px] text-slate-400">Infrastructure Monitor</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1.5 p-4">{renderNavLinks()}</nav>

        <div className="border-t border-slate-800 p-4">
          <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-panel px-3 py-2.5">
            <div>
              <p className="text-xs font-medium text-slate-200">{user?.username ?? "admin"}</p>
              <p className="text-[11px] uppercase tracking-wider text-violet-400">
                {user?.role ?? "admin"}
              </p>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              title="Sign out"
              className="rounded-lg p-1.5 text-slate-400 hover:bg-surface hover:text-rose-300"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Mobile Top Header */}
      <div className="flex h-14 items-center justify-between border-b border-slate-800 bg-surface px-4 lg:hidden">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <Activity className="h-4 w-4" />
          </div>
          <span className="text-sm font-semibold text-slate-100">CloudPulse</span>
        </div>
        <button
          type="button"
          onClick={() => setMobileMenuOpen((prev) => !prev)}
          className="rounded-lg border border-slate-800 p-2 text-slate-300"
          aria-label="Toggle navigation menu"
        >
          {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
        </button>
      </div>

      {/* Mobile Drawer */}
      {mobileMenuOpen ? (
        <div className="border-b border-slate-800 bg-surface p-4 lg:hidden">
          <nav className="space-y-1.5">{renderNavLinks(() => setMobileMenuOpen(false))}</nav>
          <button
            type="button"
            onClick={handleLogout}
            className="mt-4 flex w-full items-center justify-center gap-2 rounded-lg border border-slate-800 bg-panel px-3 py-2 text-xs font-medium text-rose-300"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out ({user?.username ?? "admin"})
          </button>
        </div>
      ) : null}

      {/* Main Content */}
      <main className="flex-1 overflow-x-hidden">
        <div className="mx-auto max-w-7xl p-4 sm:p-6 lg:p-8">{children}</div>
      </main>
    </div>
  );
}

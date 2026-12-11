import { useState } from "react";
import {
  Activity,
  BookOpen,
  History,
  LayoutDashboard,
  Menu,
  ShieldCheck,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import type { HealthResponse } from "../types/api";
import { StatusBadge } from "./StatusBadge";

export type NavPage =
  | "dashboard"
  | "customers"
  | "knowledge"
  | "generator"
  | "history"
  | "monitoring";

interface LayoutProps {
  activePage: NavPage;
  onNavigate: (page: NavPage) => void;
  health: HealthResponse | null;
  adminUser: string | null;
  onOpenAdminLogin: () => void;
  onLogoutAdmin: () => void;
  children: React.ReactNode;
}

const NAV_ITEMS: Array<{ id: NavPage; label: string; icon: typeof LayoutDashboard }> = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "customers", label: "Customer Profiles", icon: Users },
  { id: "knowledge", label: "Brand Knowledge Base", icon: BookOpen },
  { id: "generator", label: "Campaign Generator", icon: Sparkles },
  { id: "history", label: "Campaign History", icon: History },
  { id: "monitoring", label: "Monitoring", icon: Activity },
];

export function Layout({
  activePage,
  onNavigate,
  health,
  adminUser,
  onOpenAdminLogin,
  onLogoutAdmin,
  children,
}: LayoutProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between p-4">
      <div>
        <div className="flex items-center gap-3 px-2 py-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-electric-500 to-violetaccent-600 shadow-lg shadow-electric-600/25">
            <Sparkles className="h-5 w-5 text-white" />
          </div>
          <div>
            <p className="text-sm font-bold tracking-tight text-white">PulseForge AI</p>
            <p className="text-[11px] text-slate-400">Multi-Modal Personalization</p>
          </div>
        </div>

        <nav className="mt-6 space-y-1.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onNavigate(item.id);
                  setMobileOpen(false);
                }}
                className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  active
                    ? "bg-gradient-to-r from-electric-600/25 to-violetaccent-600/20 text-white border border-electric-500/30 shadow-sm"
                    : "text-slate-400 hover:bg-navy-800/80 hover:text-slate-200 border border-transparent"
                }`}
              >
                <Icon className={`h-4 w-4 ${active ? "text-electric-400" : ""}`} />
                {item.label}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="space-y-3 border-t border-slate-800/80 pt-4">
        {health && (
          <div className="rounded-xl border border-slate-800 bg-navy-950/80 p-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-medium text-slate-300">System Health</span>
              <StatusBadge status={health.status} />
            </div>
            <div className="mt-2.5 grid grid-cols-2 gap-1.5 text-[11px] text-slate-400">
              <span>DB: {health.database.available ? health.database.dialect : "offline"}</span>
              <span>Redis: {health.redis.available ? "active" : "degraded"}</span>
              <span>FAISS: {health.faiss.total_vectors} vecs</span>
              <span>LLM: {health.llm.available ? "online" : "offline"}</span>
            </div>
          </div>
        )}

        {adminUser ? (
          <div className="flex items-center justify-between rounded-xl border border-emerald-500/20 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
            <span className="flex items-center gap-1.5 font-medium">
              <ShieldCheck className="h-4 w-4" /> {adminUser}
            </span>
            <button type="button" onClick={onLogoutAdmin} className="text-[11px] underline hover:text-white">
              Sign out
            </button>
          </div>
        ) : (
          <button type="button" onClick={onOpenAdminLogin} className="btn-secondary w-full text-xs">
            <ShieldCheck className="h-4 w-4 text-electric-400" />
            Admin Sign-In
          </button>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-navy-950 text-slate-100">
      {/* Background atmospheric glow */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="absolute -top-40 left-1/4 h-96 w-96 rounded-full bg-electric-600/10 blur-[120px]" />
        <div className="absolute bottom-0 right-1/4 h-96 w-96 rounded-full bg-violetaccent-600/10 blur-[120px]" />
      </div>

      <div className="relative flex min-h-screen">
        {/* Desktop sidebar */}
        <aside className="hidden w-64 shrink-0 border-r border-slate-800/80 bg-navy-900/90 lg:block">
          <div className="sticky top-0 h-screen">{sidebarContent}</div>
        </aside>

        {/* Mobile sidebar drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <div className="fixed inset-0 bg-black/70" onClick={() => setMobileOpen(false)} />
            <div className="relative z-10 w-64 border-r border-slate-800 bg-navy-900">
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="absolute right-3 top-3 rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
              {sidebarContent}
            </div>
          </div>
        )}

        {/* Main content */}
        <div className="flex flex-1 flex-col min-w-0">
          <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-800/80 bg-navy-950/80 px-4 py-3 backdrop-blur-md lg:hidden">
            <div className="flex items-center gap-2.5">
              <Sparkles className="h-5 w-5 text-electric-400" />
              <span className="text-sm font-bold text-white">PulseForge AI</span>
            </div>
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-slate-800 bg-navy-900 p-2 text-slate-300"
            >
              <Menu className="h-5 w-5" />
            </button>
          </header>

          <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
        </div>
      </div>
    </div>
  );
}

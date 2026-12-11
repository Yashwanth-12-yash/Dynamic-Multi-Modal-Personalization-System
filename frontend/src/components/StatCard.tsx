import type { LucideIcon } from "lucide-react";

interface StatCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon: LucideIcon;
  accent?: "blue" | "violet" | "emerald" | "rose" | "amber";
}

const ACCENT_MAP = {
  blue: "from-electric-500/20 to-electric-600/5 text-electric-400 border-electric-500/20",
  violet: "from-violetaccent-500/20 to-violetaccent-600/5 text-violetaccent-400 border-violetaccent-500/20",
  emerald: "from-emerald-500/20 to-emerald-600/5 text-emerald-400 border-emerald-500/20",
  rose: "from-rose-500/20 to-rose-600/5 text-rose-400 border-rose-500/20",
  amber: "from-amber-500/20 to-amber-600/5 text-amber-400 border-amber-500/20",
};

export function StatCard({ title, value, subtitle, icon: Icon, accent = "blue" }: StatCardProps) {
  return (
    <div className="glass-card p-5 transition duration-200 hover:border-slate-700">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">{title}</p>
          <p className="mt-2 text-2xl font-bold tracking-tight text-white">{value}</p>
          {subtitle && <p className="mt-1 text-xs text-slate-400">{subtitle}</p>}
        </div>
        <div
          className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border bg-gradient-to-br ${ACCENT_MAP[accent]}`}
        >
          <Icon className="h-5 w-5" />
        </div>
      </div>
    </div>
  );
}

interface StatusBadgeProps {
  status: string;
}

const STYLE_MAP: Record<string, string> = {
  completed: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  active: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  healthy: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  partial_success: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  processing: "border-electric-500/30 bg-electric-500/10 text-electric-400",
  queued: "border-violetaccent-500/30 bg-violetaccent-500/10 text-violetaccent-400",
  pending: "border-slate-600/50 bg-slate-700/30 text-slate-300",
  degraded: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  failed: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  unhealthy: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  skipped: "border-slate-700 bg-slate-800/60 text-slate-400",
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const key = status.toLowerCase();
  const classes = STYLE_MAP[key] || "border-slate-700 bg-slate-800 text-slate-300";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${classes}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {status.replace(/_/g, " ")}
    </span>
  );
}

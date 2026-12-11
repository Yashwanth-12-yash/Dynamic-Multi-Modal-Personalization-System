import { useEffect, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Clock,
  FileText,
  Image as ImageIcon,
  Layers,
  RefreshCw,
  Users,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EmptyState } from "../components/EmptyState";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import { dashboardApi, extractApiError } from "../services/api";
import type { DashboardStats } from "../types/api";

export function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadStats = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await dashboardApi.getStats();
      setStats(data);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadStats();
  }, []);

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-9 w-64 animate-pulse rounded-xl bg-navy-800" />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[...Array(8)].map((_, i) => (
            <div key={i} className="h-28 animate-pulse rounded-2xl bg-navy-900 border border-slate-800" />
          ))}
        </div>
      </div>
    );
  }

  if (error || !stats) {
    return (
      <EmptyState
        icon={AlertTriangle}
        title="Unable to load dashboard metrics"
        description={error || "Backend API did not return dashboard statistics."}
        actionLabel="Retry"
        onAction={loadStats}
      />
    );
  }

  const outcomeData = [
    { name: "Completed", count: stats.successful_generations, color: "#10B981" },
    { name: "Partial", count: stats.partial_generations, color: "#F59E0B" },
    { name: "Failed", count: stats.failed_generations, color: "#F43F5E" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Executive Overview</h1>
          <p className="mt-1 text-sm text-slate-400">
            Live personalization throughput, RAG assets, and multi-modal generation telemetry.
          </p>
        </div>
        <button type="button" onClick={loadStats} className="btn-secondary">
          <RefreshCw className="h-4 w-4" />
          Refresh Stats
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          title="Registered Customers"
          value={stats.total_customers}
          subtitle="Active profiles in store"
          icon={Users}
          accent="blue"
        />
        <StatCard
          title="Total Campaigns"
          value={stats.total_campaigns}
          subtitle={`${stats.total_brand_documents} brand docs indexed`}
          icon={Layers}
          accent="violet"
        />
        <StatCard
          title="Successful Generations"
          value={stats.successful_generations}
          subtitle={`${stats.partial_generations} partial · ${stats.failed_generations} failed`}
          icon={CheckCircle2}
          accent="emerald"
        />
        <StatCard
          title="Avg Generation Time"
          value={`${stats.average_generation_time_ms.toFixed(0)} ms`}
          subtitle="Measured end-to-end latency"
          icon={Clock}
          accent="amber"
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          title="Text Generations"
          value={stats.text_generation_count}
          subtitle="Completed copy payloads"
          icon={FileText}
          accent="blue"
        />
        <StatCard
          title="Image Generations"
          value={stats.image_generation_count}
          subtitle="Completed SDXL visual assets"
          icon={ImageIcon}
          accent="violet"
        />
        <StatCard
          title="Failed Generations"
          value={stats.failed_generations}
          subtitle="Tracked for reliability"
          icon={AlertTriangle}
          accent="rose"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="glass-card p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-white">Daily Campaign Analytics</h2>
              <p className="text-xs text-slate-400">7-day request volume and completion breakdown</p>
            </div>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={stats.daily_analytics}>
                <defs>
                  <linearGradient id="electricFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3B82F6" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#3B82F6" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="emeraldFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10B981" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#10B981" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="date" stroke="#64748B" fontSize={12} />
                <YAxis stroke="#64748B" fontSize={12} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0B1120",
                    borderColor: "#1E293B",
                    borderRadius: "12px",
                    color: "#F8FAFC",
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="total"
                  name="Total Requests"
                  stroke="#3B82F6"
                  fill="url(#electricFill)"
                  strokeWidth={2}
                />
                <Area
                  type="monotone"
                  dataKey="completed"
                  name="Completed"
                  stroke="#10B981"
                  fill="url(#emeraldFill)"
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="glass-card p-5">
          <h2 className="text-base font-semibold text-white">Generation Success Chart</h2>
          <p className="mb-4 text-xs text-slate-400">Outcome distribution across all requests</p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={outcomeData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="name" stroke="#64748B" fontSize={12} />
                <YAxis stroke="#64748B" fontSize={12} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0B1120",
                    borderColor: "#1E293B",
                    borderRadius: "12px",
                    color: "#F8FAFC",
                  }}
                />
                <Bar dataKey="count" radius={[8, 8, 0, 0]}>
                  {outcomeData.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="glass-card p-5">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-white">Recent Campaign Activity</h2>
            <p className="text-xs text-slate-400">Latest personalized generations saved in database</p>
          </div>
        </div>
        {stats.recent_campaigns.length === 0 ? (
          <EmptyState
            icon={BookOpen}
            title="No campaigns generated yet"
            description="Open Campaign Generator to produce your first personalized text or multi-modal campaign."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-800 text-xs uppercase tracking-wider text-slate-400">
                  <th className="pb-3 pr-4">Campaign</th>
                  <th className="pb-3 pr-4">Customer</th>
                  <th className="pb-3 pr-4">Product</th>
                  <th className="pb-3 pr-4">Modality</th>
                  <th className="pb-3 pr-4">Latency</th>
                  <th className="pb-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {stats.recent_campaigns.map((c) => (
                  <tr key={c.campaign_id} className="hover:bg-navy-850/60">
                    <td className="py-3 pr-4">
                      <p className="font-medium text-white">{c.headline || c.campaign_id}</p>
                      <p className="text-xs text-slate-500">{c.campaign_id}</p>
                    </td>
                    <td className="py-3 pr-4 text-slate-300">{c.customer_name}</td>
                    <td className="py-3 pr-4 text-slate-300">{c.product_name}</td>
                    <td className="py-3 pr-4 capitalize text-electric-400">{c.modality}</td>
                    <td className="py-3 pr-4 text-slate-400">
                      {c.total_latency_ms != null ? `${c.total_latency_ms.toFixed(0)} ms` : "—"}
                    </td>
                    <td className="py-3">
                      <StatusBadge status={c.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

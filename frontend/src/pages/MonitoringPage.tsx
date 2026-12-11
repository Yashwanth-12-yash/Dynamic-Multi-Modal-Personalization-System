import { useEffect, useState } from "react";
import {
  Activity,
  AlertOctagon,
  CheckCircle2,
  Cpu,
  Database,
  RefreshCw,
  RotateCcw,
  Server,
} from "lucide-react";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import { adminApi, dashboardApi, extractApiError } from "../services/api";
import type { MonitoringOverview } from "../types/api";

interface MonitoringPageProps {
  adminUser: string | null;
}

export function MonitoringPage({ adminUser }: MonitoringPageProps) {
  const [data, setData] = useState<MonitoringOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [resetMsg, setResetMsg] = useState<string | null>(null);

  const loadMetrics = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await dashboardApi.getMonitoring();
      setData(res);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMetrics();
    const timer = window.setInterval(loadMetrics, 15000);
    return () => window.clearInterval(timer);
  }, []);

  const handleResetCircuits = async () => {
    setResetMsg(null);
    setError(null);
    try {
      await adminApi.resetCircuits();
      setResetMsg("Circuit breakers reset.");
      await loadMetrics();
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  if (loading && !data) {
    return (
      <div className="space-y-4">
        {[...Array(4)].map((_, i) => (
          <div key={i} className="h-28 animate-pulse rounded-2xl bg-navy-900 border border-slate-800" />
        ))}
      </div>
    );
  }

  if (!data) {
    return (
      <div className="glass-card p-6 text-sm text-rose-300">
        {error || "Monitoring metrics unavailable."}
      </div>
    );
  }

  const llmInfo = data.model_availability.llm as Record<string, unknown>;
  const imgInfo = data.model_availability.image_service as Record<string, unknown>;
  const faissInfo = data.model_availability.faiss as Record<string, unknown>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">System Monitoring</h1>
          <p className="mt-1 text-sm text-slate-400">
            Real-time API latencies, queue depths, model service health, and error audit stream.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {adminUser && (
            <button type="button" onClick={handleResetCircuits} className="btn-secondary text-xs">
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Circuit Breakers
            </button>
          )}
          <button type="button" onClick={loadMetrics} className="btn-secondary">
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}
      {resetMsg && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-300">
          {resetMsg}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          title="Total API Requests"
          value={data.total_api_requests}
          subtitle={`${data.active_jobs} active jobs running`}
          icon={Activity}
          accent="blue"
        />
        <StatCard
          title="Successful Requests"
          value={data.successful_requests}
          subtitle={`${data.partial_requests} partial success`}
          icon={CheckCircle2}
          accent="emerald"
        />
        <StatCard
          title="Failed Requests"
          value={data.failed_requests}
          subtitle="Logged for diagnostics"
          icon={AlertOctagon}
          accent="rose"
        />
        <StatCard
          title="Avg API Latency"
          value={`${data.average_api_latency_ms.toFixed(0)} ms`}
          subtitle={`Text: ${data.average_text_latency_ms.toFixed(0)}ms · Img: ${data.average_image_latency_ms.toFixed(0)}ms`}
          icon={Cpu}
          accent="violet"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="glass-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Server className="h-4 w-4 text-electric-400" />
              LLM Text Engine
            </h2>
            <StatusBadge status={llmInfo.available ? "active" : "failed"} />
          </div>
          <div className="space-y-1.5 text-xs text-slate-400">
            <p>
              Provider: <span className="text-slate-200">{String(llmInfo.provider || "ollama")}</span>
            </p>
            <p>
              Primary Model:{" "}
              <span className="text-slate-200">{String(llmInfo.primary_model || "llama3.1:8b")}</span>
            </p>
            <p>
              Fallback Model:{" "}
              <span className="text-slate-200">{String(llmInfo.fallback_model || "N/A")}</span>
            </p>
            {Boolean(llmInfo.error) && (
              <p className="text-amber-300">Status Note: {String(llmInfo.error)}</p>
            )}
          </div>
        </div>

        <div className="glass-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Cpu className="h-4 w-4 text-violetaccent-400" />
              SDXL Image Service
            </h2>
            <StatusBadge status={imgInfo.available ? "active" : "failed"} />
          </div>
          <div className="space-y-1.5 text-xs text-slate-400">
            <p>
              Provider: <span className="text-slate-200">{String(imgInfo.provider || "comfyui")}</span>
            </p>
            <p>
              Model: <span className="text-slate-200">{String(imgInfo.model || "sd_xl_base_1.0")}</span>
            </p>
            <p>
              Dimensions: <span className="text-slate-200">{String(imgInfo.dimensions || "1024x1024")}</span>
            </p>
            {Boolean(imgInfo.error) && (
              <p className="text-amber-300">Status Note: {String(imgInfo.error)}</p>
            )}
          </div>
        </div>

        <div className="glass-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Database className="h-4 w-4 text-emerald-400" />
              Queue & Vector Store
            </h2>
            <StatusBadge status={data.queue_status.redis.available ? "active" : "degraded"} />
          </div>
          <div className="space-y-1.5 text-xs text-slate-400">
            <p>
              Redis Mode: <span className="text-slate-200">{data.queue_status.redis.mode}</span>
            </p>
            <p>
              Celery Depth:{" "}
              <span className="text-slate-200">
                {data.queue_status.celery_queue_depth ?? "N/A"}
              </span>{" "}
              · Async Queue:{" "}
              <span className="text-slate-200">{data.queue_status.in_process_async_queue_depth}</span>
            </p>
            <p>
              FAISS Vectors:{" "}
              <span className="text-slate-200">{String(faissInfo.total_vectors ?? 0)}</span> (
              {faissInfo.available ? "ready" : "unavailable"})
            </p>
          </div>
        </div>
      </div>

      <div className="glass-card p-5">
        <h2 className="mb-4 text-base font-semibold text-white">Recent Errors & Partial Failures</h2>
        {data.recent_errors.length === 0 ? (
          <p className="text-sm text-slate-400">No generation errors recorded.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 uppercase tracking-wider text-slate-400">
                  <th className="pb-3 pr-4">Request ID</th>
                  <th className="pb-3 pr-4">Customer</th>
                  <th className="pb-3 pr-4">Modality</th>
                  <th className="pb-3 pr-4">Status</th>
                  <th className="pb-3 pr-4">Error Details</th>
                  <th className="pb-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {data.recent_errors.map((err) => (
                  <tr key={err.id}>
                    <td className="py-3 pr-4 font-mono text-electric-400">{err.request_id}</td>
                    <td className="py-3 pr-4 text-slate-300">{err.customer_id || "—"}</td>
                    <td className="py-3 pr-4 capitalize text-slate-300">{err.generation_type || "—"}</td>
                    <td className="py-3 pr-4">
                      <StatusBadge status={err.status} />
                    </td>
                    <td className="py-3 pr-4 text-rose-300 max-w-md truncate">
                      {err.error_details || "No error detail"}
                    </td>
                    <td className="py-3 text-slate-400">
                      {new Date(err.request_timestamp).toLocaleString()}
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

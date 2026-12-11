import { useEffect, useState } from "react";
import { Download, Eye, History, RefreshCw, Search, Trash2, X } from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { StatusBadge } from "../components/StatusBadge";
import { campaignsApi, extractApiError } from "../services/api";
import type { CampaignSummary } from "../types/api";

export function CampaignHistoryPage() {
  const [campaigns, setCampaigns] = useState<CampaignSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [modalityFilter, setModalityFilter] = useState("");
  const [viewing, setViewing] = useState<CampaignSummary | null>(null);
  const [regeneratingImage, setRegeneratingImage] = useState(false);

  const loadCampaigns = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await campaignsApi.list({
        search: search || undefined,
        status: statusFilter || undefined,
        modality: modalityFilter || undefined,
        page_size: 50,
      });
      setCampaigns(res.items);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadCampaigns();
  }, [statusFilter, modalityFilter]);

  const handleDelete = async (campaignId: string) => {
    try {
      await campaignsApi.remove(campaignId);
      if (viewing?.campaign_id === campaignId) setViewing(null);
      await loadCampaigns();
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  const handleRegenerateImage = async (campaignId: string) => {
    setRegeneratingImage(true);
    setError(null);
    try {
      await campaignsApi.regenerateImage(campaignId, false);
      const updated = await campaignsApi.get(campaignId);
      setViewing(updated);
      await loadCampaigns();
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setRegeneratingImage(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-white">Campaign History</h1>
        <p className="mt-1 text-sm text-slate-400">
          Inspect, filter, download assets, or clean up previously generated personalized campaigns.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <div className="glass-card flex flex-wrap items-center gap-3 p-4">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-500" />
          <input
            className="input-dark pl-10"
            placeholder="Search by campaign ID, customer, product, or headline..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadCampaigns()}
          />
        </div>
        <select
          className="input-dark w-auto"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All Statuses</option>
          <option value="completed">Completed</option>
          <option value="partial_success">Partial Success</option>
          <option value="processing">Processing</option>
          <option value="failed">Failed</option>
        </select>
        <select
          className="input-dark w-auto"
          value={modalityFilter}
          onChange={(e) => setModalityFilter(e.target.value)}
        >
          <option value="">All Modalities</option>
          <option value="text">Text</option>
          <option value="image">Image</option>
          <option value="multimodal">Multimodal</option>
        </select>
        <button type="button" onClick={loadCampaigns} className="btn-secondary">
          Filter
        </button>
      </div>

      {loading ? (
        <div className="space-y-3">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="h-20 animate-pulse rounded-2xl bg-navy-900 border border-slate-800" />
          ))}
        </div>
      ) : campaigns.length === 0 ? (
        <EmptyState
          icon={History}
          title="No campaigns found"
          description="Try adjusting your search filters or create a new campaign in Campaign Generator."
        />
      ) : (
        <div className="glass-card overflow-x-auto p-5">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-xs uppercase tracking-wider text-slate-400">
                <th className="pb-3 pr-4">Campaign / Headline</th>
                <th className="pb-3 pr-4">Customer</th>
                <th className="pb-3 pr-4">Product</th>
                <th className="pb-3 pr-4">Type</th>
                <th className="pb-3 pr-4">Created</th>
                <th className="pb-3 pr-4">Status</th>
                <th className="pb-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {campaigns.map((c) => (
                <tr key={c.campaign_id} className="hover:bg-navy-850/60">
                  <td className="py-3.5 pr-4">
                    <p className="font-medium text-white">{c.headline || c.campaign_id}</p>
                    <p className="text-xs text-slate-500">
                      {c.campaign_id} · {c.brand_name}
                    </p>
                  </td>
                  <td className="py-3.5 pr-4 text-slate-300">{c.customer_name_snapshot}</td>
                  <td className="py-3.5 pr-4 text-slate-300">{c.product_name}</td>
                  <td className="py-3.5 pr-4 capitalize text-electric-400">{c.modality}</td>
                  <td className="py-3.5 pr-4 text-xs text-slate-400">
                    {new Date(c.created_at).toLocaleString()}
                  </td>
                  <td className="py-3.5 pr-4">
                    <StatusBadge status={c.status} />
                  </td>
                  <td className="py-3.5 text-right">
                    <div className="inline-flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => setViewing(c)}
                        className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
                        title="View campaign"
                      >
                        <Eye className="h-4 w-4" />
                      </button>
                      {c.image_url && (
                        <a
                          href={c.image_url}
                          download={`${c.campaign_id}.png`}
                          className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-electric-400"
                          title="Download image"
                        >
                          <Download className="h-4 w-4" />
                        </a>
                      )}
                      <button
                        type="button"
                        onClick={() => handleDelete(c.campaign_id)}
                        className="rounded-lg p-2 text-slate-400 hover:bg-rose-500/10 hover:text-rose-400"
                        title="Delete campaign"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {viewing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="glass-card max-h-[90vh] w-full max-w-2xl overflow-y-auto p-6 space-y-4">
            <div className="flex items-start justify-between border-b border-slate-800 pb-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs text-electric-400">{viewing.campaign_id}</span>
                  <StatusBadge status={viewing.status} />
                </div>
                <h2 className="mt-1 text-lg font-bold text-white">
                  {viewing.headline || viewing.product_name}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setViewing(null)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="grid gap-3 text-xs text-slate-300 sm:grid-cols-2">
              <p>
                <span className="text-slate-500">Customer:</span> {viewing.customer_name_snapshot} (
                {viewing.customer_id_ref})
              </p>
              <p>
                <span className="text-slate-500">Brand / Product:</span> {viewing.brand_name} ·{" "}
                {viewing.product_name}
              </p>
              <p>
                <span className="text-slate-500">Campaign Type:</span> {viewing.campaign_type}
              </p>
              <p>
                <span className="text-slate-500">Tone / Language:</span> {viewing.preferred_tone} ·{" "}
                {viewing.content_language}
              </p>
            </div>

            {viewing.description && (
              <div className="rounded-xl border border-slate-800 bg-navy-950/80 p-4 space-y-2">
                <p className="text-sm leading-relaxed text-slate-200">{viewing.description}</p>
                {viewing.call_to_action && (
                  <p className="text-xs font-semibold text-electric-400">
                    CTA: {viewing.call_to_action}
                  </p>
                )}
                {viewing.reasoning_summary && (
                  <p className="text-xs text-slate-400">{viewing.reasoning_summary}</p>
                )}
              </div>
            )}

            {viewing.image_url ? (
              <div className="space-y-2">
                <img
                  src={viewing.image_url}
                  alt={viewing.product_name}
                  className="max-h-80 w-full rounded-xl border border-slate-800 object-contain bg-navy-950"
                />
                <div className="flex flex-wrap gap-2">
                  <a href={viewing.image_url} download={`${viewing.campaign_id}.png`} className="btn-secondary text-xs">
                    <Download className="h-3.5 w-3.5" />
                    Download Generated Image
                  </a>
                  <button
                    type="button"
                    disabled={regeneratingImage}
                    onClick={() => handleRegenerateImage(viewing.campaign_id)}
                    className="btn-secondary text-xs"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${regeneratingImage ? "animate-spin" : ""}`} />
                    {regeneratingImage ? "Regenerating..." : "Regenerate Image"}
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-navy-950/70 p-3 text-xs text-slate-400">
                <span>No image generated yet for this campaign.</span>
                <button
                  type="button"
                  disabled={regeneratingImage}
                  onClick={() => handleRegenerateImage(viewing.campaign_id)}
                  className="btn-secondary text-xs"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${regeneratingImage ? "animate-spin" : ""}`} />
                  {regeneratingImage ? "Generating..." : "Generate Image"}
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

import { useEffect, useState } from "react";
import {
  Bookmark,
  Check,
  Copy,
  Download,
  Image as ImageIcon,
  RefreshCw,
  Sparkles,
  Wand2,
} from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import { campaignsApi, customersApi, extractApiError, generationApi } from "../services/api";
import type {
  CampaignGeneratePayload,
  CampaignType,
  Customer,
  GenerationModality,
  GenerationResponse,
  ToneOption,
} from "../types/api";

const CAMPAIGN_TYPES: CampaignType[] = [
  "Product promotion",
  "New product launch",
  "Seasonal marketing",
  "Discount announcement",
  "Customer retention",
  "Brand awareness",
];

const TONE_OPTIONS: ToneOption[] = ["Professional", "Friendly", "Premium", "Exciting", "Minimalist"];

const PRODUCT_PRESETS = [
  {
    brand_name: "Aether Audio",
    product_name: "Aether Studio Pro Wireless Headphones",
    product_description:
      "Flagship hybrid active noise-canceling over-ear wireless headphones with 45-hour battery life, lossless LDAC audio, and aerospace aluminum earcups.",
    campaign_objective: "Highlight premium acoustic craftsmanship and wireless freedom",
  },
  {
    brand_name: "Aether Audio",
    product_name: "Aether Air Lite Wireless Headphones",
    product_description:
      "Lightweight everyday wireless headphones with punchy dynamic bass, 32-hour battery, fast USB-C charging, and comfortable memory-foam cushions.",
    campaign_objective: "Drive affordable everyday audio conversions for commuters",
  },
  {
    brand_name: "Veloce Wear",
    product_name: "Veloce Pace Watch X",
    product_description:
      "Dual-band GPS multisport smartwatch with sapphire lens, 14-day battery endurance, and real-time cadence analytics.",
    campaign_objective: "Convert marathon and endurance athletes ahead of race season",
  },
];

export function CampaignGeneratorPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [modality, setModality] = useState<GenerationModality>("text");
  const [form, setForm] = useState<CampaignGeneratePayload>({
    customer_id: "",
    brand_name: "Aether Audio",
    product_name: PRODUCT_PRESETS[0].product_name,
    product_description: PRODUCT_PRESETS[0].product_description,
    campaign_type: "Product promotion",
    target_audience: "Tech-savvy music & audio enthusiasts",
    campaign_objective: PRODUCT_PRESETS[0].campaign_objective,
    preferred_tone: "Premium",
    content_language: "English",
    async_image: false,
    save_campaign: true,
  });

  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<GenerationResponse | null>(null);
  const [copied, setCopied] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);

  useEffect(() => {
    customersApi
      .list({ page_size: 100 })
      .then((res) => {
        setCustomers(res.items);
        if (res.items.length > 0) {
          setForm((prev) => ({ ...prev, customer_id: prev.customer_id || res.items[0].customer_id }));
        }
      })
      .catch((err) => setError(extractApiError(err)));
  }, []);

  // Poll when async image job is still processing
  useEffect(() => {
    if (!result || result.status !== "processing") return;
    const timer = window.setInterval(async () => {
      try {
        const latest = await generationApi.getStatus(result.request_id);
        setResult(latest);
        if (latest.status !== "processing") {
          window.clearInterval(timer);
        }
      } catch {
        window.clearInterval(timer);
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [result]);

  const runGeneration = async (
    targetModality: GenerationModality,
    opts?: { bypassCache?: boolean; reuseCampaignId?: string }
  ) => {
    if (!form.customer_id) {
      setError("Please select a customer profile first.");
      return;
    }
    setGenerating(true);
    setError(null);
    setSavedNotice(false);
    try {
      const payload: CampaignGeneratePayload = {
        ...form,
        campaign_id: opts?.reuseCampaignId,
      };
      const res = await generationApi.generate(targetModality, payload, opts?.bypassCache ?? false);
      setResult(res);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setGenerating(false);
    }
  };

  const handleCopyText = async () => {
    if (!result?.text?.headline) return;
    const text = [
      result.text.headline,
      "",
      result.text.description || "",
      "",
      result.text.call_to_action || "",
      result.text.hashtags.map((h) => `#${h}`).join(" "),
    ].join("\n");
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleDownloadImage = () => {
    if (!result?.image?.image_url) return;
    const link = document.createElement("a");
    link.href = result.image.image_url;
    link.download = `${result.campaign_id}.png`;
    link.click();
  };

  const handleSaveCampaign = async () => {
    if (!result?.campaign_id) return;
    try {
      await campaignsApi.setSaved(result.campaign_id, true);
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 2000);
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  const selectedCustomer = customers.find((c) => c.customer_id === form.customer_id);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Campaign Generator</h1>
          <p className="mt-1 text-sm text-slate-400">
            Combine stored customer profiles, FAISS brand guidelines, Llama copy, and SDXL visuals.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {PRODUCT_PRESETS.map((preset) => (
            <button
              key={preset.product_name}
              type="button"
              onClick={() =>
                setForm((prev) => ({
                  ...prev,
                  brand_name: preset.brand_name,
                  product_name: preset.product_name,
                  product_description: preset.product_description,
                  campaign_objective: preset.campaign_objective,
                }))
              }
              className="rounded-lg border border-slate-800 bg-navy-900 px-3 py-1.5 text-xs text-slate-300 hover:border-electric-500/40 hover:text-white"
            >
              Preset: {preset.product_name.split(" ").slice(0, 3).join(" ")}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-5">
        {/* Form column */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runGeneration(modality);
          }}
          className="glass-card space-y-4 p-5 xl:col-span-2"
        >
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Customer Profile *</label>
            <select
              className="input-dark"
              value={form.customer_id}
              onChange={(e) => setForm({ ...form, customer_id: e.target.value })}
              required
            >
              {customers.map((c) => (
                <option key={c.customer_id} value={c.customer_id}>
                  {c.customer_id} · {c.display_name} ({c.budget_preference})
                </option>
              ))}
            </select>
            {selectedCustomer && (
              <p className="mt-1.5 text-[11px] text-slate-400">
                Interests: {selectedCustomer.interests.join(", ")} · Budget:{" "}
                <span className="text-electric-400">{selectedCustomer.budget_preference}</span>
              </p>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Brand Name *</label>
              <input
                className="input-dark"
                value={form.brand_name}
                onChange={(e) => setForm({ ...form, brand_name: e.target.value })}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Language</label>
              <input
                className="input-dark"
                value={form.content_language}
                onChange={(e) => setForm({ ...form, content_language: e.target.value })}
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Product Name *</label>
            <input
              className="input-dark"
              value={form.product_name}
              onChange={(e) => setForm({ ...form, product_name: e.target.value })}
              required
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Product Description *</label>
            <textarea
              rows={3}
              className="input-dark"
              value={form.product_description}
              onChange={(e) => setForm({ ...form, product_description: e.target.value })}
              required
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Campaign Type</label>
              <select
                className="input-dark"
                value={form.campaign_type}
                onChange={(e) => setForm({ ...form, campaign_type: e.target.value as CampaignType })}
              >
                {CAMPAIGN_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Preferred Tone</label>
              <select
                className="input-dark"
                value={form.preferred_tone}
                onChange={(e) => setForm({ ...form, preferred_tone: e.target.value as ToneOption })}
              >
                {TONE_OPTIONS.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Target Audience</label>
            <input
              className="input-dark"
              value={form.target_audience}
              onChange={(e) => setForm({ ...form, target_audience: e.target.value })}
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Campaign Objective *</label>
            <textarea
              rows={2}
              className="input-dark"
              value={form.campaign_objective}
              onChange={(e) => setForm({ ...form, campaign_objective: e.target.value })}
              required
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">Generation Modality</label>
            <div className="grid grid-cols-3 gap-2">
              {(
                [
                  { id: "text", label: "Text Only" },
                  { id: "image", label: "Image Only" },
                  { id: "multimodal", label: "Text + Image" },
                ] as const
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setModality(m.id)}
                  className={`rounded-xl border px-3 py-2 text-xs font-medium transition ${
                    modality === m.id
                      ? "border-electric-500 bg-electric-500/20 text-white"
                      : "border-slate-800 bg-navy-950 text-slate-400 hover:border-slate-700"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>

          {modality !== "text" && (
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={form.async_image}
                onChange={(e) => setForm({ ...form, async_image: e.target.checked })}
                className="rounded border-slate-700 bg-navy-950 accent-electric-500"
              />
              Run image generation asynchronously via background worker
            </label>
          )}

          <button type="submit" disabled={generating} className="btn-primary w-full">
            <Sparkles className="h-4 w-4" />
            {generating ? "Generating Campaign..." : "Generate Campaign"}
          </button>
        </form>

        {/* Results column */}
        <div className="space-y-5 xl:col-span-3">
          {!result ? (
            <div className="glass-card flex min-h-[480px] flex-col items-center justify-center p-8 text-center">
              <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-electric-500/20 to-violetaccent-500/20 text-electric-400 border border-electric-500/20">
                <Wand2 className="h-8 w-8" />
              </div>
              <h2 className="mt-4 text-lg font-semibold text-white">Ready to Personalize</h2>
              <p className="mt-2 max-w-md text-sm text-slate-400">
                Select a customer profile and product details, then click Generate Campaign to inspect
                RAG-grounded copy, personalization reasoning, and SDXL visuals.
              </p>
            </div>
          ) : (
            <div className="space-y-5">
              {/* Telemetry header */}
              <div className="glass-card p-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <StatusBadge status={result.status} />
                    <span className="font-mono text-xs text-slate-400">{result.request_id}</span>
                    {result.cache_hit && (
                      <span className="rounded-md bg-emerald-500/15 px-2 py-0.5 text-[11px] text-emerald-300">
                        Redis Cache Hit
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-slate-400">
                    Total:{" "}
                    <span className="font-semibold text-white">
                      {result.total_latency_ms.toFixed(0)} ms
                    </span>
                    {result.text_latency_ms != null && (
                      <> · Text: <span className="text-electric-400">{result.text_latency_ms.toFixed(0)} ms</span></>
                    )}
                    {result.image_latency_ms != null && (
                      <> · Image: <span className="text-violetaccent-400">{result.image_latency_ms.toFixed(0)} ms</span></>
                    )}
                    {" "}· RAG chunks: <span className="text-electric-400">{result.rag_chunks_used}</span>
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={generating}
                    onClick={() =>
                      runGeneration("text", {
                        bypassCache: true,
                        reuseCampaignId: result.campaign_id,
                      })
                    }
                    className="btn-secondary text-xs"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Regenerate Text
                  </button>
                  <button
                    type="button"
                    disabled={generating}
                    onClick={() =>
                      runGeneration("image", {
                        bypassCache: true,
                        reuseCampaignId: result.campaign_id,
                      })
                    }
                    className="btn-secondary text-xs"
                  >
                    <ImageIcon className="h-3.5 w-3.5" />
                    Regenerate Image
                  </button>
                  <button
                    type="button"
                    disabled={!result.text?.headline}
                    onClick={handleCopyText}
                    className="btn-secondary text-xs"
                  >
                    {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                    {copied ? "Copied" : "Copy Text"}
                  </button>
                  <button
                    type="button"
                    disabled={!result.image?.image_url}
                    onClick={handleDownloadImage}
                    className="btn-secondary text-xs"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download Image
                  </button>
                  <button type="button" onClick={handleSaveCampaign} className="btn-primary text-xs">
                    <Bookmark className="h-3.5 w-3.5" />
                    {savedNotice ? "Saved!" : "Save Campaign"}
                  </button>
                </div>
              </div>

              {/* Text result */}
              {result.text && (
                <div className="glass-card p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                    <div className="flex items-center gap-2">
                      <h3 className="text-sm font-semibold text-white">Personalized Copy</h3>
                      <StatusBadge status={result.text.status} />
                    </div>
                    <span className="text-xs text-slate-400">
                      Model:{" "}
                      <span className="text-electric-400">
                        {result.text.model_provider ? `${result.text.model_provider} / ` : ""}
                        {result.text.model_used || "N/A"}
                      </span>
                      {result.text.latency_ms != null && ` · ${result.text.latency_ms.toFixed(0)} ms`}
                    </span>
                  </div>

                  {result.text.error ? (
                    <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-xs text-rose-300">
                      {result.text.error}
                    </div>
                  ) : (
                    <>
                      <div>
                        <p className="text-[11px] uppercase tracking-wider text-slate-500">Headline</p>
                        <p className="mt-1 text-xl font-bold text-white">{result.text.headline}</p>
                      </div>
                      <div>
                        <p className="text-[11px] uppercase tracking-wider text-slate-500">
                          Marketing Description
                        </p>
                        <p className="mt-1 text-sm leading-relaxed text-slate-200">
                          {result.text.description}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-electric-500/20 bg-electric-500/10 px-4 py-3">
                        <div>
                          <p className="text-[11px] uppercase tracking-wider text-electric-300">
                            Call to Action
                          </p>
                          <p className="text-sm font-semibold text-white">
                            {result.text.call_to_action}
                          </p>
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {result.text.hashtags.map((tag) => (
                            <span
                              key={tag}
                              className="rounded-md bg-navy-900/90 px-2 py-0.5 text-xs text-violetaccent-400"
                            >
                              #{tag}
                            </span>
                          ))}
                        </div>
                      </div>
                      {result.text.reasoning_summary && (
                        <div className="rounded-xl border border-slate-800 bg-navy-950/80 p-3 text-xs text-slate-400">
                          <span className="font-semibold text-slate-200">Personalization Rationale: </span>
                          {result.text.reasoning_summary}
                        </div>
                      )}
                    </>
                  )}
                </div>
              )}

              {/* Image result */}
              {result.image && (
                <div className="glass-card p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                    <div className="flex items-center gap-2">
                      <h3 className="text-sm font-semibold text-white">Visual Asset</h3>
                      <StatusBadge status={result.image.status} />
                    </div>
                    <span className="text-xs text-slate-400">
                      Model:{" "}
                      <span className="text-violetaccent-400">
                        {result.image.model_provider ? `${result.image.model_provider} / ` : ""}
                        {result.image.model_used || "SDXL"}
                      </span>
                      {result.image.latency_ms != null && ` · ${result.image.latency_ms.toFixed(0)} ms`}
                    </span>
                  </div>

                  {result.image.image_url ? (
                    <div className="space-y-3">
                      <img
                        src={result.image.image_url}
                        alt={form.product_name}
                        className="max-h-96 w-full rounded-xl border border-slate-800 object-contain bg-navy-950"
                      />
                      {result.image.prompt_used && (
                        <p className="text-xs text-slate-400">
                          <span className="font-semibold text-slate-300">SDXL Prompt: </span>
                          {result.image.prompt_used}
                        </p>
                      )}
                    </div>
                  ) : result.image.status === "queued" || result.image.status === "processing" ? (
                    <div className="flex items-center gap-3 rounded-xl border border-electric-500/30 bg-electric-500/10 p-4 text-xs text-electric-300">
                      <RefreshCw className="h-4 w-4 animate-spin" />
                      Background worker is generating the SDXL image ({result.image.job_id || "queued"})...
                    </div>
                  ) : (
                    <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
                      <p className="font-semibold">Image generation unavailable</p>
                      <p className="mt-1 text-amber-300/90">
                        {result.image.error || "No SDXL / ComfyUI provider responded. Text output was preserved."}
                      </p>
                    </div>
                  )}
                </div>
              )}

              {result.brand_context_used.length > 0 && (
                <div className="glass-card p-4">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    RAG Brand Sources Grounded ({result.brand_context_used.length})
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {result.brand_context_used.map((src, i) => (
                      <span
                        key={i}
                        className="rounded-lg border border-slate-800 bg-navy-950 px-2.5 py-1 text-xs text-slate-300"
                      >
                        {src}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

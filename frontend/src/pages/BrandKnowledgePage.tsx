import { useEffect, useState } from "react";
import { BookOpen, FileText, Play, Search, Trash2, UploadCloud } from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { StatusBadge } from "../components/StatusBadge";
import { brandApi, extractApiError } from "../services/api";
import type { BrandChunkHit, BrandDocument } from "../types/api";

const CATEGORIES = [
  { value: "brand_guidelines", label: "Brand Guidelines" },
  { value: "brand_tone", label: "Brand Tone" },
  { value: "marketing_rules", label: "Marketing Rules" },
  { value: "product_descriptions", label: "Product Descriptions" },
  { value: "campaign_examples", label: "Campaign Examples" },
  { value: "company_slogans", label: "Company Slogans" },
  { value: "restricted_phrases", label: "Restricted Marketing Phrases" },
];

export function BrandKnowledgePage() {
  const [docs, setDocs] = useState<BrandDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Upload state
  const [file, setFile] = useState<File | null>(null);
  const [brandName, setBrandName] = useState("Aether Audio");
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("brand_guidelines");
  const [uploading, setUploading] = useState(false);

  // Search state
  const [searchQuery, setSearchQuery] = useState("");
  const [searchBrand, setSearchBrand] = useState("");
  const [searchHits, setSearchHits] = useState<BrandChunkHit[] | null>(null);
  const [searching, setSearching] = useState(false);

  const loadDocuments = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await brandApi.list({ page_size: 50 });
      setDocs(res.items);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDocuments();
  }, []);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a .pdf or .docx file to upload.");
      return;
    }
    setUploading(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("brand_name", brandName);
      if (title.trim()) fd.append("title", title.trim());
      fd.append("document_category", category);
      fd.append("auto_process", "true");
      await brandApi.upload(fd);
      setFile(null);
      setTitle("");
      await loadDocuments();
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setUploading(false);
    }
  };

  const handleReprocess = async (docId: string) => {
    setError(null);
    try {
      await brandApi.process(docId);
      await loadDocuments();
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  const handleDelete = async (docId: string) => {
    setError(null);
    try {
      await brandApi.remove(docId);
      await loadDocuments();
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setSearching(true);
    setError(null);
    try {
      const res = await brandApi.search({
        query: searchQuery.trim(),
        brand_name: searchBrand.trim() || undefined,
        top_k: 5,
      });
      setSearchHits(res.results);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-white">Brand Knowledge Base</h1>
        <p className="mt-1 text-sm text-slate-400">
          Upload PDF and DOCX brand guidelines, run FAISS vector ingestion, and verify semantic retrieval.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <form onSubmit={handleUpload} className="glass-card space-y-4 p-5 h-fit">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-electric-500/15 text-electric-400">
              <UploadCloud className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-white">Upload Brand Document</h2>
              <p className="text-xs text-slate-400">PDF or Word (.docx) up to 15 MB</p>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Brand Name *</label>
            <input
              className="input-dark"
              value={brandName}
              onChange={(e) => setBrandName(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Document Title</label>
            <input
              className="input-dark"
              placeholder="Optional display title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Document Category</label>
            <select
              className="input-dark"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              {CATEGORIES.map((cat) => (
                <option key={cat.value} value={cat.value}>
                  {cat.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Select File (.pdf / .docx) *</label>
            <input
              type="file"
              accept=".pdf,.docx"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="block w-full rounded-xl border border-dashed border-slate-700 bg-navy-950/70 p-3 text-xs text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-electric-600 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-white hover:file:bg-electric-500"
            />
          </div>
          <button type="submit" disabled={uploading} className="btn-primary w-full">
            <UploadCloud className="h-4 w-4" />
            {uploading ? "Uploading & Indexing..." : "Upload & Ingest Document"}
          </button>
        </form>

        <div className="space-y-6 lg:col-span-2">
          <div className="glass-card p-5">
            <h2 className="text-base font-semibold text-white">Search Indexed Brand Knowledge</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Query FAISS embeddings (all-MiniLM-L6-v2) filtered optionally by brand name.
            </p>
            <form onSubmit={handleSearch} className="mt-3 flex flex-wrap gap-2.5">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-500" />
                <input
                  className="input-dark pl-10"
                  placeholder="e.g. restricted marketing phrases or wireless headphones tone"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
              <input
                className="input-dark w-44"
                placeholder="Brand filter (optional)"
                value={searchBrand}
                onChange={(e) => setSearchBrand(e.target.value)}
              />
              <button type="submit" disabled={searching} className="btn-secondary">
                {searching ? "Searching..." : "Search FAISS"}
              </button>
            </form>

            {searchHits !== null && (
              <div className="mt-4 space-y-2.5">
                {searchHits.length === 0 ? (
                  <p className="text-xs text-slate-400">No matching brand chunks passed the similarity threshold.</p>
                ) : (
                  searchHits.map((hit) => (
                    <div
                      key={hit.chunk_id}
                      className="rounded-xl border border-slate-800 bg-navy-950/90 p-3.5 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-electric-400">
                          {hit.brand_name} · {hit.title}
                        </span>
                        <span className="rounded-md bg-violetaccent-500/15 px-2 py-0.5 font-mono text-[11px] text-violetaccent-400">
                          score: {hit.similarity_score.toFixed(3)}
                        </span>
                      </div>
                      <p className="mt-1.5 leading-relaxed text-slate-300">{hit.content}</p>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>

          <div className="glass-card p-5">
            <h2 className="mb-4 text-base font-semibold text-white">Uploaded Brand Documents</h2>
            {loading ? (
              <div className="space-y-3">
                {[...Array(3)].map((_, i) => (
                  <div key={i} className="h-20 animate-pulse rounded-xl bg-navy-850" />
                ))}
              </div>
            ) : docs.length === 0 ? (
              <EmptyState
                icon={BookOpen}
                title="Knowledge base is empty"
                description="Upload PDF or DOCX brand manuals to ground LLM copy and image prompts."
              />
            ) : (
              <div className="space-y-3">
                {docs.map((doc) => (
                  <div
                    key={doc.document_id}
                    className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-navy-950/75 p-4"
                  >
                    <div className="flex items-start gap-3">
                      <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-800 text-electric-400">
                        <FileText className="h-4 w-4" />
                      </div>
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-sm font-semibold text-white">{doc.title}</h3>
                          <StatusBadge status={doc.ingestion_status} />
                        </div>
                        <p className="mt-1 text-xs text-slate-400">
                          Brand: <span className="text-slate-200">{doc.brand_name}</span> ·{" "}
                          {doc.document_category.replace(/_/g, " ")} · {doc.file_type.toUpperCase()} ·{" "}
                          {doc.chunk_count} chunks · {(doc.file_size_bytes / 1024).toFixed(1)} KB
                        </p>
                        {doc.error_message && (
                          <p className="mt-1 text-xs text-rose-400">{doc.error_message}</p>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleReprocess(doc.document_id)}
                        className="btn-secondary px-3 py-1.5 text-xs"
                        title="Re-process document"
                      >
                        <Play className="h-3.5 w-3.5" />
                        Process
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDelete(doc.document_id)}
                        className="rounded-lg p-2 text-slate-400 hover:bg-rose-500/10 hover:text-rose-400"
                        title="Delete document"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

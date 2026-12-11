export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PurchaseItem {
  product: string;
  category?: string;
  price_tier?: string;
  purchased_at?: string;
}

export interface Customer {
  id: number;
  customer_id: string;
  display_name: string;
  age_group: string;
  interests: string[];
  preferred_categories: string[];
  budget_preference: "affordable" | "mid-range" | "premium" | "luxury";
  preferred_channel: string;
  behavior_notes?: string | null;
  browsing_history: string[];
  purchase_history: PurchaseItem[];
  engagement_score: number;
  created_at: string;
  updated_at: string;
}

export interface CustomerCreatePayload {
  customer_id?: string;
  display_name: string;
  age_group: string;
  interests: string[];
  preferred_categories: string[];
  budget_preference: "affordable" | "mid-range" | "premium" | "luxury";
  preferred_channel: string;
  behavior_notes?: string;
  browsing_history: string[];
  purchase_history: PurchaseItem[];
  engagement_score: number;
}

export interface BrandDocument {
  id: number;
  document_id: string;
  brand_name: string;
  title: string;
  filename: string;
  file_type: string;
  file_size_bytes: number;
  document_category: string;
  ingestion_status: "pending" | "processing" | "completed" | "failed";
  chunk_count: number;
  error_message?: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface BrandChunkHit {
  chunk_id: string;
  document_id: string;
  brand_name: string;
  document_category: string;
  title: string;
  similarity_score: number;
  content: string;
  metadata: Record<string, unknown>;
}

export interface BrandSearchResponse {
  query: string;
  brand_name?: string | null;
  faiss_available: boolean;
  total_hits: number;
  results: BrandChunkHit[];
}

export type CampaignType =
  | "Product promotion"
  | "New product launch"
  | "Seasonal marketing"
  | "Discount announcement"
  | "Customer retention"
  | "Brand awareness";

export type ToneOption = "Professional" | "Friendly" | "Premium" | "Exciting" | "Minimalist";
export type GenerationModality = "text" | "image" | "multimodal";

export interface CampaignGeneratePayload {
  customer_id: string;
  brand_name: string;
  product_name: string;
  product_description: string;
  campaign_type: CampaignType;
  target_audience: string;
  campaign_objective: string;
  preferred_tone: ToneOption;
  content_language: string;
  async_image: boolean;
  campaign_id?: string;
  save_campaign: boolean;
}

export interface TextModalityResult {
  status: string;
  headline?: string | null;
  description?: string | null;
  call_to_action?: string | null;
  hashtags: string[];
  reasoning_summary?: string | null;
  model_provider?: string | null;
  model_used?: string | null;
  latency_ms?: number | null;
  error?: string | null;
}

export interface ImageModalityResult {
  status: string;
  image_url?: string | null;
  prompt_used?: string | null;
  model_provider?: string | null;
  model_used?: string | null;
  width?: number | null;
  height?: number | null;
  latency_ms?: number | null;
  job_id?: string | null;
  error?: string | null;
}

export interface GenerationResponse {
  request_id: string;
  campaign_id: string;
  customer_id: string;
  modality: GenerationModality;
  status: string;
  text?: TextModalityResult | null;
  image?: ImageModalityResult | null;
  brand_context_used: string[];
  rag_chunks_used: number;
  cache_hit: boolean;
  api_latency_ms: number;
  text_latency_ms?: number | null;
  image_latency_ms?: number | null;
  total_latency_ms: number;
  created_at: string;
}

export interface CampaignSummary {
  id: number;
  campaign_id: string;
  customer_id_ref: string;
  customer_name_snapshot: string;
  brand_name: string;
  product_name: string;
  product_description: string;
  campaign_type: string;
  target_audience: string;
  campaign_objective: string;
  preferred_tone: string;
  content_language: string;
  modality: string;
  status: string;
  headline?: string | null;
  description?: string | null;
  call_to_action?: string | null;
  hashtags?: string[] | null;
  reasoning_summary?: string | null;
  image_url?: string | null;
  is_saved: boolean;
  total_latency_ms?: number | null;
  latest_request_id?: string | null;
  latest_text_model?: string | null;
  latest_image_model?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DailyCampaignMetric {
  date: string;
  total: number;
  completed: number;
  partial_success: number;
  failed: number;
}

export interface DashboardStats {
  total_customers: number;
  total_campaigns: number;
  successful_generations: number;
  partial_generations: number;
  failed_generations: number;
  average_generation_time_ms: number;
  text_generation_count: number;
  image_generation_count: number;
  total_brand_documents: number;
  recent_campaigns: Array<{
    campaign_id: string;
    customer_name: string;
    product_name: string;
    brand_name: string;
    modality: string;
    status: string;
    headline?: string | null;
    total_latency_ms?: number | null;
    created_at: string;
  }>;
  daily_analytics: DailyCampaignMetric[];
}

export interface SystemErrorEntry {
  id: number;
  request_id: string;
  customer_id?: string | null;
  generation_type?: string | null;
  selected_model?: string | null;
  event: string;
  status: string;
  error_details?: string | null;
  request_timestamp: string;
}

export interface MonitoringOverview {
  total_api_requests: number;
  successful_requests: number;
  failed_requests: number;
  partial_requests: number;
  average_api_latency_ms: number;
  average_text_latency_ms: number;
  average_image_latency_ms: number;
  active_jobs: number;
  queue_status: {
    redis: {
      enabled: boolean;
      available: boolean;
      mode: string;
      error?: string | null;
    };
    celery_queue_depth?: number | null;
    in_process_async_queue_depth: number;
  };
  model_availability: {
    llm: Record<string, unknown>;
    image_service: Record<string, unknown>;
    faiss: Record<string, unknown>;
  };
  recent_errors: SystemErrorEntry[];
}

export interface HealthResponse {
  status: string;
  timestamp: string;
  database: { available: boolean; dialect: string; error?: string | null };
  redis: { enabled: boolean; available: boolean; mode: string; error?: string | null };
  faiss: { available: boolean; total_vectors: number; total_chunks: number; error?: string | null };
  llm: { provider: string; available: boolean; primary_model: string; fallback_model?: string };
  image_service: { provider: string; available: boolean; model: string; dimensions?: string };
}

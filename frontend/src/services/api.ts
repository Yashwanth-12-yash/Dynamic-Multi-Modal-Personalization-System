import axios from "axios";
import type {
  BrandDocument,
  BrandSearchResponse,
  CampaignGeneratePayload,
  CampaignSummary,
  Customer,
  CustomerCreatePayload,
  DashboardStats,
  GenerationModality,
  GenerationResponse,
  HealthResponse,
  MonitoringOverview,
  PaginatedResponse,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export const apiClient = axios.create({
  baseURL: API_BASE,
  timeout: 60000,
});

export function setAdminToken(token: string | null) {
  if (token) {
    localStorage.setItem("dmps_admin_token", token);
    apiClient.defaults.headers.common.Authorization = `Bearer ${token}`;
  } else {
    localStorage.removeItem("dmps_admin_token");
    delete apiClient.defaults.headers.common.Authorization;
  }
}

const savedToken = localStorage.getItem("dmps_admin_token");
if (savedToken) {
  apiClient.defaults.headers.common.Authorization = `Bearer ${savedToken}`;
}

export function extractApiError(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as { error?: { message?: string }; detail?: string } | undefined;
    if (data?.error?.message) return data.error.message;
    if (data?.detail) return String(data.detail);
    return err.message;
  }
  return err instanceof Error ? err.message : "An unexpected error occurred.";
}

export const dashboardApi = {
  getStats: () => apiClient.get<DashboardStats>("/dashboard").then((r) => r.data),
  getHealth: () => apiClient.get<HealthResponse>("/health").then((r) => r.data),
  getMonitoring: () => apiClient.get<MonitoringOverview>("/metrics").then((r) => r.data),
};

export const customersApi = {
  list: (params?: { search?: string; budget?: string; page?: number; page_size?: number }) =>
    apiClient.get<PaginatedResponse<Customer>>("/users", { params }).then((r) => r.data),
  get: (userId: string) => apiClient.get<Customer>(`/users/${userId}`).then((r) => r.data),
  create: (payload: CustomerCreatePayload) =>
    apiClient.post<Customer>("/users/profile", payload).then((r) => r.data),
  update: (userId: string, payload: Partial<CustomerCreatePayload>) =>
    apiClient.put<Customer>(`/users/${userId}`, payload).then((r) => r.data),
  remove: (userId: string) => apiClient.delete(`/users/${userId}`),
};

export const brandApi = {
  list: (params?: { brand_name?: string; status?: string; search?: string; page?: number; page_size?: number }) =>
    apiClient.get<PaginatedResponse<BrandDocument>>("/brand/documents", { params }).then((r) => r.data),
  upload: (formData: FormData) =>
    apiClient
      .post<BrandDocument>("/brand/upload", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      })
      .then((r) => r.data),
  process: (documentId: string) =>
    apiClient.post<BrandDocument>(`/brand/documents/${documentId}/process`).then((r) => r.data),
  remove: (documentId: string) => apiClient.delete(`/brand/documents/${documentId}`),
  search: (params: { query: string; brand_name?: string; top_k?: number }) =>
    apiClient.get<BrandSearchResponse>("/brand/search", { params }).then((r) => r.data),
};

export const generationApi = {
  generate: (
    modality: GenerationModality,
    payload: CampaignGeneratePayload,
    bypassCache = false
  ) =>
    apiClient
      .post<GenerationResponse>(`/generate/${modality}`, payload, {
        params: modality === "text" || modality === "multimodal" ? { bypass_cache: bypassCache } : undefined,
      })
      .then((r) => r.data),
  getStatus: (requestId: string) =>
    apiClient.get<GenerationResponse>(`/generate/${requestId}`).then((r) => r.data),
};

export const campaignsApi = {
  list: (params?: {
    search?: string;
    status?: string;
    modality?: string;
    campaign_type?: string;
    page?: number;
    page_size?: number;
  }) => apiClient.get<PaginatedResponse<CampaignSummary>>("/campaigns", { params }).then((r) => r.data),
  get: (campaignId: string) =>
    apiClient.get<CampaignSummary>(`/campaigns/${campaignId}`).then((r) => r.data),
  setSaved: (campaignId: string, is_saved: boolean) =>
    apiClient.patch<CampaignSummary>(`/campaigns/${campaignId}`, { is_saved }).then((r) => r.data),
  regenerateImage: (campaignId: string, async_image = false) =>
    apiClient
      .post<GenerationResponse>(`/campaigns/${campaignId}/regenerate-image`, null, {
        params: { async_image },
      })
      .then((r) => r.data),
  remove: (campaignId: string) => apiClient.delete(`/campaigns/${campaignId}`),
};

export const adminApi = {
  login: (username: string, password: string) =>
    apiClient
      .post<{ access_token: string; username: string; role: string }>("/auth/login", { username, password })
      .then((r) => r.data),
  me: () => apiClient.get<{ sub: string; role: string }>("/auth/me").then((r) => r.data),
  logs: (limit = 30) => apiClient.get<Array<Record<string, unknown>>>("/admin/logs", { params: { limit } }).then((r) => r.data),
  resetCircuits: () => apiClient.post("/admin/circuits/reset").then((r) => r.data),
};

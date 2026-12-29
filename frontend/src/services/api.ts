import axios, { AxiosError } from "axios";
import type {
  BatchPredictionRequest,
  BatchPredictionResponse,
  DashboardStatsResponse,
  HealthResponse,
  ModelInfoResponse,
  PaginatedAlertsResponse,
  PaginatedTransactionsResponse,
  PredictionResponse,
  TransactionRecord,
  TransactionRequest,
} from "@/types/api";

export const DEFAULT_API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

const API_URL_STORAGE_KEY = "paysentinel_api_base_url";

export function getStoredApiBaseUrl(): string {
  try {
    return localStorage.getItem(API_URL_STORAGE_KEY) || DEFAULT_API_BASE_URL;
  } catch {
    return DEFAULT_API_BASE_URL;
  }
}

export function setStoredApiBaseUrl(url: string): void {
  try {
    localStorage.setItem(API_URL_STORAGE_KEY, url.trim().replace(/\/+$/, ""));
  } catch {
    // Ignore storage errors in restricted environments
  }
}

export const apiClient = axios.create({
  baseURL: getStoredApiBaseUrl(),
  timeout: 15000,
  headers: {
    "Content-Type": "application/json",
  },
});

apiClient.interceptors.request.use((config) => {
  config.baseURL = getStoredApiBaseUrl();
  return config;
});

export function extractApiError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<{
      message?: string;
      detail?: string | Array<{ msg?: string; loc?: string[] }>;
      details?: Array<{ msg?: string; loc?: string[] }>;
    }>;
    if (!axiosErr.response) {
      return `Unable to reach backend at ${getStoredApiBaseUrl()}. Ensure FastAPI is running.`;
    }
    const data = axiosErr.response.data;
    if (data?.details?.length) {
      return data.details
        .map((d) => `${d.loc?.slice(1).join(".") || "input"}: ${d.msg}`)
        .join(" | ");
    }
    if (Array.isArray(data?.detail) && data.detail.length) {
      return data.detail
        .map((d) => `${d.loc?.slice(1).join(".") || "input"}: ${d.msg}`)
        .join(" | ");
    }
    if (typeof data?.detail === "string") return data.detail;
    if (data?.message) return data.message;
    return `API error (${axiosErr.response.status})`;
  }
  if (error instanceof Error) return error.message;
  return "An unexpected error occurred.";
}

export const paysentinelApi = {
  async getHealth(): Promise<HealthResponse> {
    const { data } = await apiClient.get<HealthResponse>("/health");
    return data;
  },

  async getModelInfo(): Promise<ModelInfoResponse> {
    const { data } = await apiClient.get<ModelInfoResponse>("/api/v1/model/info");
    return data;
  },

  async predict(
    payload: TransactionRequest,
    includeExplanation = false
  ): Promise<PredictionResponse> {
    const { data } = await apiClient.post<PredictionResponse>(
      "/api/v1/predict",
      payload,
      { params: { include_explanation: includeExplanation } }
    );
    return data;
  },

  async predictBatch(
    payload: BatchPredictionRequest
  ): Promise<BatchPredictionResponse> {
    const { data } = await apiClient.post<BatchPredictionResponse>(
      "/api/v1/predict/batch",
      payload
    );
    return data;
  },

  async getTransactions(params: {
    page?: number;
    page_size?: number;
    transaction_type?: string;
    classification?: string;
    start_date?: string;
    end_date?: string;
  }): Promise<PaginatedTransactionsResponse> {
    const { data } = await apiClient.get<PaginatedTransactionsResponse>(
      "/api/v1/transactions",
      { params }
    );
    return data;
  },

  async getTransactionById(id: number): Promise<TransactionRecord> {
    const { data } = await apiClient.get<TransactionRecord>(
      `/api/v1/transactions/${id}`
    );
    return data;
  },

  async getAlerts(params: {
    page?: number;
    page_size?: number;
    alert_status?: string;
  }): Promise<PaginatedAlertsResponse> {
    const { data } = await apiClient.get<PaginatedAlertsResponse>(
      "/api/v1/alerts",
      { params }
    );
    return data;
  },

  async getDashboardStats(): Promise<DashboardStatsResponse> {
    const { data } = await apiClient.get<DashboardStatsResponse>(
      "/api/v1/dashboard/stats"
    );
    return data;
  },
};

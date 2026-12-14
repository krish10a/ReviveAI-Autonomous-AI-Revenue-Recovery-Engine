import { apiRequest } from "./client";
import type {
  BatchSimulationResponse,
  CaseDetailResponse,
  CaseSearchResponse,
} from "./types";

export interface CaseSearchParams {
  page?: number;
  limit?: number;
  search?: string;
  status?: string;
  failure_reason?: string;
  sort_by?: "created_at" | "amount";
  sort_dir?: "asc" | "desc";
}

export const casesApi = {
  search: (params: CaseSearchParams = {}, signal?: AbortSignal) => {
    const sp = new URLSearchParams();
    if (params.page) sp.set("page", String(params.page));
    if (params.limit) sp.set("limit", String(params.limit));
    if (params.search) sp.set("search", params.search);
    if (params.status && params.status !== "all") sp.set("status", params.status);
    if (params.failure_reason && params.failure_reason !== "all") {
      sp.set("failure_reason", params.failure_reason);
    }
    if (params.sort_by) sp.set("sort_by", params.sort_by);
    if (params.sort_dir) sp.set("sort_dir", params.sort_dir);
    return apiRequest<CaseSearchResponse>(`/recovery/cases/search?${sp.toString()}`, { signal });
  },

  getDetail: (caseId: number, signal?: AbortSignal) =>
    apiRequest<CaseDetailResponse>(`/recovery/case/${caseId}/detail`, { signal }),

  evaluate: (caseId: number, signal?: AbortSignal) =>
    apiRequest<CaseDetailResponse>(`/recovery/case/${caseId}/evaluate`, {
      method: "POST",
      signal,
    }),

  execute: (caseId: number, signal?: AbortSignal) =>
    apiRequest<CaseDetailResponse>(`/recovery/case/${caseId}/execute`, {
      method: "POST",
      signal,
    }),

  escalate: (caseId: number, signal?: AbortSignal) =>
    apiRequest<CaseDetailResponse>(`/recovery/case/${caseId}/escalate`, {
      method: "POST",
      signal,
    }),

  stop: (caseId: number, signal?: AbortSignal) =>
    apiRequest<CaseDetailResponse>(`/recovery/case/${caseId}/stop`, {
      method: "POST",
      signal,
    }),

  runBatchSimulation: (totalCases = 12, signal?: AbortSignal) =>
    apiRequest<BatchSimulationResponse>("/simulate/batch", {
      method: "POST",
      body: JSON.stringify({ total_cases: totalCases }),
      signal,
    }),
};

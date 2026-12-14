import { apiRequest } from "./client";
import type {
  DashboardFeedResponse,
  ExperimentRequest,
  ExperimentResponse,
  OverviewAnalytics,
} from "./types";

export const analyticsApi = {
  getOverview: (signal?: AbortSignal) =>
    apiRequest<OverviewAnalytics>("/analytics/overview", { signal }),

  getDashboardFeed: (rangeDays: number | null = null, signal?: AbortSignal) => {
    const qs = rangeDays ? `?range_days=${rangeDays}` : "";
    return apiRequest<DashboardFeedResponse>(`/analytics/dashboard-feed${qs}`, { signal });
  },

  runExperiment: (payload: ExperimentRequest, signal?: AbortSignal) =>
    apiRequest<ExperimentResponse>("/analytics/experiment", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    }),
};

"use client";

import { useCallback, useEffect, useState } from "react";
import { analyticsApi } from "@/lib/api/analytics";
import { casesApi } from "@/lib/api/cases";
import { healthApi } from "@/lib/api/health";
import { ApiError } from "@/lib/api/client";
import type {
  DashboardFeedResponse,
  OverviewAnalytics,
  SystemHealthResponse,
} from "@/lib/api/types";

export function useOverview(rangeDays: number | null = null) {
  const [overview, setOverview] = useState<OverviewAnalytics | null>(null);
  const [feed, setFeed] = useState<DashboardFeedResponse | null>(null);
  const [health, setHealth] = useState<SystemHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [simulating, setSimulating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const reload = useCallback(() => {
    setLoading(true);
    setError(null);
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      analyticsApi.getOverview(controller.signal),
      analyticsApi.getDashboardFeed(rangeDays, controller.signal),
      healthApi.getSystem(controller.signal),
    ])
      .then(([ov, fd, hl]) => {
        setOverview(ov);
        setFeed(fd);
        setHealth(hl);
        setError(null);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(err instanceof ApiError ? err.detail : "Failed to load overview metrics.");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [rangeDays, refreshTick]);

  const runSimulation = useCallback(
    async (totalCases = 12) => {
      setSimulating(true);
      try {
        const res = await casesApi.runBatchSimulation(totalCases);
        reload();
        return res;
      } finally {
        setSimulating(false);
      }
    },
    [reload]
  );

  return { overview, feed, health, loading, simulating, error, reload, runSimulation };
}

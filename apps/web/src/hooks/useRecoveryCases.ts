"use client";

import { useCallback, useEffect, useState } from "react";
import { casesApi, type CaseSearchParams } from "@/lib/api/cases";
import { ApiError } from "@/lib/api/client";
import type { CaseSearchResponse } from "@/lib/api/types";

export function useRecoveryCases(initialParams: CaseSearchParams = {}) {
  const [params, setParams] = useState<CaseSearchParams>({
    page: 1,
    limit: 12,
    sort_by: "created_at",
    sort_dir: "desc",
    ...initialParams,
  });
  const [data, setData] = useState<CaseSearchResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const reload = useCallback(() => {
    setLoading(true);
    setError(null);
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    casesApi
      .search(params, controller.signal)
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(err instanceof ApiError ? err.detail : "Failed to load recovery cases.");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [params, refreshTick]);

  const updateParams = useCallback((patch: Partial<CaseSearchParams>) => {
    setLoading(true);
    setError(null);
    setParams((prev) => ({
      ...prev,
      ...patch,
      page: patch.page !== undefined ? patch.page : 1,
    }));
  }, []);

  return { params, updateParams, data, loading, error, reload };
}

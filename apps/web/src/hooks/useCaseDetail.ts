"use client";

import { useCallback, useEffect, useState } from "react";
import { casesApi } from "@/lib/api/cases";
import { ApiError } from "@/lib/api/client";
import type { CaseDetailResponse } from "@/lib/api/types";

export function useCaseDetail(caseId: number) {
  const [detail, setDetail] = useState<CaseDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [mutating, setMutating] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const reload = useCallback(() => {
    setLoading(true);
    setError(null);
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    if (Number.isNaN(caseId) || caseId <= 0) {
      return;
    }
    const controller = new AbortController();
    casesApi
      .getDetail(caseId, controller.signal)
      .then((res) => {
        setDetail(res);
        setError(null);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(err instanceof ApiError ? err.detail : "Failed to load case details.");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [caseId, refreshTick]);

  const runAction = useCallback(
    async (action: "evaluate" | "execute" | "escalate" | "stop") => {
      setMutating(action);
      try {
        const updated = await casesApi[action](caseId);
        setDetail(updated);
        return updated;
      } finally {
        setMutating(null);
      }
    },
    [caseId]
  );

  const isInvalidId = Number.isNaN(caseId) || caseId <= 0;
  return {
    detail,
    loading: isInvalidId ? false : loading,
    mutating,
    error: isInvalidId ? "Invalid recovery case ID." : error,
    reload,
    runAction,
  };
}

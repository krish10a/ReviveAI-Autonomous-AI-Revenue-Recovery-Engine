"use client";

import { useCallback, useState } from "react";
import { analyticsApi } from "@/lib/api/analytics";
import { ApiError } from "@/lib/api/client";
import type { ExperimentRequest, ExperimentResponse } from "@/lib/api/types";

export function useExperiment() {
  const [result, setResult] = useState<ExperimentResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(async (payload: ExperimentRequest) => {
    setLoading(true);
    setError(null);
    try {
      const res = await analyticsApi.runExperiment(payload);
      setResult(res);
      return res;
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : "Experiment failed.";
      setError(msg);
      throw err;
    } finally {
      setLoading(false);
    }
  }, []);

  const reset = useCallback(() => {
    setResult(null);
    setError(null);
  }, []);

  return { result, loading, error, run, reset };
}

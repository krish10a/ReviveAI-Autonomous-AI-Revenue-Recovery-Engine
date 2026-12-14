"use client";

import { useCallback, useState } from "react";
import { policyApi } from "@/lib/api/policy";
import { ApiError } from "@/lib/api/client";
import type { PolicyLabSimulateRequest, PolicyLabSimulateResponse } from "@/lib/api/types";

export function usePolicyLab() {
  const [result, setResult] = useState<PolicyLabSimulateResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const evaluate = useCallback(async (payload: PolicyLabSimulateRequest) => {
    setLoading(true);
    setError(null);
    try {
      const res = await policyApi.simulate(payload);
      setResult(res);
      return res;
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : "Policy evaluation failed.";
      setError(msg);
      throw err;
    } finally {
      setLoading(false);
    }
  }, []);

  return { result, loading, error, evaluate };
}

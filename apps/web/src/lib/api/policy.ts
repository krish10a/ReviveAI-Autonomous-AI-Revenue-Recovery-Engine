import { apiRequest } from "./client";
import type { PolicyLabSimulateRequest, PolicyLabSimulateResponse } from "./types";

export const policyApi = {
  simulate: (payload: PolicyLabSimulateRequest, signal?: AbortSignal) =>
    apiRequest<PolicyLabSimulateResponse>("/recovery/policy-lab/simulate", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    }),
};

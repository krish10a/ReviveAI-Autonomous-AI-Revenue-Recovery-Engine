import { apiRequest } from "./client";
import type { SystemHealthResponse } from "./types";

export const healthApi = {
  getSystem: (signal?: AbortSignal) =>
    apiRequest<SystemHealthResponse>("/health/system", { signal }),
};

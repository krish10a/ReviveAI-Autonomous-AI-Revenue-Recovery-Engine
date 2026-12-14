/**
 * Centralized typed API client with AbortController cancellation & structured error handling.
 * Uses Next.js `/api/*` rewrite proxy to FastAPI backend.
 */

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "/api";

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { signal?: AbortSignal } = {}
): Promise<T> {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let res: Response;
  try {
    res = await fetch(url, {
      ...options,
      headers,
      cache: "no-store",
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiError(0, "Unable to reach ReviveAI backend. Verify FastAPI server is running.");
  }

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const json = await res.json();
      if (typeof json?.detail === "string") detail = json.detail;
      else if (typeof json?.message === "string") detail = json.message;
    } catch {
      // ignore non-json error bodies
    }
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as T;
}

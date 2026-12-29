import "server-only";

/*
  The single place that talks to the FastAPI backend.
  Server-side only: the browser never calls the backend directly and never sees the token.
  (Browser -> Next.js server -> FastAPI. This is called a "backend for frontend".)
*/

// No NEXT_PUBLIC_ prefix, so this value never reaches the browser.
const API_BASE_URL = process.env.API_BASE_URL ?? "http://localhost:8000";
const API_V1 = `${API_BASE_URL}/api/v1`;

/** A failed backend call. status 0 = the backend could not be reached at all. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: string,
  ) {
    super(`API ${status}: ${detail}`);
  }
}

interface ApiOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  token?: string;
  json?: unknown;
  form?: Record<string, string>; // sent as application/x-www-form-urlencoded (OAuth2 login)
  multipart?: FormData; // a file to send
  timeoutMs?: number; // default 8 s; longer for calls that wait for the AI (reading a tender text)
}

/** Call a /api/v1 endpoint and return its JSON, or throw ApiError. */
export async function apiFetch<T>(path: string, { method = "GET", token, json, form, multipart, timeoutMs = 8000 }: ApiOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;

  let body: BodyInit | undefined;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (form) {
    body = new URLSearchParams(form);
  } else if (multipart) {
    body = multipart; // fetch adds the Content-Type with its boundary
  }

  let res: Response;
  try {
    res = await fetch(`${API_V1}${path}`, {
      method,
      headers,
      body,
      cache: "no-store", // user-specific data: never cache
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch {
    throw new ApiError(0, "Backend not reachable");
  }

  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      /* body was not JSON */
    }
    throw new ApiError(res.status, detail);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

/**
 * Low-level call that returns the raw Response (for file uploads and downloads, where the
 * body is not JSON). The caller checks res.ok. Throws ApiError(0) if unreachable.
 */
export async function apiRaw(path: string, init: RequestInit & { token?: string }): Promise<Response> {
  const { token, headers, ...rest } = init;
  try {
    return await fetch(`${API_V1}${path}`, {
      ...rest,
      headers: { ...(headers as Record<string, string>), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "Backend not reachable");
  }
}

export type BackendHealth = "online" | "offline";

/** Ask the backend's readiness endpoint (backend step 1) whether everything is up. */
export async function getBackendHealth(): Promise<BackendHealth> {
  try {
    const res = await fetch(`${API_BASE_URL}/health/ready`, {
      cache: "no-store",
      signal: AbortSignal.timeout(1500),
    });
    return res.ok ? "online" : "offline";
  } catch {
    return "offline";
  }
}

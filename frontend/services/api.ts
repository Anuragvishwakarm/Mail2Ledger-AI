import type { ApiErrorBody } from "@/types/api";

/**
 * Thin fetch wrapper for the Django API.
 *
 * - Sends cookies (same origin, proxied by Next.js), never reads tokens.
 * - Adds the X-CSRFToken header to every unsafe request.
 * - On a 401, tries one silent session refresh, then retries once.
 */

const API_BASE = "/api/v1";
const SAFE_METHODS = ["GET", "HEAD", "OPTIONS"];
const NO_REFRESH_PATHS = ["/auth/login/", "/auth/register/", "/auth/token/refresh/", "/auth/logout/"];

export class ApiError extends Error {
  status: number;
  code: string;
  details: ApiErrorBody["error"]["details"];

  constructor(status: number, body?: Partial<ApiErrorBody>) {
    super(body?.error?.message ?? "Something went wrong. Please try again.");
    this.name = "ApiError";
    this.status = status;
    this.code = body?.error?.code ?? "unknown_error";
    this.details = body?.error?.details ?? {};
  }

  /** First message for a given form field, if the backend reported one. */
  fieldError(field: string): string | undefined {
    const value = this.details[field];
    if (Array.isArray(value)) return value[0];
    return typeof value === "string" ? value : undefined;
  }
}

export function readCookie(name: string): string | undefined {
  if (typeof document === "undefined") return undefined;
  const match = document.cookie.split("; ").find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=")[1]) : undefined;
}

async function ensureCsrfToken(): Promise<string> {
  let token = readCookie("csrftoken");
  if (!token) {
    await fetch(`${API_BASE}/auth/csrf/`, { credentials: "same-origin" });
    token = readCookie("csrftoken");
  }
  return token ?? "";
}

let refreshInFlight: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
  // Share one refresh between parallel requests (refresh tokens rotate).
  refreshInFlight ??= (async () => {
    try {
      const res = await fetch(`${API_BASE}/auth/token/refresh/`, {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": await ensureCsrfToken() },
      });
      return res.ok;
    } catch {
      return false;
    } finally {
      setTimeout(() => (refreshInFlight = null), 0);
    }
  })();
  return refreshInFlight;
}

export interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}, retried = false): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (!SAFE_METHODS.includes(method)) headers["X-CSRFToken"] = await ensureCsrfToken();

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
  });

  if (res.status === 401 && !retried && !NO_REFRESH_PATHS.includes(path)) {
    if (await refreshSession()) return apiFetch<T>(path, options, true);
  }

  if (!res.ok) {
    let body: Partial<ApiErrorBody> | undefined;
    try {
      body = await res.json();
    } catch {
      body = undefined;
    }
    throw new ApiError(res.status, body);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** Fetch a binary file from the API (with the same silent session refresh as apiFetch). */
export async function apiBlob(path: string, retried = false): Promise<{ blob: Blob; filename?: string }> {
  const res = await fetch(`${API_BASE}${path}`, { credentials: "same-origin" });
  if (res.status === 401 && !retried && (await refreshSession())) return apiBlob(path, true);
  if (!res.ok) {
    let body: Partial<ApiErrorBody> | undefined;
    try {
      body = await res.json();
    } catch {
      body = undefined;
    }
    throw new ApiError(res.status, body);
  }
  const match = (res.headers.get("Content-Disposition") ?? "").match(/filename="([^"]+)"/);
  return { blob: await res.blob(), filename: match?.[1] };
}

/** Download a file from the API and save it in the browser. */
export async function apiDownload(path: string, fallbackName: string): Promise<void> {
  const { blob, filename } = await apiBlob(path);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename ?? fallbackName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

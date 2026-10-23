import { apiUrl } from "./client";

/** A failed API call, with the server's error code when there is one. */
export class ApiError extends Error {
  readonly status: number; // 0 = network failure / no response
  readonly code: string;
  readonly details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const NETWORK_MESSAGE = "The Mystery Engine API could not be reached. Check that the backend server is running.";

interface ErrorBody {
  error?: { code?: string; message?: string; details?: unknown };
}

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

/**
 * Session plumbing. The session id itself is an HttpOnly cookie that this
 * code never sees. The CSRF token is kept in memory only (never in storage)
 * and sent on every state-changing request.
 */
let csrfToken: string | null = null;
let onUnauthorized: (() => void) | null = null;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

/** Called when the server says the session is gone (401 not_authenticated). */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler;
}

/** JSON request helper. Throws ApiError for network errors and non-2xx responses. */
export async function requestJson<T>(
  path: string,
  options: {
    method?: Method;
    body?: unknown;
    signal?: AbortSignal;
    headers?: Record<string, string>;
    keepalive?: boolean;
  } = {},
): Promise<T> {
  const method = options.method ?? "GET";
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      method,
      // Send the session cookie, also when the API is on another origin.
      credentials: "include",
      headers: {
        Accept: "application/json",
        ...(options.body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(method !== "GET" && csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
        ...options.headers,
      },
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: options.signal,
      ...(options.keepalive ? { keepalive: true } : {}),
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError(0, "network_error", NETWORK_MESSAGE);
  }

  if (response.status === 204) return undefined as T;
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const err = (payload as ErrorBody | null)?.error;
    if (response.status === 401 && err?.code === "not_authenticated") onUnauthorized?.();
    throw new ApiError(
      response.status,
      err?.code ?? "http_error",
      err?.message ?? `The server responded with an error (HTTP ${response.status}).`,
      err?.details,
    );
  }
  if (payload === null) {
    throw new ApiError(response.status, "invalid_response", "The server sent an unexpected response.");
  }
  return payload as T;
}

/** Field name -> message, from a validation_error (or similar) response. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || !Array.isArray(error.details)) return {};
  const out: Record<string, string> = {};
  for (const d of error.details as { loc?: unknown[]; msg?: string }[]) {
    const field = Array.isArray(d?.loc) ? d.loc[d.loc.length - 1] : undefined;
    if (typeof field === "string" && typeof d.msg === "string" && !out[field]) out[field] = d.msg.replace(/^Value error, /, "");
  }
  return out;
}

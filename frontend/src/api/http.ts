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

/** JSON request helper. Throws ApiError for network errors and non-2xx responses. */
export async function requestJson<T>(
  path: string,
  options: {
    method?: "GET" | "POST" | "PUT" | "DELETE";
    body?: unknown;
    signal?: AbortSignal;
    headers?: Record<string, string>;
  } = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      method: options.method ?? "GET",
      headers: {
        Accept: "application/json",
        ...(options.body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: options.signal,
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError(0, "network_error", NETWORK_MESSAGE);
  }

  if (response.status === 204) return undefined as T;
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const err = (payload as ErrorBody | null)?.error;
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

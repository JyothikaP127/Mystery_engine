import { vi } from "vitest";

export interface RecordedRequest {
  method: string;
  url: string;
  body: unknown;
  headers: Record<string, string>;
}

type Handler = (request: RecordedRequest) => Response | Promise<Response> | Error;

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

export function apiError(status: number, code: string, message: string, details?: unknown): Response {
  return json({ error: { code, message, ...(details !== undefined ? { details } : {}) } }, status);
}

/**
 * Route fetch calls by "METHOD path" (query string included). Each route has
 * a queue of handlers; the last one repeats. Unrouted calls fail the test.
 */
export function mockApi(routes: Record<string, Handler | Handler[]>) {
  const queues = new Map(Object.entries(routes).map(([k, v]) => [k, Array.isArray(v) ? [...v] : [v]]));
  const requests: RecordedRequest[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = init?.method ?? "GET";
    const request = {
      method,
      url,
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
      headers: { ...(init?.headers as Record<string, string> | undefined) },
    };
    requests.push(request);
    const queue = queues.get(`${method} ${url}`);
    if (!queue || queue.length === 0) throw new Error(`Unexpected request: ${method} ${url}`);
    const handler = queue.length > 1 ? queue.shift()! : queue[0]!;
    const result = await handler(request);
    if (result instanceof Error) throw result;
    return result;
  });
  vi.stubGlobal("fetch", fetchMock);
  return { requests, fetchMock };
}

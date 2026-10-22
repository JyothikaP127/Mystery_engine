import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { vi } from "vitest";

import type { HealthReport } from "../api/health";
import { routes } from "../app/routes";

export function renderApp(path = "/") {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  return render(<RouterProvider router={router} />);
}

export function healthReport(overrides: Partial<HealthReport> = {}): HealthReport {
  return {
    status: "ok",
    app: { name: "Mystery Engine", version: "0.1.0", environment: "development" },
    database: { status: "ok", latency_ms: 2.4, migration_revision: "0001", detail: null },
    checked_at: "2026-10-22T12:00:00Z",
    ...overrides,
  };
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** Replace global fetch with a mock; returns it for assertions. */
export function mockFetch(...responses: Array<Response | Error | Promise<Response>>) {
  const fn = vi.fn<typeof fetch>();
  for (const r of responses) {
    if (r instanceof Error) fn.mockRejectedValueOnce(r);
    else fn.mockImplementationOnce(() => Promise.resolve(r));
  }
  vi.stubGlobal("fetch", fn);
  return fn;
}

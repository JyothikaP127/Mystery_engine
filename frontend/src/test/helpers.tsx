import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { vi } from "vitest";

import type { SessionState, User } from "../api/auth";
import type { HealthReport } from "../api/health";
import { routes } from "../app/routes";
import { ANONYMOUS, AuthProvider } from "../features/auth/AuthProvider";
import { FeaturesProvider } from "../features/flags/FeaturesProvider";

export const TEST_USER: User = {
  id: "8d2f6a4e-1111-4222-8333-944455556666",
  email: "ada@example.test",
  display_name: "Ada",
  created_at: "2026-10-24T09:00:00Z",
};
export const CSRF = "c".repeat(64);

export function signedIn(user: User = TEST_USER): SessionState {
  return { authenticated: true, user, csrf_token: CSRF, expires_at: "2026-11-07T09:00:00Z" };
}

/**
 * Render the app at `path`. The session defaults to anonymous without a
 * network call; pass `session: signedIn()` for a signed-in user, or
 * `session: "fetch"` to exercise the real GET /api/auth/session check.
 * The Lab defaults to switched on for everyone (as in development), also
 * without a network call; pass `features: { lab: false }`, `{ lab: true,
 * labRequiresAccount: true }` (production), or `"fetch"` to read GET /api/health.
 */
export function renderApp(
  path = "/",
  options: { session?: SessionState | "fetch"; features?: { lab: boolean; labRequiresAccount?: boolean } | "fetch" } = {},
) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const session = options.session ?? ANONYMOUS;
  const features = options.features ?? { lab: true, labRequiresAccount: false };
  return {
    router,
    ...render(
      <FeaturesProvider initial={features === "fetch" ? undefined : features}>
        <AuthProvider initial={session === "fetch" ? undefined : session}>
          <RouterProvider router={router} />
        </AuthProvider>
      </FeaturesProvider>,
    ),
  };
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

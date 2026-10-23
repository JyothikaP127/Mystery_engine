/**
 * End-to-end tests: real browser, real API, real (disposable) PostgreSQL.
 *
 * `npm run e2e` builds the frontend, then e2e/global-setup.ts starts
 * backend/scripts/e2e_server.py, which empties the *_test database and runs
 * the production start path (migrate, seed, serve) in production mode with
 * the built frontend on the same origin. Never run it at the same time as the
 * backend pytest suite: both use the test database.
 *
 * Locally it drives the installed Google Chrome (no browser download). In CI
 * (CI=true) it uses Playwright's Chromium (`npx playwright install chromium`).
 */
import { defineConfig } from "@playwright/test";

const PORT = Number(process.env.E2E_PORT ?? 8123);

export default defineConfig({
  testDir: "./e2e",
  // One server and one database: run journeys one at a time, so they never race each other.
  workers: 1,
  fullyParallel: false,
  retries: 0, // a failure is a failure; flakiness must be fixed, not retried away
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    trace: "retain-on-failure",
    ...(process.env.CI ? {} : { channel: "chrome" }),
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 900 } } },
    { name: "phone", use: { viewport: { width: 375, height: 812 }, hasTouch: true } },
  ],
  // Starts backend/scripts/e2e_server.py and stops its whole process tree afterwards.
  globalSetup: "./e2e/global-setup.ts",
});

/**
 * Navigation, loading and error states, and layout at the configured width
 * (each test runs in the "desktop" 1280 px and "phone" 375 px projects).
 */
import { expect, test } from "@playwright/test";

import { expectNoSidewaysScroll, register } from "./helpers";

const PUBLIC = ["/", "/status", "/arena", "/arena/garden-party", "/cases", "/cases/wexcombe-sapphire", "/lab", "/signin", "/register"];
const PRIVATE = ["/account", "/account/settings", "/arena/garden-party", "/cases/wexcombe-sapphire", "/lab"];

test("every page fits the screen, signed out and signed in", async ({ page }) => {
  for (const path of PUBLIC) {
    await page.goto(path);
    await expect(page.getByRole("main")).not.toContainText("Loading", { timeout: 15_000 });
    await expectNoSidewaysScroll(page, `${path} (signed out)`);
  }
  await register(page, "layout");
  for (const path of PRIVATE) {
    await page.goto(path);
    await expect(page.getByRole("main")).not.toContainText(/Loading|Checking your account/, { timeout: 15_000 });
    await expectNoSidewaysScroll(page, `${path} (signed in)`);
  }
});

test("the home page features real content at phone, tablet, and desktop widths", async ({ page }) => {
  for (const width of [375, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    for (const name of ["Featured puzzles", "Featured cases"]) {
      const cards = page.getByRole("region", { name }).getByRole("article");
      await expect(cards).toHaveCount(3);
      const tops = await cards.evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
      // One column on phones, two on tablets ("sm"), three on desktops ("lg").
      expect(tops.filter((t) => t === tops[0]).length, `${name} at ${width}px`).toBe(width >= 1024 ? 3 : width >= 640 ? 2 : 1);
    }
    await expectNoSidewaysScroll(page, `/ at ${width}px`);
  }
  await page.getByRole("region", { name: "Featured cases" }).getByRole("link", { name: /^Open / }).first().click();
  await expect(page).toHaveURL(/\/cases\/[a-z0-9-]+$/);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});

test("navigation works by keyboard and reflects the session", async ({ page }) => {
  await page.goto("/");
  const main = page.getByRole("navigation", { name: "Main" });
  for (const name of ["Home", "Arena", "Cases", "Lab"]) await expect(main.getByRole("link", { name })).toBeVisible();
  await main.getByRole("link", { name: "Arena" }).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/arena$/);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const account = page.getByRole("navigation", { name: "Account" });
  await account.getByRole("link", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/signin\?next=%2Farena$/);
});

test("errors are explained, not blank", async ({ page }) => {
  await page.goto("/arena/no-such-puzzle");
  await expect(page.getByRole("alert")).toContainText("No published puzzle has that name.");
  await page.goto("/cases/no-such-case");
  await expect(page.getByRole("alert")).toContainText("No published case has that name.");
  await page.goto("/somewhere/else");
  await expect(page.getByRole("heading", { name: "This lead goes nowhere." })).toBeVisible();
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Sign in to see your account" })).toBeVisible();
  await page.goto("/register");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByLabel("Email address")).toHaveAttribute("aria-invalid", "true");
});

test("the production server sends security headers and serves client routes", async ({ request }) => {
  const r = await request.get("/arena/garden-party");
  expect(r.status()).toBe(200);
  const h = r.headers();
  expect(h["content-security-policy"]).toContain("default-src 'self'");
  expect(h["x-frame-options"]).toBe("DENY");
  expect(h["strict-transport-security"]).toContain("max-age=");
  expect((await request.get("/api/docs")).status()).toBe(404); // interactive docs are off in production
});

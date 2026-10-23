import { expect, type Browser, type Page } from "@playwright/test";

export const PASSWORD = "e2e correct horse battery";
let counter = 0;

/** A fresh, unique test account address (all test data lives in the *_test database). */
export const uniqueEmail = (tag: string) => `e2e-${tag}-${Date.now()}-${counter++}@example.test`;

export interface Account {
  email: string;
  password: string;
  name: string;
}

export async function register(page: Page, tag: string): Promise<Account> {
  const account = { email: uniqueEmail(tag), password: PASSWORD, name: `E2E ${tag} ${counter}` };
  await page.goto("/register");
  await page.getByLabel("Email address").fill(account.email);
  await page.getByLabel("Display name").fill(account.name);
  await page.getByLabel("Password", { exact: true }).fill(account.password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/account$/);
  await expect(page.getByRole("heading", { level: 1, name: account.name })).toBeVisible();
  return account;
}

export async function signIn(page: Page, account: Account, next = "/account"): Promise<void> {
  await page.goto(`/signin?next=${encodeURIComponent(next)}`);
  await page.getByLabel("Email address").fill(account.email);
  await page.getByLabel("Password", { exact: true }).fill(account.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("navigation", { name: "Account" }).getByRole("link", { name: "Account" })).toBeVisible();
}

/** A second, independent browser (its own cookies and storage), like another device. */
export async function newDevice(browser: Browser, viewport = { width: 1280, height: 900 }) {
  const context = await browser.newContext({ viewport });
  return { context, page: await context.newPage() };
}

export interface ApiResult<T = any> {
  status: number;
  body: T;
}

/**
 * Call the real API from inside the page (same origin, same cookies, the
 * session's CSRF token), to check what the server actually stored.
 */
export async function api<T = any>(page: Page, method: string, path: string, body?: unknown,
  headers: Record<string, string> = {}): Promise<ApiResult<T>> {
  return page.evaluate(
    async ({ method, path, body, headers }) => {
      const session = await (await fetch("/api/auth/session", { credentials: "include" })).json();
      const response = await fetch(path, {
        method,
        credentials: "include",
        headers: {
          ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
          ...(method !== "GET" && session.csrf_token ? { "X-CSRF-Token": session.csrf_token } : {}),
          ...headers,
        },
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
      const text = await response.text();
      return { status: response.status, body: text ? JSON.parse(text) : null };
    },
    { method, path, body, headers },
  );
}

export const cell = (page: Page, row: string, item: string) => page.getByRole("button", { name: new RegExp(`^${row} and ${item}:`) });

/** Wait until account progress reports it is saved. */
export async function expectSaved(page: Page) {
  await expect(page.getByTestId("save-status")).toContainText("Saved to your account");
}

export async function expectNoSidewaysScroll(page: Page, label: string) {
  const { scrollWidth, width } = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    width: window.innerWidth,
  }));
  expect(scrollWidth, `${label}: page wider than the screen`).toBeLessThanOrEqual(width);
}

/** The Garden Party's answer (public fixture knowledge; the API never reveals it). */
export const GARDEN_PARTY: [string, string][] = [
  ["Alice", "Dog"], ["Bob", "Fish"], ["Cara", "Cat"], ["Alice", "Coffee"], ["Bob", "Juice"], ["Cara", "Tea"],
];

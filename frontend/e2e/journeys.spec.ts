/**
 * Critical user journeys against the real app, API, and database.
 * Every journey checks what the server actually stored, not just the screen.
 */
import { expect, test } from "@playwright/test";

import { api, cell, expectSaved, GARDEN_PARTY, newDevice, PASSWORD, register, signIn, uniqueEmail } from "./helpers";

const CASE_ANSWER: Record<string, { room: string; arrival: string }> = {
  "Delphine Ashcombe": { room: "conservatory", arrival: "fourth" },
  "Rufus Penhallow": { room: "terrace", arrival: "second" },
  "Priya Nandakumar": { room: "library", arrival: "third" },
  "Tobias Wren": { room: "kitchen", arrival: "first" },
};

test.describe("1. Accounts and sessions", () => {
  test("register, refresh, sign out, sign back in; the session is server-side", async ({ page, context, browser }) => {
    const account = await register(page, "auth");

    const cookie = (await context.cookies()).find((c) => c.name === "mystery_session")!;
    expect(cookie).toMatchObject({ httpOnly: true, secure: true, sameSite: "Lax", path: "/api" }); // production settings
    expect(await page.evaluate(() => document.cookie)).not.toContain("mystery_session"); // invisible to scripts

    await page.reload(); // still signed in after a refresh
    await expect(page.getByRole("heading", { level: 1, name: account.name })).toBeVisible();
    expect((await api(page, "GET", "/api/auth/me")).body.email).toBe(account.email);

    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole("navigation", { name: "Account" }).getByRole("link", { name: "Sign in" })).toBeVisible();
    expect((await api(page, "GET", "/api/auth/session")).body.authenticated).toBe(false);

    // A copy of the old cookie is useless: the server revoked the session.
    const thief = await newDevice(browser);
    await thief.context.addCookies([{ ...cookie }]);
    await thief.page.goto("/");
    expect((await api(thief.page, "GET", "/api/auth/me")).status).toBe(401);
    await thief.context.close();

    // Wrong password: a clear error, still signed out.
    await page.goto("/signin");
    await page.getByLabel("Email address").fill(account.email);
    await page.getByLabel("Password", { exact: true }).fill("not the password");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("alert")).toContainText("The email address or password is incorrect.");
    await signIn(page, account);
  });
});

test.describe("2. Arena progress", () => {
  test("save, resume on another device, solve, and see completion recorded by the server", async ({ page, browser }) => {
    const account = await register(page, "arena");
    await page.goto("/arena/garden-party");
    await expectSaved(page);
    await cell(page, "Alice", "Cat").click(); // unknown -> ruled out
    await page.getByLabel("Your notes").fill("Alice is allergic to cats.");
    await expectSaved(page);

    const version = (await api(page, "GET", "/api/arena/puzzles/garden-party")).body.version;
    const stored = (await api(page, "GET", `/api/me/arena/garden-party/progress?version=${version}`)).body;
    expect(stored.state.marks["cat|alice"]).toEqual({ value: "no", source: "player" });
    expect(stored.state.notes).toBe("Alice is allergic to cats.");

    // Another device resumes it.
    const phone = await newDevice(browser, { width: 375, height: 812 });
    await signIn(phone.page, account, "/arena/garden-party");
    await phone.page.goto("/arena/garden-party");
    await expectSaved(phone.page);
    await expect(cell(phone.page, "Alice", "Cat")).toHaveAccessibleName("Alice and Cat: ruled out");
    await expect(phone.page.getByLabel("Your notes")).toHaveValue("Alice is allergic to cats.");

    for (const [row, item] of GARDEN_PARTY) {
      await cell(phone.page, row, item).focus();
      await phone.page.keyboard.press("y");
    }
    await phone.page.getByRole("button", { name: "Check answer" }).click();
    await expect(phone.page.getByText("Solved! Every clue is satisfied.")).toBeVisible();
    await phone.context.close();

    const after = (await api(page, "GET", `/api/me/arena/garden-party/progress?version=${version}`)).body;
    expect(after).toMatchObject({ status: "solved", completed: true, attempts: 1 });
    expect(after.history.at(-1)).toMatchObject({ correct: true, count: 0 });
    await page.goto("/account");
    await expect(page.getByRole("region", { name: "Arena puzzles" })).toContainText("Solved");
  });
});

test.describe("3. Detective case", () => {
  test("investigate, save notes, resume, accuse, and close the case", async ({ page }) => {
    await register(page, "case");
    await page.goto("/cases/wexcombe-sapphire");
    await expectSaved(page);
    await page.getByLabel("Case notes").fill("The library window was open.");
    await expectSaved(page);

    await page.reload(); // resume
    await expect(page.getByLabel("Case notes")).toHaveValue("The library window was open.");

    await page.getByRole("tab", { name: "Accusation" }).click();
    for (const [name, { room, arrival }] of Object.entries(CASE_ANSWER)) {
      const id = name.split(" ")[0]!.toLowerCase();
      await page.locator(`#answer-room-${id}`).selectOption(room);
      await page.locator(`#answer-arrival-${id}`).selectOption(arrival);
    }
    await expectSaved(page); // the working theory is saved too
    await page.getByRole("button", { name: "Make the accusation" }).click();
    await expect(page.getByRole("region", { name: "Case closed" })).toContainText("Priya Nandakumar");

    const stored = (await api(page, "GET", "/api/me/cases/wexcombe-sapphire/progress?version=1")).body;
    expect(stored).toMatchObject({ status: "solved", completed: true, culprit_name: "Priya Nandakumar" });
    expect(stored.state.notes).toBe("The library window was open.");
    expect(JSON.stringify(stored.state)).not.toContain("Priya Nandakumar"); // never stored in the notebook
    // The public case API still hides the answer.
    const pub = await api(page, "GET", "/api/cases/wexcombe-sapphire");
    expect(JSON.stringify(pub.body)).not.toMatch(/epilogue|"solution"/);
  });
});

test.describe("4 and 8. Mystery Lab publishing, then account deletion", () => {
  test("publish only a proven-unique draft; deleting the account keeps the puzzle", async ({ page, browser }) => {
    const account = await register(page, "lab");

    // A draft that is not unique is refused by the server, whatever the client does.
    const blank = (await api(page, "POST", "/api/lab/drafts", {})).body.draft;
    const report = (await api(page, "POST", `/api/lab/drafts/${blank.id}/validate`)).body;
    expect(report.solver.status).toBe("MULTIPLE");
    const refused = await api(page, "POST", `/api/lab/drafts/${blank.id}/publish`, { revision: blank.revision });
    expect(refused.status).toBe(422);
    expect(refused.body.error.code).toBe("publish_refused");

    // Generate, edit, validate, preview, publish through the interface.
    await page.goto("/lab");
    await page.getByLabel("Seed (optional)").fill("7");
    await page.getByRole("button", { name: "Generate", exact: true }).click();
    await expect(page).toHaveURL(/\/lab\/[0-9a-f-]{36}$/);
    const draftId = page.url().split("/").at(-1)!;
    const slug = `e2e-${Date.now()}`;
    await page.getByLabel("Slug (address in the Arena: lowercase, digits, hyphens)").fill(slug);
    // The editor shows the Validation tab when validation finishes; wait for that
    // before switching tabs, or the switch would be undone.
    const validated = () => expect(page.getByRole("tab", { name: "Validation" })).toHaveAttribute("aria-selected", "true");
    await page.getByRole("button", { name: "Save & validate" }).click();
    await validated();
    await page.getByRole("tab", { name: "Publish" }).click();
    await expect(page.getByRole("tabpanel")).toContainText(/Write a short summary/); // a blocker: not publishable yet
    await expect(page.getByRole("button", { name: "Publish", exact: true })).toBeDisabled();

    await page.getByRole("tab", { name: "Details" }).click();
    await page.getByLabel("Short description (puzzle list)").fill("An end-to-end test puzzle.");
    await page.getByRole("button", { name: "Save & validate" }).click();
    await validated();
    await expect(page.getByRole("tabpanel")).toContainText(/UNIQUE|Unique/);
    await page.getByRole("tab", { name: "Player preview" }).click();
    await expect(page.getByRole("tabpanel").getByRole("table").first()).toBeVisible();
    await page.getByRole("tab", { name: "Publish" }).click();
    await page.getByRole("button", { name: "Publish", exact: true }).click();
    await expect(page.getByText("Published as a new Arena puzzle.")).toBeVisible();

    const published = await api(page, "GET", `/api/arena/puzzles/${slug}`);
    expect(published.status).toBe(200);
    expect(published.body.verified).toBe("UNIQUE");
    expect(JSON.stringify(published.body)).not.toMatch(/"solution"|draft|owner/);
    expect((await api(page, "GET", `/api/lab/drafts/${draftId}`)).body.published_slug).toBe(slug);

    // Delete the account: owned data goes, the published puzzle stays.
    const cookie = (await page.context().cookies()).find((c) => c.name === "mystery_session")!;
    await page.goto("/account/settings");
    await page.getByRole("button", { name: "Delete my account…" }).click();
    await page.getByLabel("Your password", { exact: true }).fill(PASSWORD);
    await page.getByLabel(/to confirm/).fill("delete my account");
    await page.getByRole("button", { name: "Permanently delete my account" }).click();
    await expect(page).toHaveURL(/\/$/);

    const anon = await newDevice(browser);
    await anon.page.goto("/");
    expect((await api(anon.page, "GET", `/api/arena/puzzles/${slug}`)).status).toBe(200);
    await anon.context.addCookies([{ ...cookie }]);
    expect((await api(anon.page, "GET", "/api/auth/me")).status).toBe(401); // session gone with the account
    expect((await api(anon.page, "POST", "/api/auth/login", { email: account.email, password: PASSWORD })).status).toBe(401);
    await anon.context.close();
  });
});

test.describe("9. Unpublishing your own puzzle", () => {
  test("the owner takes a puzzle out of the Arena and can restore it; nobody else can", async ({ page, browser }) => {
    await register(page, "unpublisher");
    const generated = (await api(page, "POST", "/api/lab/generate", { seed: 11, size: 3, categories: 2 })).body.draft;
    const slug = `e2e-unpub-${Date.now()}`;
    const content = { ...generated.content, slug, summary: "Unpublish journey.", instructions: "Solve it." };
    const saved = (await api(page, "PUT", `/api/lab/drafts/${generated.id}`, { revision: generated.revision, content })).body;
    expect((await api(page, "POST", `/api/lab/drafts/${saved.id}/publish`, { revision: saved.revision })).status).toBe(200);

    const other = await newDevice(browser);
    await register(other.page, "not-owner");
    expect((await api(other.page, "POST", `/api/lab/published/${slug}/unpublish`)).status).toBe(404);
    expect((await api(other.page, "GET", `/api/arena/puzzles/${slug}`)).status).toBe(200);

    await page.goto(`/lab/${saved.id}`);
    await page.getByRole("tab", { name: "Publish" }).click();
    await page.getByRole("button", { name: "Unpublish", exact: true }).click();
    await page.getByRole("alertdialog", { name: "Unpublish puzzle" }).getByRole("button", { name: "Unpublish" }).click();
    await expect(page.getByText(/It no longer appears in the Arena/)).toBeVisible();

    expect((await api(other.page, "GET", `/api/arena/puzzles/${slug}`)).status).toBe(404);
    const listed = (await api(other.page, "GET", "/api/arena/puzzles?limit=50")).body.items.map((p: { slug: string }) => p.slug);
    expect(listed).not.toContain(slug);
    await other.page.goto(`/arena/${slug}`);
    await expect(other.page.getByRole("main")).toContainText(/not found|no published puzzle|doesn't exist|does not exist/i);

    // Publishing the draft again restores it.
    await page.getByRole("button", { name: "Publish", exact: true }).click();
    await expect(page.getByText(/is live again/)).toBeVisible();
    expect((await api(other.page, "GET", `/api/arena/puzzles/${slug}`)).status).toBe(200);
    await other.context.close();
  });
});

test.describe("5. Privacy between accounts", () => {
  test("another account cannot see progress, notes, or drafts", async ({ page, browser }) => {
    await register(page, "owner");
    await page.goto("/arena/garden-party");
    await expectSaved(page);
    await page.getByLabel("Your notes").fill("PRIVATE-OWNER-NOTE");
    await expectSaved(page);
    const draft = (await api(page, "POST", "/api/lab/drafts", {})).body.draft;

    const other = await newDevice(browser);
    await register(other.page, "intruder");
    await expect(other.page.getByText(/Nothing saved yet/)).toBeVisible();
    const theirs = await api(other.page, "GET", "/api/me/arena/garden-party/progress?version=1");
    expect(theirs.body.state.notes).toBe("");
    expect(JSON.stringify((await api(other.page, "GET", "/api/me/progress")).body)).not.toContain("PRIVATE-OWNER-NOTE");
    for (const [method, path] of [
      ["GET", `/api/lab/drafts/${draft.id}`],
      ["POST", `/api/lab/drafts/${draft.id}/validate`],
      ["GET", `/api/lab/drafts/${draft.id}/preview`],
      ["DELETE", `/api/lab/drafts/${draft.id}`],
    ] as const) {
      expect((await api(other.page, method, path)).status, `${method} ${path}`).toBe(404);
    }
    expect((await api(other.page, "GET", "/api/lab/drafts")).body.items).toEqual([]);
    await other.page.goto(`/lab/${draft.id}`);
    await expect(other.page.getByRole("alert")).toBeVisible();
    await other.context.close();
    expect((await api(page, "GET", `/api/lab/drafts/${draft.id}`)).status).toBe(200); // the owner still has it
  });
});

test.describe("6. Signed-in authors only; claiming a legacy edit-key draft", () => {
  test("anonymous visitors cannot use the Lab; a legacy draft moves into the account and its key stops working", async ({
    page,
    browser,
  }, testInfo) => {
    const legacy = (JSON.parse(process.env.E2E_LEGACY_DRAFTS!) as Record<string, { id: string; token: string }>)[
      testInfo.project.name
    ]!;
    const key = { "X-Lab-Token": legacy.token };

    // Anonymous: the page asks for an account, and the API refuses every Lab call.
    await page.goto("/lab");
    await expect(page.getByRole("heading", { name: "Sign in to use the Mystery Lab" })).toBeVisible();
    expect((await api(page, "POST", "/api/lab/drafts", {})).status).toBe(401);
    expect((await api(page, "GET", `/api/lab/drafts/${legacy.id}`, undefined, key)).status).toBe(401);

    // This browser still holds the key of a draft made before accounts existed.
    await page.evaluate((k) => localStorage.setItem("mystery-engine:lab:drafts", JSON.stringify([k])), legacy);
    await register(page, "claimer");
    expect((await api(page, "GET", `/api/lab/drafts/${legacy.id}`, undefined, key)).status).toBe(404); // a key opens nothing
    await page.goto("/lab");
    const held = page.getByRole("region", { name: "Drafts in this browser (edit keys)" });
    await held.getByRole("button", { name: "Claim to my account" }).click();
    await expect(page.getByRole("region", { name: "Your drafts" })).toContainText("Untitled puzzle");
    await expect(held).toBeHidden();
    expect((await api(page, "GET", `/api/lab/drafts/${legacy.id}`)).body.access).toBe("account");

    const holder = await newDevice(browser); // someone else with a copy of the key
    await holder.page.goto("/");
    expect((await api(holder.page, "GET", `/api/lab/drafts/${legacy.id}`, undefined, key)).status).toBe(401);
    await register(holder.page, "taker");
    expect((await api(holder.page, "GET", `/api/lab/drafts/${legacy.id}`, undefined, key)).status).toBe(404);
    const takeover = await api(holder.page, "POST", `/api/lab/drafts/${legacy.id}/claim`, undefined, key);
    expect(takeover.status).toBe(404);
    await holder.context.close();
  });
});

test.describe("7. Stale saves", () => {
  test("a stale device gets a conflict and can recover without overwriting", async ({ page, browser }) => {
    const account = await register(page, "stale");
    const second = await newDevice(browser);
    await signIn(second.page, account);
    await page.goto("/arena/garden-party");
    await second.page.goto("/arena/garden-party");
    await expectSaved(page);
    await expectSaved(second.page);

    await cell(page, "Alice", "Cat").click();
    await expectSaved(page);
    await cell(second.page, "Bob", "Fish").click(); // based on the old revision
    await expect(second.page.getByText(/saved from another device or tab/)).toBeVisible();

    let stored = (await api(page, "GET", "/api/me/arena/garden-party/progress?version=1")).body;
    expect(stored.revision).toBe(1);
    expect(Object.keys(stored.state.marks)).toEqual(["cat|alice"]); // nothing was overwritten

    await second.page.getByRole("button", { name: "Load the saved version" }).click();
    await expectSaved(second.page);
    await expect(cell(second.page, "Alice", "Cat")).toHaveAccessibleName("Alice and Cat: ruled out");
    await cell(second.page, "Bob", "Fish").click();
    await expectSaved(second.page);
    stored = (await api(page, "GET", "/api/me/arena/garden-party/progress?version=1")).body;
    expect(stored.revision).toBe(2);
    expect(Object.keys(stored.state.marks).sort()).toEqual(["cat|alice", "fish|bob"]);
    await second.context.close();
  });
});

test.describe("8. Session revocation", () => {
  test("signing out other devices ends their sessions immediately", async ({ page, browser }) => {
    const account = await register(page, "revoke");
    const other = await newDevice(browser);
    await signIn(other.page, account);
    await page.goto("/account/settings");
    await page.getByRole("button", { name: "Sign out other devices" }).click();
    await expect(page.getByText("Signed out of 1 other session.")).toBeVisible();
    expect((await api(other.page, "GET", "/api/me/progress")).status).toBe(401);
    await other.page.goto("/account");
    await expect(other.page.getByRole("heading", { name: "Sign in to see your account" })).toBeVisible();
    expect((await api(page, "GET", "/api/me/progress")).status).toBe(200);
    await other.context.close();
  });

  test("an unknown address cannot sign in and the error is generic", async ({ page }) => {
    const r = await (async () => {
      await page.goto("/");
      return api(page, "POST", "/api/auth/login", { email: uniqueEmail("nobody"), password: PASSWORD });
    })();
    expect(r.status).toBe(401);
    expect(r.body.error.code).toBe("invalid_credentials");
  });
});

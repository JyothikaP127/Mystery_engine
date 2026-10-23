import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import saved from "../../test/fixtures/account/arena-progress.json";
import gardenParty from "../../test/fixtures/arena/garden-party.json";
import { CSRF, renderApp, signedIn } from "../../test/helpers";
import { apiError, json, mockApi, type RecordedRequest } from "../../test/mockApi";
import { storageKey } from "./useArenaProgress";

const DETAIL = "GET /api/arena/puzzles/garden-party";
const LOAD = "GET /api/me/arena/garden-party/progress?version=1";
const SAVE = "PUT /api/me/arena/garden-party/progress";
const RESTART = "POST /api/me/arena/garden-party/progress/restart";
const CHECK = "POST /api/arena/puzzles/garden-party/check";

const empty = { ...saved, revision: 0, attempts: 0, history: [], updated_at: null, state: { marks: {}, notes: "" } };
const echo = (revision: number) => (req: RecordedRequest) =>
  json({ ...saved, revision, state: (req.body as { state: unknown }).state });

const cell = (row: string, item: string) => screen.getByRole("button", { name: new RegExp(`^${row} and ${item}:`) });
const saveStatus = () => screen.getByTestId("save-status");

async function openSignedIn(routes: Parameters<typeof mockApi>[0]) {
  const api = mockApi({ [DETAIL]: () => json(gardenParty), ...routes });
  renderApp("/arena/garden-party", { session: signedIn() });
  await screen.findByRole("heading", { level: 1, name: "The Garden Party" });
  return api;
}

describe("Arena progress for a signed-in player", () => {
  it("resumes saved marks and notes from the account", async () => {
    await openSignedIn({ [LOAD]: () => json(saved) });
    expect(await screen.findByRole("button", { name: "Alice and Cat: ruled out" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Alice and Dog: together (proven by a hint)" })).toBeInTheDocument();
    expect(screen.getByLabelText("Your notes")).toHaveValue("Alice is allergic to cats.");
    expect(saveStatus()).toHaveTextContent("Saved to your account");
    expect(screen.getByText(/saved to your account\.$/)).toBeInTheDocument();
    // Counters come from the server's own records.
    expect(screen.getByText("Checks").nextSibling).toHaveTextContent("1");
  });

  it("saves edits with the revision and CSRF token, and shows the states", async () => {
    const user = userEvent.setup();
    // The first save is held open until the test releases it, so the in-between
    // state is observable however fast or slow the machine is.
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    const { requests } = await openSignedIn({
      [LOAD]: () => json(saved),
      [SAVE]: [async (req) => (await gate, echo(2)(req)), echo(2)],
    });
    await screen.findByRole("button", { name: "Alice and Cat: ruled out" });
    cell("Bob", "Fish").focus();
    await user.keyboard("n");
    await user.keyboard("{Backspace}");
    await user.keyboard("n");
    await waitFor(() => expect(saveStatus()).toHaveTextContent(/Unsaved changes|Saving/));
    expect(saveStatus()).not.toHaveTextContent("Saved to your account"); // the first save cannot have finished
    release();
    // All edits are done, so "Saved" now means the final state is saved.
    await waitFor(() => expect(saveStatus()).toHaveTextContent("Saved to your account"));
    // How many saves a burst makes depends on typing speed, so it is not asserted
    // here; batching is tested deterministically (fake timers) in useSyncedProgress.test.ts.
    const puts = requests.filter((r) => r.method === "PUT");
    expect(puts.length).toBeGreaterThanOrEqual(1);
    expect(puts.length).toBeLessThanOrEqual(3);
    puts.forEach((put, i) => {
      expect(put.headers["X-CSRF-Token"]).toBe(CSRF);
      expect(put.body).toMatchObject({ version: 1, revision: i === 0 ? 1 : 2 }); // each save builds on the last
    });
    expect((puts.at(-1)!.body as { state: { marks: Record<string, unknown> } }).state.marks["fish|bob"]).toEqual({ value: "no", source: "player" });
  });

  it("keeps work on screen when a save fails, and retries", async () => {
    const user = userEvent.setup();
    await openSignedIn({
      [LOAD]: () => json(saved),
      [SAVE]: [() => apiError(503, "database_unavailable", "The database is temporarily unavailable."), echo(2)],
    });
    await screen.findByRole("button", { name: "Alice and Cat: ruled out" });
    cell("Cara", "Tea").focus();
    await user.keyboard("n");
    const alert = await screen.findByText(/Your changes are still on this page/, {}, { timeout: 5000 });
    expect(alert).toHaveTextContent("The database is temporarily unavailable.");
    expect(saveStatus()).toHaveTextContent("Not saved");
    expect(cell("Cara", "Tea")).toHaveAccessibleName("Cara and Tea: ruled out"); // still there
    await user.click(screen.getByRole("button", { name: "Try saving again" }));
    await waitFor(() => expect(saveStatus()).toHaveTextContent("Saved to your account"));
  });

  it("refuses to overwrite newer progress and lets the player choose", async () => {
    const user = userEvent.setup();
    const newer = { ...saved, revision: 5, state: { marks: {}, notes: "Saved on my phone." } };
    const { requests } = await openSignedIn({
      [LOAD]: [() => json(saved), () => json(newer), () => json(newer)],
      [SAVE]: [() => apiError(409, "stale_revision", "Saved elsewhere.", { current_revision: 5 }), echo(6)],
    });
    await screen.findByRole("button", { name: "Alice and Cat: ruled out" });
    cell("Bob", "Juice").focus();
    await user.keyboard("n");
    expect(await screen.findByText(/saved from another device or tab/, {}, { timeout: 5000 })).toBeInTheDocument();
    expect(saveStatus()).toHaveTextContent("Saved elsewhere");
    expect(cell("Bob", "Juice")).toHaveAccessibleName("Bob and Juice: ruled out"); // nothing discarded yet

    await user.click(screen.getByRole("button", { name: "Load the saved version" }));
    await waitFor(() => expect(screen.getByLabelText("Your notes")).toHaveValue("Saved on my phone."));
    expect(cell("Bob", "Juice")).toHaveAccessibleName("Bob and Juice: unknown");
    expect(saveStatus()).toHaveTextContent("Saved to your account");

    // "Keep this page's version" re-reads the revision, then saves on top of it.
    cell("Bob", "Juice").focus();
    await user.keyboard("n");
    await waitFor(() => expect(requests.filter((r) => r.method === "PUT")).toHaveLength(2), { timeout: 5000 });
    expect(requests.filter((r) => r.method === "PUT")[1]!.body).toMatchObject({ revision: 5 });
  });

  it("records answer checks through the server, sending the CSRF token", async () => {
    const user = userEvent.setup();
    const { requests } = await openSignedIn({
      [LOAD]: () => json(empty),
      [SAVE]: echo(1),
      [CHECK]: () => json({ correct: true, message: "Solved! Every clue is satisfied.", broken_clue_count: 0 }),
    });
    await screen.findByText("Saved to your account");
    for (const [row, item] of [["Alice", "Dog"], ["Bob", "Fish"], ["Cara", "Cat"], ["Alice", "Coffee"], ["Bob", "Juice"], ["Cara", "Tea"]]) {
      cell(row!, item!).focus();
      await user.keyboard("y");
    }
    await user.click(screen.getByRole("button", { name: "Check answer" }));
    expect(await screen.findByText("Solved! Every clue is satisfied.")).toBeInTheDocument();
    const check = requests.find((r) => r.url.endsWith("/check"))!;
    expect(check.headers["X-CSRF-Token"]).toBe(CSRF);
    // The client never claims completion when saving.
    for (const put of requests.filter((r) => r.method === "PUT")) {
      expect(Object.keys((put.body as { state: object }).state).sort()).toEqual(["marks", "notes"]);
      expect(put.body).not.toHaveProperty("status");
    }
  });

  it("restarts through the server after confirmation, keeping notes", async () => {
    const user = userEvent.setup();
    const { requests } = await openSignedIn({
      [LOAD]: () => json(saved),
      [RESTART]: () => json({ ...saved, revision: 2, attempts: 0, state: { marks: {}, notes: saved.state.notes } }),
    });
    await screen.findByRole("button", { name: "Alice and Cat: ruled out" });
    await user.click(screen.getByRole("button", { name: "Restart" }));
    await user.click(within(screen.getByRole("group", { name: "Confirm restart" })).getByRole("button", { name: "Yes, restart" }));
    await waitFor(() => expect(cell("Alice", "Cat")).toHaveAccessibleName("Alice and Cat: unknown"));
    expect(screen.getByLabelText("Your notes")).toHaveValue("Alice is allergic to cats.");
    expect(requests.find((r) => r.url.endsWith("/restart"))!.body).toEqual({ version: 1, revision: 1 });
  });

  it("offers to import this browser's progress only on request", async () => {
    const user = userEvent.setup();
    window.localStorage.setItem(
      storageKey("garden-party", 1),
      JSON.stringify({ marks: { "cat|bob": { value: "no", source: "player" } }, notes: "from before", attempts: 3, solved: true, hintsUsed: 2 }),
    );
    const { requests } = await openSignedIn({ [LOAD]: () => json(empty), [SAVE]: echo(1) });
    const offer = await screen.findByRole("group", { name: "Import progress" });
    expect(requests.some((r) => r.method === "PUT")).toBe(false); // nothing copied silently
    await user.click(within(offer).getByRole("button", { name: "Import from this browser" }));
    await waitFor(() => expect(requests.filter((r) => r.method === "PUT")).toHaveLength(1));
    const body = requests.find((r) => r.method === "PUT")!.body as { revision: number; state: unknown };
    expect(body.revision).toBe(0);
    // Only marks and notes travel; local counters and "solved" are not trusted.
    expect(body.state).toEqual({ marks: { "cat|bob": { value: "no", source: "player" } }, notes: "from before" });
  });

  it("explains a failure to load saved progress and retries", async () => {
    const user = userEvent.setup();
    await openSignedIn({ [LOAD]: [() => apiError(503, "database_unavailable", "Database down."), () => json(saved)] });
    expect(await screen.findByText("Database down.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("button", { name: "Alice and Cat: ruled out" })).toBeInTheDocument();
  });
});

describe("Arena progress for an anonymous player", () => {
  it("stays in this browser and says so", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({ [DETAIL]: () => json(gardenParty) });
    renderApp("/arena/garden-party");
    await screen.findByRole("heading", { level: 1, name: "The Garden Party" });
    expect(saveStatus()).toHaveTextContent("Progress is saved in this browser only.");
    expect(within(saveStatus()).getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/signin?next=%2Farena%2Fgarden-party");
    cell("Alice", "Cat").focus();
    await user.keyboard("n");
    expect(JSON.parse(window.localStorage.getItem(storageKey("garden-party", 1))!).marks["cat|alice"]).toEqual({ value: "no", source: "player" });
    expect(requests.every((r) => !r.url.includes("/api/me/"))).toBe(true);
  });
});

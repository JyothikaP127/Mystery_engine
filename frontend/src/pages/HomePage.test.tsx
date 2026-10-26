import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import arenaList from "../test/fixtures/arena/list.json";
import caseList from "../test/fixtures/cases/list.json";
import { renderApp } from "../test/helpers";
import { apiError, json, mockApi } from "../test/mockApi";
import { pickFeatured } from "./featured";

const PUZZLES = "GET /api/arena/puzzles?limit=50";
const CASES = "GET /api/cases?limit=50";
const empty = { items: [], total: 0, limit: 50, offset: 0 };

const section = (name: string) => screen.getByRole("region", { name });

describe("Home page: featured content", () => {
  it("features real puzzles and cases with links to open them", async () => {
    const { requests } = mockApi({ [PUZZLES]: () => json(arenaList), [CASES]: () => json(caseList) });
    renderApp("/");

    const puzzles = section("Featured puzzles");
    const expected = pickFeatured(arenaList.items, 3);
    for (const p of expected) {
      const card = (await within(puzzles).findByRole("heading", { level: 3, name: p.title })).closest("article")!;
      expect(within(card).getByRole("link", { name: `Solve ${p.title}` })).toHaveAttribute("href", `/arena/${p.slug}`);
      expect(card).toHaveTextContent(p.summary);
      expect(card).toHaveTextContent(`${p.size_label} · ${p.clue_count} clues`);
    }
    expect(within(puzzles).getAllByRole("listitem")).toHaveLength(expected.length);
    expect(within(puzzles).getByRole("link", { name: `All ${arenaList.total} puzzles →` })).toHaveAttribute("href", "/arena");

    const cases = section("Featured cases");
    for (const c of pickFeatured(caseList.items, 3)) {
      const card = (await within(cases).findByRole("heading", { level: 3, name: c.title })).closest("article")!;
      expect(within(card).getByRole("link", { name: `Open ${c.title}` })).toHaveAttribute("href", `/cases/${c.slug}`);
      expect(card).toHaveTextContent(c.setting);
      expect(card).toHaveTextContent(`${c.suspect_count} suspects`);
    }
    expect(within(cases).getByRole("link", { name: `All ${caseList.total} cases →` })).toHaveAttribute("href", "/cases");

    // The diagnostics panel moved off the home page; nothing here calls the health check.
    expect(screen.queryByRole("region", { name: "System status" })).not.toBeInTheDocument();
    expect(requests.map((r) => r.url).sort()).toEqual(["/api/arena/puzzles?limit=50", "/api/cases?limit=50"]);
  });

  it("shows loading placeholders until the lists arrive", async () => {
    let answer!: (r: Response) => void;
    mockApi({ [PUZZLES]: () => new Promise<Response>((r) => (answer = r)), [CASES]: () => json(caseList) });
    renderApp("/");
    const puzzles = section("Featured puzzles");
    expect(puzzles).toHaveAttribute("aria-busy", "true");
    expect(within(puzzles).getByRole("status")).toHaveTextContent("Loading featured puzzles…");
    answer(json(arenaList));
    expect(await within(puzzles).findByRole("heading", { level: 3, name: arenaList.items[0]!.title })).toBeInTheDocument();
    expect(puzzles).toHaveAttribute("aria-busy", "false");
  });

  it("keeps the page usable when one list fails, and retries on request", async () => {
    const user = userEvent.setup();
    mockApi({
      [PUZZLES]: [() => apiError(503, "database_unavailable", "The database is down."), () => json(arenaList)],
      [CASES]: () => json(caseList),
    });
    renderApp("/");
    const puzzles = section("Featured puzzles");
    expect(await within(puzzles).findByRole("alert")).toHaveTextContent("The database is down.");
    // The rest of the page still works.
    expect(await within(section("Featured cases")).findByRole("heading", { level: 3, name: caseList.items[0]!.title })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open the Arena →" })).toHaveAttribute("href", "/arena");
    await user.click(within(puzzles).getByRole("button", { name: "Try again" }));
    expect(await within(puzzles).findByRole("heading", { level: 3, name: arenaList.items[0]!.title })).toBeInTheDocument();
    expect(within(puzzles).queryByRole("alert")).not.toBeInTheDocument();
  });

  it("explains network failures and unexpected responses", async () => {
    mockApi({ [PUZZLES]: () => new TypeError("Failed to fetch"), [CASES]: () => json({ unexpected: true }) });
    renderApp("/");
    expect(await within(section("Featured puzzles")).findByRole("alert")).toBeInTheDocument();
    expect(await within(section("Featured cases")).findByRole("alert")).toHaveTextContent("The featured cases could not be loaded.");
  });

  it("says so when nothing has been published, without inventing totals", async () => {
    mockApi({ [PUZZLES]: () => json(empty), [CASES]: () => json(empty) });
    renderApp("/");
    expect(await within(section("Featured puzzles")).findByText("No puzzles have been published yet.")).toBeInTheDocument();
    expect(await within(section("Featured cases")).findByText("No cases have been published yet.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^All \d+/ })).not.toBeInTheDocument();
  });

  it("shows the Lab only when the server has it on", async () => {
    mockApi({ [PUZZLES]: () => json(empty), [CASES]: () => json(empty) });
    const { unmount } = renderApp("/", { features: { lab: false } });
    expect(screen.queryByRole("link", { name: "Open the Lab →" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 3, name: "Mystery Lab" })).not.toBeInTheDocument();
    await waitFor(() => expect(section("Featured cases")).toHaveAttribute("aria-busy", "false"));
    unmount();

    mockApi({ [PUZZLES]: () => json(empty), [CASES]: () => json(empty) });
    renderApp("/", { features: { lab: true } });
    expect(screen.getByRole("link", { name: "Open the Lab →" })).toHaveAttribute("href", "/lab");
    await waitFor(() => expect(section("Featured cases")).toHaveAttribute("aria-busy", "false"));
  });

  it("uses responsive grids that stack on small screens", async () => {
    mockApi({ [PUZZLES]: () => json(arenaList), [CASES]: () => json(caseList) });
    renderApp("/");
    const grid = (await within(section("Featured puzzles")).findAllByRole("listitem"))[0]!.parentElement!;
    // One column by default (phones), two from "sm", three from "lg".
    expect(grid.className).toContain("grid");
    expect(grid.className).toContain("sm:grid-cols-2");
    expect(grid.className).toContain("lg:grid-cols-3");
    expect(grid.className).not.toMatch(/(^|\s)grid-cols-/);
  });

  it("links to the diagnostics page from the footer", async () => {
    mockApi({ [PUZZLES]: () => json(empty), [CASES]: () => json(empty) });
    renderApp("/");
    expect(within(screen.getByRole("contentinfo")).getByRole("link", { name: "System status" })).toHaveAttribute("href", "/status");
    await waitFor(() => expect(section("Featured cases")).toHaveAttribute("aria-busy", "false"));
  });
});

describe("pickFeatured", () => {
  const item = (slug: string, difficulty: string) => ({ slug, difficulty });

  it("takes one of each difficulty first, then fills in API order", () => {
    const items = [item("e1", "easy"), item("e2", "easy"), item("m1", "medium"), item("h1", "hard"), item("h2", "hard")];
    expect(pickFeatured(items, 3).map((i) => i.slug)).toEqual(["e1", "m1", "h1"]);
    expect(pickFeatured(items, 4).map((i) => i.slug)).toEqual(["e1", "m1", "h1", "e2"]);
  });

  it("copes with fewer items than requested and missing difficulties", () => {
    expect(pickFeatured([item("h1", "hard"), item("h2", "hard")], 3).map((i) => i.slug)).toEqual(["h1", "h2"]);
    expect(pickFeatured([], 3)).toEqual([]);
  });
});

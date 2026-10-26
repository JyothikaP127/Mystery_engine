import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import dashboard from "../../test/fixtures/account/dashboard.json";
import list from "../../test/fixtures/arena/list.json";
import draft from "../../test/fixtures/lab/draft.json";
import { healthReport, renderApp, signedIn } from "../../test/helpers";
import { json, mockApi } from "../../test/mockApi";

const HEALTH = "GET /api/health";
const HOME_LISTS = {
  "GET /api/arena/puzzles?limit=50": () => json({ items: [], total: 0, limit: 50, offset: 0 }),
  "GET /api/cases?limit=50": () => json({ items: [], total: 0, limit: 50, offset: 0 }),
};
const EDITABLE = "GET /api/lab/editable-puzzles";
const health = (features: unknown) => () => json({ ...healthReport(), features });

const mainNav = () => screen.getByRole("navigation", { name: "Main" });
const labRequests = (requests: { url: string }[]) => requests.filter((r) => r.url.startsWith("/api/lab"));

describe("Mystery Lab availability (server feature flag)", () => {
  it("hides the Lab from the navigation and the home page when the server has it off", async () => {
    const { requests } = mockApi({ [HEALTH]: health({ lab: false }), ...HOME_LISTS });
    renderApp("/", { features: "fetch" });
    expect(await screen.findByText("No puzzles have been published yet.")).toBeInTheDocument();
    await waitFor(() => expect(requests.map((r) => r.url)).toContain("/api/health"));
    expect(within(mainNav()).getByRole("link", { name: "Arena" })).toBeInTheDocument();
    expect(within(mainNav()).getByRole("link", { name: "Cases" })).toBeInTheDocument();
    expect(within(mainNav()).queryByRole("link", { name: "Lab" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Mystery Lab" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Open the Lab →" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open the Arena →" })).toBeInTheDocument();
    expect(labRequests(requests)).toEqual([]);
  });

  it("shows the Lab when the server says it is on", async () => {
    mockApi({ [HEALTH]: health({ lab: true }), ...HOME_LISTS });
    renderApp("/", { features: "fetch" });
    expect(await within(mainNav()).findByRole("link", { name: "Lab" })).toHaveAttribute("href", "/lab");
    expect(screen.getByRole("link", { name: "Open the Lab →" })).toBeInTheDocument();
  });

  it.each([
    ["the flag is missing", () => json(healthReport())],
    ["the flag is not a boolean", health({ lab: "true" })],
    ["features is malformed", health("lab")],
    ["the health check fails", () => json({ error: "boom" }, 500)],
    ["the API is unreachable", () => new TypeError("Failed to fetch")],
  ])("treats the Lab as off when %s", async (_case, handler) => {
    const { requests } = mockApi({ [HEALTH]: handler });
    renderApp("/lab", { features: "fetch" });
    expect(await screen.findByRole("heading", { name: "The Mystery Lab isn't available on this site." })).toBeInTheDocument();
    expect(within(mainNav()).queryByRole("link", { name: "Lab" })).not.toBeInTheDocument();
    expect(labRequests(requests)).toEqual([]);
  });

  it("shows an unavailable page at /lab and /lab/:id without any Lab request, signed in or not", async () => {
    for (const [path, session] of [
      ["/lab", undefined],
      ["/lab", signedIn()],
      [`/lab/${draft.id}`, undefined],
      [`/lab/${draft.id}`, signedIn()],
    ] as const) {
      const { requests } = mockApi({ [HEALTH]: health({ lab: false }) });
      const { unmount } = renderApp(path, { features: "fetch", session });
      expect(await screen.findByRole("heading", { name: "The Mystery Lab isn't available on this site." })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Go to the Arena" })).toHaveAttribute("href", "/arena");
      expect(requests.map((r) => r.url)).toEqual(["/api/health"]);
      unmount();
    }
  });

  it("sends no Lab request while availability is still being checked", async () => {
    let answer!: (r: Response) => void;
    const { requests } = mockApi({ [HEALTH]: () => new Promise<Response>((resolve) => (answer = resolve)) });
    renderApp("/lab", { features: "fetch" });
    expect(screen.getByRole("status")).toHaveTextContent("Checking whether the Mystery Lab is available");
    expect(labRequests(requests)).toEqual([]);
    answer(json({ ...healthReport(), features: { lab: false } }));
    expect(await screen.findByRole("heading", { name: "The Mystery Lab isn't available on this site." })).toBeInTheDocument();
    expect(labRequests(requests)).toEqual([]);
  });

  it("opens the Lab as before when the server has it on for everyone (development)", async () => {
    const { requests } = mockApi({
      [HEALTH]: health({ lab: true, lab_requires_account: false }),
      "POST /api/lab/drafts/lookup": () => json({ items: [] }),
      [EDITABLE]: () => json(list),
    });
    renderApp("/lab", { features: "fetch" });
    expect(await screen.findByRole("heading", { level: 1, name: "Build a puzzle" })).toBeInTheDocument();
    await waitFor(() =>
      expect(labRequests(requests).map((r) => r.url).sort()).toEqual(["/api/lab/drafts/lookup", "/api/lab/editable-puzzles"]),
    );
  });

  it.each([
    ["production says so", { lab: true, lab_requires_account: true }],
    ["the account flag is missing", { lab: true }],
    ["the account flag is invalid", { lab: true, lab_requires_account: "no" }],
  ])("asks anonymous visitors to sign in, without any Lab request, when %s", async (_case, features) => {
    for (const path of ["/lab", `/lab/${draft.id}`]) {
      const { requests } = mockApi({ [HEALTH]: health(features) });
      const { unmount } = renderApp(path, { features: "fetch" });
      expect(await screen.findByRole("heading", { name: "Sign in to use the Mystery Lab" })).toBeInTheDocument();
      expect(within(screen.getByRole("main")).getByRole("link", { name: "Sign in" })).toHaveAttribute(
        "href",
        `/signin?next=${encodeURIComponent(path)}`,
      );
      expect(within(mainNav()).getByRole("link", { name: "Lab" })).toBeInTheDocument(); // the Lab exists; it needs an account
      expect(labRequests(requests)).toEqual([]);
      unmount();
    }
  });

  it("opens the Lab for a signed-in account in production", async () => {
    const { requests } = mockApi({
      [HEALTH]: health({ lab: true, lab_requires_account: true }),
      "GET /api/lab/drafts": () => json({ items: [] }),
      [EDITABLE]: () => json({ items: [], total: 0, limit: 50, offset: 0 }),
    });
    renderApp("/lab", { features: "fetch", session: signedIn() });
    expect(await screen.findByRole("heading", { level: 1, name: "Build a puzzle" })).toBeInTheDocument();
    await waitFor(() => expect(labRequests(requests).map((r) => r.url).sort()).toEqual(["/api/lab/drafts", "/api/lab/editable-puzzles"]));
  });

  it("hides the account page's Lab shortcut when the Lab is off", async () => {
    mockApi({ "GET /api/me/progress": () => json(dashboard) });
    const { unmount } = renderApp("/account", { session: signedIn(), features: { lab: false } });
    const shortcuts = await screen.findByRole("navigation", { name: "Account shortcuts" });
    expect(within(shortcuts).getByRole("link", { name: "Settings" })).toBeInTheDocument();
    expect(within(shortcuts).queryByRole("link", { name: "Your Lab drafts" })).not.toBeInTheDocument();
    unmount();

    mockApi({ "GET /api/me/progress": () => json(dashboard) });
    renderApp("/account", { session: signedIn(), features: { lab: true } });
    const again = await screen.findByRole("navigation", { name: "Account shortcuts" });
    expect(within(again).getByRole("link", { name: "Your Lab drafts" })).toBeInTheDocument();
  });
});

import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import list from "../../test/fixtures/arena/list.json";
import draft from "../../test/fixtures/lab/draft.json";
import generated from "../../test/fixtures/lab/generate.json";
import lookup from "../../test/fixtures/lab/lookup.json";
import { renderApp } from "../../test/helpers";
import { apiError, json, mockApi } from "../../test/mockApi";
import { loadKeys, rememberKey } from "./labStore";

const LOOKUP = "POST /api/lab/drafts/lookup";
const EDITABLE = "GET /api/lab/editable-puzzles";

describe("Lab landing page", () => {
  it("lists this browser's drafts with status labels", async () => {
    rememberKey({ id: draft.id, token: "key-1" });
    const { requests } = mockApi({ [LOOKUP]: () => json(lookup), [EDITABLE]: () => json(list) });
    renderApp("/lab");
    const region = screen.getByRole("region", { name: "Your drafts" });
    const items = await within(region).findAllByRole("listitem");
    expect(items).toHaveLength(2);
    // Statuses come from the server's record of each draft's latest validation.
    expect(items.map((i) => i.textContent)).toEqual(
      expect.arrayContaining([expect.stringContaining("Unique, proven"), expect.stringContaining("Multiple solutions")]),
    );
    expect(requests[0]!.body).toEqual({ drafts: [{ id: draft.id, token: "key-1" }] });
    expect(screen.getByText(/You are not signed in. Each draft you create gets a private edit key/)).toBeInTheDocument();
  });

  it("shows an empty state and retries after an error", async () => {
    const user = userEvent.setup();
    mockApi({ [LOOKUP]: [() => apiError(503, "database_unavailable", "The database is down."), () => json({ items: [] })], [EDITABLE]: () => json(list) });
    renderApp("/lab");
    expect(await screen.findByRole("alert")).toHaveTextContent("The database is down.");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/No drafts in this browser yet/)).toBeInTheDocument();
  });

  it("creates a blank draft, remembers its key, and opens it", async () => {
    const user = userEvent.setup();
    mockApi({
      [LOOKUP]: () => json({ items: [] }),
      [EDITABLE]: () => json(list),
      "POST /api/lab/drafts": () => json({ draft, token: "new-key" }, 201),
      [`GET /api/lab/drafts/${draft.id}`]: () => json(draft),
    });
    renderApp("/lab");
    await user.click(await screen.findByRole("button", { name: "New blank puzzle" }));
    expect(await screen.findByRole("heading", { level: 1, name: draft.content.title })).toBeInTheDocument();
    expect(loadKeys()).toEqual([{ id: draft.id, token: "new-key" }]);
  });

  it("generates a candidate and shows the generation report in the editor", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({
      [LOOKUP]: () => json({ items: [] }),
      [EDITABLE]: () => json(list),
      "POST /api/lab/generate": () => json(generated, 201),
      [`GET /api/lab/drafts/${generated.draft.id}`]: () => json(generated.draft),
    });
    renderApp("/lab");
    await user.type(await screen.findByLabelText("Seed (optional)"), "7");
    await user.click(screen.getByRole("button", { name: "Generate" }));
    expect(await screen.findByRole("note")).toHaveTextContent(`Generated with seed 7: ${generated.report.candidate_clues} candidate clues reduced to ${generated.report.final_clues}`);
    expect(requests.find((r) => r.url === "/api/lab/generate")!.body).toEqual({ size: 3, categories: 3, ordered: false, seed: 7 });
  });

  it("reports a generation failure", async () => {
    const user = userEvent.setup();
    mockApi({
      [LOOKUP]: () => json({ items: [] }),
      [EDITABLE]: () => json(list),
      "POST /api/lab/generate": () => apiError(422, "generation_failed", "No proven-unique puzzle could be generated within the limits."),
    });
    renderApp("/lab");
    await user.click(await screen.findByRole("button", { name: "Generate" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No proven-unique puzzle could be generated");
  });

  it("opens a published puzzle as a new draft", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({
      [LOOKUP]: () => json({ items: [] }),
      [EDITABLE]: () => json(list),
      "POST /api/lab/drafts/from-puzzle/garden-party": () => json({ draft, token: "k" }, 201),
      [`GET /api/lab/drafts/${draft.id}`]: () => json(draft),
    });
    renderApp("/lab");
    await user.selectOptions(await screen.findByLabelText(/Edit a published puzzle/), "garden-party");
    await user.click(screen.getByRole("button", { name: "Open as draft" }));
    expect(await screen.findByRole("heading", { level: 1, name: draft.content.title })).toBeInTheDocument();
    expect(requests.some((r) => r.url === "/api/lab/drafts/from-puzzle/garden-party")).toBe(true);
  });
});

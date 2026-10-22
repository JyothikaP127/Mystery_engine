import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import gardenParty from "../../test/fixtures/arena/garden-party.json";
import list from "../../test/fixtures/arena/list.json";
import stolenLocket from "../../test/fixtures/arena/stolen-locket.json";
import { renderApp } from "../../test/helpers";
import { apiError, json, mockApi } from "../../test/mockApi";
import { storageKey } from "./useArenaProgress";

const DETAIL = "GET /api/arena/puzzles/garden-party";
const CHECK = "POST /api/arena/puzzles/garden-party/check";
const HINT = "POST /api/arena/puzzles/garden-party/hint";
const SOLUTION: [string, string][] = [
  ["Alice", "Dog"], ["Bob", "Fish"], ["Cara", "Cat"], ["Alice", "Coffee"], ["Bob", "Juice"], ["Cara", "Tea"],
];

const cell = (row: string, item: string) => screen.getByRole("button", { name: new RegExp(`^${row} and ${item}:`) });

async function openPuzzle(routes: Parameters<typeof mockApi>[0] = {}) {
  const api = mockApi({ [DETAIL]: () => json(gardenParty), ...routes });
  renderApp("/arena/garden-party");
  await screen.findByRole("heading", { level: 1, name: "The Garden Party" });
  return api;
}

async function fillGrid(user: ReturnType<typeof userEvent.setup>, pairs = SOLUTION) {
  for (const [row, item] of pairs) {
    cell(row, item).focus();
    await user.keyboard("y");
  }
}

describe("Puzzle page: loading", () => {
  it("renders instructions, clues, and an accessible grid from the API", async () => {
    await openPuzzle();
    expect(screen.getByText(/Each guest owns exactly one pet/)).toBeInTheDocument();
    const clues = within(screen.getByRole("region", { name: "Clues" })).getAllByRole("listitem");
    expect(clues).toHaveLength(4);
    expect(clues[0]).toHaveTextContent("1.Alice is allergic to cats.");
    expect(screen.getByRole("table", { name: "Person × Pet" })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Person × Drink" })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /: unknown$/ })).toHaveLength(18);
    expect(screen.getByLabelText("Your notes")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Check answer" })).toBeDisabled();
  });

  it("shows statements for truth-and-lie clues", async () => {
    mockApi({ "GET /api/arena/puzzles/stolen-locket": () => json(stolenLocket) });
    renderApp("/arena/stolen-locket");
    expect(await screen.findByText(/“I am not the thief\.”/)).toBeInTheDocument();
    expect(screen.getByText("Ben:")).toBeInTheDocument();
  });

  it("retries after a failed load", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({ [DETAIL]: [() => apiError(503, "database_unavailable", "Database down."), () => json(gardenParty)] });
    renderApp("/arena/garden-party");
    expect(await screen.findByRole("alert")).toHaveTextContent("Database down.");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { level: 1, name: "The Garden Party" })).toBeInTheDocument();
    expect(requests).toHaveLength(2);
  });

  it("reports unknown puzzles without offering a pointless retry", async () => {
    mockApi({ "GET /api/arena/puzzles/nope": () => apiError(404, "puzzle_not_found", "No published puzzle has that name.") });
    renderApp("/arena/nope");
    expect(await screen.findByRole("alert")).toHaveTextContent("No published puzzle has that name.");
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("handles layouts it cannot draw", async () => {
    mockApi({ [DETAIL]: () => json({ ...gardenParty, grid: { ...gardenParty.grid, anchor: "nothing" } }) });
    renderApp("/arena/garden-party");
    expect(await screen.findByRole("alert")).toHaveTextContent("cannot display yet");
  });

  it("navigates back to the puzzle list", async () => {
    const user = userEvent.setup();
    await openPuzzle({ "GET /api/arena/puzzles?limit=50": () => json(list) });
    await user.click(screen.getByRole("link", { name: "← All puzzles" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Choose a case file" })).toBeInTheDocument();
  });
});

describe("Puzzle page: grid and notes", () => {
  it("cycles marks with clicks and supports keyboard marking and movement", async () => {
    const user = userEvent.setup();
    await openPuzzle();
    const target = cell("Alice", "Cat");

    await user.click(target);
    expect(target).toHaveAccessibleName("Alice and Cat: ruled out");
    await user.click(target);
    expect(target).toHaveAccessibleName("Alice and Cat: together");
    await user.click(target);
    expect(target).toHaveAccessibleName("Alice and Cat: unknown");

    target.focus();
    await user.keyboard("x");
    expect(target).toHaveAccessibleName("Alice and Cat: ruled out");
    await user.keyboard("{Delete}");
    expect(target).toHaveAccessibleName("Alice and Cat: unknown");

    await user.keyboard("{ArrowRight}");
    expect(cell("Alice", "Dog")).toHaveFocus();
    await user.keyboard("{ArrowDown}y");
    expect(cell("Bob", "Dog")).toHaveAccessibleName("Bob and Dog: together");
  });

  it("refuses a second item in the same row and explains why", async () => {
    const user = userEvent.setup();
    await openPuzzle();
    cell("Alice", "Cat").focus();
    await user.keyboard("y");
    cell("Alice", "Dog").focus();
    await user.keyboard("y");
    expect(cell("Alice", "Dog")).toHaveAccessibleName("Alice and Dog: unknown");
    expect(screen.getByRole("status")).toHaveTextContent("Cat is already marked with Alice. Clear that mark first.");
  });

  it("keeps notes and marks across a reload of the page", async () => {
    const user = userEvent.setup();
    await openPuzzle();
    await user.type(screen.getByLabelText("Your notes"), "Bob has the fish");
    await user.click(cell("Bob", "Fish"));
    expect(screen.getByText(/16 \/ 2000/)).toBeInTheDocument();

    const stored = JSON.parse(window.localStorage.getItem(storageKey("garden-party", 1))!);
    expect(stored.notes).toBe("Bob has the fish");
    expect(stored.marks["fish|bob"]).toEqual({ value: "no", source: "player" });

    // A new visit to the same puzzle restores them.
    document.body.innerHTML = "";
    await openPuzzle();
    expect(screen.getByLabelText("Your notes")).toHaveValue("Bob has the fish");
    expect(cell("Bob", "Fish")).toHaveAccessibleName("Bob and Fish: ruled out");
  });
});

describe("Puzzle page: hints", () => {
  const hintResponse = {
    status: "hint",
    message: "Here is a step the clues prove (rules out one cell).",
    hint: {
      kind: "elimination", entity: "cat", entity_name: "Cat", category: "pet", row: "alice", row_name: "Alice",
      explanation: "Cat is not with Alice: clue 1: Alice and Cat are apart.", clue_ids: ["c1"], rule: null,
    },
  };

  it("sends the player's marks, shows the deduction with its clue, and can mark it as proven", async () => {
    const user = userEvent.setup();
    const { requests } = await openPuzzle({ [HINT]: () => json(hintResponse) });
    await user.click(cell("Bob", "Fish"));

    await user.click(screen.getByRole("button", { name: "Hint" }));
    const panel = await screen.findByRole("region", { name: "Hint" });
    expect(panel).toHaveTextContent("Cat does not go with Alice.");
    expect(panel).toHaveTextContent("Based on clue 1.");
    expect(requests.at(-1)!.body).toEqual({ version: 1, placed: {}, ruled_out: [["fish", "bob"]] });
    expect(document.getElementById("clue-c1")).toHaveClass("border-verdigris");

    await user.click(within(panel).getByRole("button", { name: "Mark it on the grid" }));
    expect(cell("Alice", "Cat")).toHaveAccessibleName("Alice and Cat: ruled out (proven by a hint)");
    expect(screen.getByText("Hints").nextSibling).toHaveTextContent("1");
  });

  it("explains when no justified hint is available", async () => {
    const user = userEvent.setup();
    await openPuzzle({
      [HINT]: () => json({ status: "none", message: "No further step follows directly from the clues and your marks.", hint: null }),
    });
    await user.click(screen.getByRole("button", { name: "Hint" }));
    const panel = await screen.findByRole("region", { name: "Hint" });
    expect(panel).toHaveTextContent("No further step follows directly");
    expect(within(panel).queryByRole("button", { name: "Mark it on the grid" })).not.toBeInTheDocument();
  });

  it("shows a hint request failure", async () => {
    const user = userEvent.setup();
    await openPuzzle({ [HINT]: () => new TypeError("Failed to fetch") });
    await user.click(screen.getByRole("button", { name: "Hint" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be reached");
  });
});

describe("Puzzle page: checking and restarting", () => {
  it("enables checking only when complete, sends the assignment, and shows success", async () => {
    const user = userEvent.setup();
    const { requests } = await openPuzzle({
      [CHECK]: () => json({ correct: true, message: "Solved! Every clue is satisfied.", broken_clue_count: 0 }),
    });
    await fillGrid(user, SOLUTION.slice(0, 5));
    expect(screen.getByRole("button", { name: "Check answer" })).toBeDisabled();
    await fillGrid(user, SOLUTION.slice(5));
    await user.click(screen.getByRole("button", { name: "Check answer" }));

    expect(await screen.findByText("Solved! Every clue is satisfied.")).toBeInTheDocument();
    expect(requests.at(-1)!.body).toEqual({
      version: 1,
      assignment: { dog: "alice", fish: "bob", cat: "cara", coffee: "alice", juice: "bob", tea: "cara" },
    });
    expect(screen.getByText("Solved")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Check answer" })).not.toBeInTheDocument();
    // A solved grid is read-only.
    await user.click(cell("Alice", "Cat"));
    expect(cell("Alice", "Cat")).toHaveAccessibleName("Alice and Cat: unknown");
  });

  it("shows incorrect feedback without declaring the puzzle solved", async () => {
    const user = userEvent.setup();
    await openPuzzle({
      [CHECK]: () => json({ correct: false, message: "Not quite: 1 clue is not satisfied by your grid.", broken_clue_count: 1 }),
    });
    await fillGrid(user);
    await user.click(screen.getByRole("button", { name: "Check answer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Not quite: 1 clue is not satisfied");
    expect(screen.getByText("Checks").nextSibling).toHaveTextContent("1");
    expect(screen.getByText("In progress")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Check answer" })).toBeEnabled();
  });

  it("disables actions while a check is in flight", async () => {
    const user = userEvent.setup();
    let release!: () => void;
    await openPuzzle({
      [CHECK]: () => new Promise<Response>((r) => (release = () => r(json({ correct: false, message: "No.", broken_clue_count: 2 })))),
    });
    await fillGrid(user);
    await user.click(screen.getByRole("button", { name: "Check answer" }));
    expect(screen.getByRole("button", { name: "Checking…" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Hint" })).toBeDisabled();
    release();
    await waitFor(() => expect(screen.getByRole("button", { name: "Check answer" })).toBeEnabled());
  });

  it("offers a reload when the puzzle changed on the server", async () => {
    const user = userEvent.setup();
    const { requests } = await openPuzzle({
      [CHECK]: () => apiError(409, "version_mismatch", "This puzzle has been updated since you opened it."),
    });
    await fillGrid(user);
    await user.click(screen.getByRole("button", { name: "Check answer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("has been updated");
    await user.click(screen.getByRole("button", { name: "Reload puzzle" }));
    await waitFor(() => expect(requests.filter((r) => r.url.endsWith("/garden-party"))).toHaveLength(2));
  });

  it("restarts after confirmation, keeping notes", async () => {
    const user = userEvent.setup();
    await openPuzzle();
    await user.type(screen.getByLabelText("Your notes"), "keep me");
    await user.click(cell("Alice", "Cat"));

    await user.click(screen.getByRole("button", { name: "Restart" }));
    await user.click(within(screen.getByRole("group", { name: "Confirm restart" })).getByRole("button", { name: "Cancel" }));
    expect(cell("Alice", "Cat")).toHaveAccessibleName("Alice and Cat: ruled out");

    await user.click(screen.getByRole("button", { name: "Restart" }));
    await user.click(screen.getByRole("button", { name: "Yes, restart" }));
    expect(cell("Alice", "Cat")).toHaveAccessibleName("Alice and Cat: unknown");
    expect(screen.getByLabelText("Your notes")).toHaveValue("keep me");
    expect(screen.getByRole("status")).toHaveTextContent("Puzzle restarted");
  });
});

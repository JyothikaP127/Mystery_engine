import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import solved from "../../test/fixtures/account/case-progress-solved.json";
import wexcombe from "../../test/fixtures/cases/wexcombe-sapphire.json";
import { CSRF, renderApp, signedIn } from "../../test/helpers";
import { json, mockApi, type RecordedRequest } from "../../test/mockApi";
import { fromServerState, toServerState } from "./caseProgressApi";

const DETAIL = "GET /api/cases/wexcombe-sapphire";
const LOAD = "GET /api/me/cases/wexcombe-sapphire/progress?version=1";
const SAVE = "PUT /api/me/cases/wexcombe-sapphire/progress";

const open = { ...solved, status: "in_progress", completed: false, solved_at: null, culprit_name: null, epilogue: null };
const echo = (req: RecordedRequest) => json({ ...open, revision: 2, state: (req.body as { state: unknown }).state });

async function openCase(routes: Parameters<typeof mockApi>[0]) {
  const api = mockApi({ [DETAIL]: () => json(wexcombe), ...routes });
  renderApp("/cases/wexcombe-sapphire", { session: signedIn() });
  await screen.findByRole("heading", { level: 1, name: wexcombe.title });
  return api;
}

describe("Case progress for a signed-in player", () => {
  it("resumes notes and the working theory, and shows a server-confirmed solution", async () => {
    await openCase({ [LOAD]: () => json(solved) });
    expect(await screen.findByLabelText("Case notes")).toHaveValue("Check the conservatory.");
    const closed = screen.getByRole("region", { name: "Case closed" });
    expect(closed).toHaveTextContent(solved.culprit_name!);
    expect(screen.getByTestId("save-status")).toHaveTextContent("Saved to your account");
  });

  it("saves notes to the account in the API's shape, without any outcome fields", async () => {
    const user = userEvent.setup();
    const { requests } = await openCase({ [LOAD]: () => json(open), [SAVE]: echo });
    const notes = await screen.findByLabelText("Case notes");
    await user.type(notes, " Ask the cook.");
    // Wait for the save that holds the finished text: a slow machine may save part-way through typing.
    const puts = () => requests.filter((r) => r.method === "PUT");
    const notesOf = (r: RecordedRequest | undefined) => (r?.body as { state: { notes: string } } | undefined)?.state.notes;
    await waitFor(() => expect(notesOf(puts().at(-1))).toBe("Check the conservatory. Ask the cook."));
    const put = puts().at(-1)!;
    expect(puts().every((r) => r.headers["X-CSRF-Token"] === CSRF)).toBe(true);
    expect((puts()[0]!.body as { revision: number }).revision).toBe(1);
    const body = put.body as { version: number; revision: number; state: Record<string, unknown> };
    expect(body.version).toBe(1);
    expect(Object.keys(body.state).sort()).toEqual(["draft", "facts", "hypotheses", "notes"]);
    expect(body.state.notes).toBe("Check the conservatory. Ask the cook.");
    expect(body.state.hypotheses).toEqual(solved.state.hypotheses); // snake_case on the wire
    expect(JSON.stringify(body)).not.toMatch(/culprit|epilogue|solved/);
    await waitFor(() => expect(screen.getByTestId("save-status")).toHaveTextContent("Saved to your account"));
    expect(within(screen.getByRole("complementary", { name: "Investigation tools" })).getByText(/saved to your account\.$/)).toBeInTheDocument();
  });
});

describe("Case notebook conversion", () => {
  it("round-trips between the page and the API", () => {
    const page = fromServerState(solved as Parameters<typeof fromServerState>[0]);
    expect(page.hypotheses[0]).toEqual({ id: "cook:suspect:priya:implicates", evidenceId: "cook", targetType: "suspect", targetId: "priya", stance: "implicates" });
    expect(page.solved).toBe(true);
    expect(toServerState(page)).toEqual(solved.state);
  });

  it("keeps within the server's limits", () => {
    const fact = { kind: "elimination" as const, entity: "library", suspect: "priya", explanation: "x".repeat(900), evidenceIds: ["cook"] };
    const page = { ...fromServerState(solved as Parameters<typeof fromServerState>[0]), facts: Array.from({ length: 200 }, () => fact) };
    const api = toServerState(page);
    expect(api.facts).toHaveLength(150);
    expect(api.facts[0]!.explanation).toHaveLength(400);
  });
});

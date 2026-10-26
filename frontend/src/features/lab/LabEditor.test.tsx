import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import draft from "../../test/fixtures/lab/draft.json";
import preview from "../../test/fixtures/lab/preview.json";
import inconsistent from "../../test/fixtures/lab/report-inconsistent.json";
import invalid from "../../test/fixtures/lab/report-invalid.json";
import multiple from "../../test/fixtures/lab/report-multiple.json";
import unique from "../../test/fixtures/lab/report-unique.json";
import unverified from "../../test/fixtures/lab/report-unverified.json";
import { renderApp } from "../../test/helpers";
import { apiError, json, mockApi, type RecordedRequest } from "../../test/mockApi";
import { rememberKey } from "./labStore";

const PATH = `/api/lab/drafts/${draft.id}`;
const GET = `GET ${PATH}`;
const PUT = `PUT ${PATH}`;
const VALIDATE = `POST ${PATH}/validate`;
const PUBLISH = `POST ${PATH}/publish`;
type User = ReturnType<typeof userEvent.setup>;

const asRevision = <T extends { revision: number }>(report: T, revision: number) => ({ ...report, revision, draft_id: draft.id });
const savedAs = (req: RecordedRequest, revision: number) => ({ ...draft, revision, content: (req.body as { content: unknown }).content });

beforeEach(() => rememberKey({ id: draft.id, token: "key-1" }));

async function openEditor(routes: Parameters<typeof mockApi>[0] = {}) {
  const api = mockApi({ [GET]: () => json(draft), ...routes });
  renderApp(`/lab/${draft.id}`);
  await screen.findByRole("heading", { level: 1, name: draft.content.title });
  return api;
}

const tab = (name: string) => screen.getByRole("tab", { name });

async function rename(user: User, title: string) {
  const input = screen.getByLabelText("Title");
  await user.clear(input);
  await user.type(input, title);
}

describe("Lab editor: loading, editing, saving", () => {
  it("explains when this browser has no edit key", async () => {
    window.localStorage.clear();
    mockApi({});
    renderApp(`/lab/${draft.id}`);
    expect(await screen.findByRole("alert")).toHaveTextContent("does not hold the edit key");
  });

  it("tracks unsaved changes and saves with the current revision", async () => {
    const user = userEvent.setup();
    const { requests } = await openEditor({ [PUT]: (req) => json(savedAs(req, 2)) });
    expect(screen.getByText("All changes saved")).toBeInTheDocument();
    await rename(user, "The Garden Party, revised");
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(await screen.findByText("Saved (revision 2).")).toBeInTheDocument();
    const put = requests.find((r) => r.method === "PUT")!;
    expect(put.headers["X-Lab-Token"]).toBe("key-1"); // the edit key is sent with every draft request
    expect(put.body).toMatchObject({ revision: 1, content: { title: "The Garden Party, revised" } });
    expect(screen.getByText("All changes saved")).toBeInTheDocument();
  });

  it("refuses to save incomplete fields and explains why", async () => {
    const user = userEvent.setup();
    const { requests } = await openEditor();
    const slug = screen.getByLabelText(/Slug/);
    await user.clear(slug);
    await user.type(slug, "Not Valid");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(screen.getByRole("alert")).toHaveTextContent("The slug may only use a-z, 0-9 and single hyphens.");
    expect(requests.some((r) => r.method === "PUT")).toBe(false);
  });

  it("reports a stale revision without losing local edits", async () => {
    const user = userEvent.setup();
    await openEditor({ [PUT]: () => apiError(409, "stale_revision", "This draft was saved elsewhere since you opened it.") });
    await rename(user, "Local edit");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("saved elsewhere");
    expect(screen.getByRole("button", { name: /Reload saved version/ })).toBeInTheDocument();
    expect(screen.getByLabelText("Title")).toHaveValue("Local edit");
  });

  it("discards changes only after confirmation", async () => {
    const user = userEvent.setup();
    await openEditor();
    await rename(user, "Throwaway");
    await user.click(screen.getByRole("button", { name: "Discard changes" }));
    await user.click(within(screen.getByRole("alertdialog", { name: "Discard changes" })).getByRole("button", { name: "Discard" }));
    expect(screen.getByLabelText("Title")).toHaveValue(draft.content.title);
  });

  it("warns before navigating away with unsaved changes", async () => {
    const user = userEvent.setup();
    await openEditor({ "POST /api/lab/drafts/lookup": () => json({ items: [] }), "GET /api/lab/editable-puzzles": () => json({ items: [], total: 0, limit: 50, offset: 0 }) });
    await rename(user, "Not saved");
    await user.click(screen.getByRole("link", { name: "← Mystery Lab" }));
    const dialog = screen.getByRole("alertdialog", { name: "Unsaved changes" });
    await user.click(within(dialog).getByRole("button", { name: "Stay" }));
    expect(screen.getByLabelText("Title")).toHaveValue("Not saved");
    await user.click(screen.getByRole("link", { name: "← Mystery Lab" }));
    await user.click(within(screen.getByRole("alertdialog", { name: "Unsaved changes" })).getByRole("button", { name: "Leave and discard" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Build a puzzle" })).toBeInTheDocument();
  });
});

describe("Lab editor: categories, items, and clues", () => {
  it("adds and renames items, and warns before removing one that clues use", async () => {
    const user = userEvent.setup();
    await openEditor();
    await user.click(tab("Categories & items"));
    await user.click(screen.getByRole("button", { name: "Add item to Pet" }));
    expect(screen.getByRole("alert")).toHaveTextContent("different numbers of items");
    await user.click(screen.getByRole("button", { name: "Remove Cat" }));
    const dialog = screen.getByRole("alertdialog", { name: "Confirm removal" });
    expect(dialog).toHaveTextContent("leave 2 clue(s) referring to something that no longer exists");
    await user.click(within(dialog).getByRole("button", { name: "Remove anyway" }));
    expect(screen.getAllByRole("alert").some((a) => a.textContent?.includes("refer to items or categories that no longer exist"))).toBe(true);

    await user.click(tab("Clues"));
    const clue1 = screen.getByRole("region", { name: "Clue 1" });
    expect(within(clue1).getByRole("alert")).toHaveTextContent("Refers to removed items: cat");
    // The clue keeps its original (now dangling) reference until the author fixes it.
    expect(within(clue1).getByRole("combobox", { name: "Clue 1 constraint 1 B" })).toHaveValue("cat");
  });

  it("adds, edits, and removes constraints with form controls", async () => {
    const user = userEvent.setup();
    await openEditor();
    await user.click(tab("Clues"));
    await user.click(screen.getByRole("button", { name: "Add clue" }));
    const clue = screen.getByRole("region", { name: "Clue 5" });
    await user.type(within(clue).getByLabelText("Clue text (shown to players)"), "Bob does not drink tea.");
    await user.selectOptions(within(clue).getByRole("combobox", { name: "Clue 5 constraint 1 A" }), "bob");
    await user.selectOptions(within(clue).getByRole("combobox", { name: "Clue 5 constraint 1 B" }), "tea");

    await user.selectOptions(within(clue).getByRole("combobox", { name: "New constraint type for clue 5" }), "truth_count");
    await user.click(within(clue).getByRole("button", { name: "Add constraint" }));
    await user.click(within(clue).getByRole("button", { name: "Add statement" }));
    expect(within(clue).getAllByText(/^Statement \d$/)).toHaveLength(2);
    await user.selectOptions(within(clue).getByRole("combobox", { name: "Clue 5 constraint 2 statement 1 statement form" }), "not");
    expect(within(clue).getByRole("combobox", { name: "Clue 5 constraint 2 statement 1 inner statement form" })).toBeInTheDocument();

    const constraintIds = within(clue).getAllByText(/^Constraint k\d+/);
    expect(constraintIds).toHaveLength(2);
    await user.click(within(clue).getAllByRole("button", { name: /Remove constraint k\d+ from clue 5/ })[1]!);
    expect(within(clue).getAllByText(/^Constraint k\d+/)).toHaveLength(1);
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
  });
});

describe("Lab editor: validation, preview, publishing", () => {
  it.each([
    ["UNIQUE", unique, /Unique, proven/, /Independently verified/],
    ["MULTIPLE", multiple, /Multiple solutions/, /can be placed in more than one way/],
    ["INCONSISTENT", inconsistent, /Inconsistent/, /Contradiction:/],
    ["UNVERIFIED", unverified, /Unverified/, /stopped by node limit/],
    ["INVALID", invalid, /Invalid definition/, /Problems in the definition/],
  ])("shows a %s result", async (_status, report, badge, detail) => {
    const user = userEvent.setup();
    await openEditor({ [VALIDATE]: () => json(asRevision(report, 1)) });
    await user.click(screen.getByRole("button", { name: "Validate" }));
    const panel = await screen.findByRole("tabpanel");
    expect(within(panel).getByText(badge)).toBeInTheDocument();
    expect(within(panel).getByText(detail)).toBeInTheDocument();
    if (report === unique) {
      expect(within(panel).getByText("Solution (author only, never shown to players)")).toBeInTheDocument();
      expect(within(panel).getByText(/Eligible to publish/)).toBeInTheDocument();
    } else {
      expect(within(panel).queryByText(/author only/)).not.toBeInTheDocument();
    }
    if (report === unverified) expect(within(panel).getByText(/No: the search was cut short/)).toBeInTheDocument();
  });

  it("saves before validating and requires revalidation after an edit", async () => {
    const user = userEvent.setup();
    const { requests } = await openEditor({ [PUT]: (req) => json(savedAs(req, 2)), [VALIDATE]: () => json(asRevision(unique, 2)) });
    await rename(user, "Edited first");
    await user.click(screen.getByRole("button", { name: "Save & validate" }));
    expect(await within(await screen.findByRole("tabpanel")).findByText(/Unique, proven/)).toBeInTheDocument();
    expect(requests.map((r) => r.method)).toEqual(["GET", "PUT", "POST"]);

    await user.click(tab("Details"));
    await rename(user, "Edited again");
    await user.click(tab("Validation"));
    expect(screen.getByText(/changed after this check/)).toBeInTheDocument();
    await user.click(tab("Publish"));
    expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled();
    expect(screen.getByText("Save and validate your changes first.")).toBeInTheDocument();
  });

  it("shows the player preview without publishing", async () => {
    const user = userEvent.setup();
    const { requests } = await openEditor({ [`GET ${PATH}/preview`]: () => json(preview) });
    await user.click(tab("Player preview"));
    expect(await screen.findByRole("note")).toHaveTextContent("Nothing is published");
    expect(screen.getByRole("table", { name: "Person × Pet" })).toBeInTheDocument();
    const cell = screen.getByRole("button", { name: /^Alice and Cat:/ });
    await user.click(cell);
    expect(cell).toHaveAccessibleName("Alice and Cat: ruled out");
    expect(requests.every((r) => !r.url.includes("publish"))).toBe(true);
  });

  it("publishes an eligible revision", async () => {
    const user = userEvent.setup();
    const published = { ...draft, published_slug: "garden-draft", published_version: 1, published_live: true };
    const { requests } = await openEditor({
      [VALIDATE]: () => json(asRevision(unique, 1)),
      [PUBLISH]: () => json({ slug: "garden-draft", version: 1, outcome: "created", message: "Published as a new Arena puzzle." }),
      [GET]: [() => json(draft), () => json(published)],
    });
    await user.click(tab("Publish"));
    expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Validate" }));
    await user.click(tab("Publish"));
    await user.click(screen.getByRole("button", { name: "Publish" }));
    expect(await screen.findByText(/Published as a new Arena puzzle\. It is live at \/arena\/garden-draft\./)).toBeInTheDocument();
    expect(requests.find((r) => r.url.endsWith("/publish"))!.body).toEqual({ revision: 1 });
    expect(screen.getByRole("link", { name: "garden-draft" })).toHaveAttribute("href", "/arena/garden-draft");
  });

  it("keeps the draft when the server refuses to publish", async () => {
    const user = userEvent.setup();
    await openEditor({
      [VALIDATE]: () => json(asRevision(unique, 1)),
      [PUBLISH]: () => apiError(422, "publish_refused", "This draft cannot be published yet.", { blockers: ["The slug 'garden-draft' already belongs to another published puzzle."] }),
    });
    await user.click(screen.getByRole("button", { name: "Validate" }));
    await user.click(tab("Publish"));
    await user.click(screen.getByRole("button", { name: "Publish" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Your draft was not changed.");
    expect(alert).toHaveTextContent("already belongs to another published puzzle");
    await user.click(tab("Details"));
    expect(screen.getByLabelText("Title")).toHaveValue(draft.content.title);
  });

  it.each([
    [apiError(401, "not_authenticated", "Sign in to publish. A draft kept with an edit key can be claimed into your account first."), "Sign in to publish"],
    [apiError(429, "lab_limit_reached", "You have reached the Mystery Lab limit for now. Try again in about 5 minutes."), "Mystery Lab limit"],
    [apiError(503, "lab_busy", "The puzzle checker is busy right now. Try again in a few seconds."), "checker is busy"],
  ])("explains production refusals (%#) and keeps the draft", async (response, text) => {
    const user = userEvent.setup();
    await openEditor({ [VALIDATE]: () => json(asRevision(unique, 1)), [PUBLISH]: () => response });
    await user.click(screen.getByRole("button", { name: "Validate" }));
    await user.click(tab("Publish"));
    await user.click(screen.getByRole("button", { name: "Publish" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(text);
    expect(alert).toHaveTextContent("Your draft was not changed.");
  });

  it("does not offer publishing for a non-unique result", async () => {
    const user = userEvent.setup();
    await openEditor({ [VALIDATE]: () => json(asRevision(multiple, 1)) });
    await user.click(screen.getByRole("button", { name: "Validate" }));
    await user.click(tab("Publish"));
    await waitFor(() => expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled());
    expect(screen.getByText(/more than one valid arrangement/)).toBeInTheDocument();
  });
});

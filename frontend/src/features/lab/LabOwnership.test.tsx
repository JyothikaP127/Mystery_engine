import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import list from "../../test/fixtures/arena/list.json";
import draft from "../../test/fixtures/lab/draft.json";
import lookup from "../../test/fixtures/lab/lookup.json";
import { CSRF, renderApp, signedIn } from "../../test/helpers";
import { apiError, json, mockApi } from "../../test/mockApi";
import { loadKeys, rememberKey } from "./labStore";

const MINE = "GET /api/lab/drafts";
const LOOKUP = "POST /api/lab/drafts/lookup";
const EDITABLE = "GET /api/lab/editable-puzzles";
const owned = { ...draft, access: "account" as const };
const ownedSummary = { ...lookup.items[0]!, id: "aaaaaaaa-0000-4000-8000-000000000001", title: "My account draft", access: "account" };

describe("Mystery Lab when signed in", () => {
  it("lists the account's drafts and never asks for edit keys it does not hold", async () => {
    const { requests } = mockApi({ [MINE]: () => json({ items: [ownedSummary] }), [EDITABLE]: () => json(list) });
    renderApp("/lab", { session: signedIn() });
    const region = screen.getByRole("region", { name: "Your drafts" });
    expect(await within(region).findByText("My account draft")).toBeInTheDocument();
    expect(screen.getByText(/Drafts you create now belong to your account/)).toBeInTheDocument();
    expect(requests.some((r) => r.url.endsWith("/lookup"))).toBe(false);
  });

  it("offers to claim keyed drafts held by this browser, sending the key and CSRF token", async () => {
    const user = userEvent.setup();
    rememberKey({ id: lookup.items[0]!.id, token: "key-1" });
    const claimed = lookup.items[0]!;
    const { requests } = mockApi({
      [MINE]: [() => json({ items: [] }), () => json({ items: [{ ...claimed, access: "account" }] })],
      [LOOKUP]: () => json({ items: [claimed] }),
      [`POST /api/lab/drafts/${claimed.id}/claim`]: () => json({ ...owned, id: claimed.id }),
      [EDITABLE]: () => json(list),
    });
    renderApp("/lab", { session: signedIn() });
    const keyed = await screen.findByRole("region", { name: "Drafts in this browser (edit keys)" });
    expect(within(keyed).getByText(/its edit key then stops working/)).toBeInTheDocument();
    await user.click(within(keyed).getByRole("button", { name: "Claim to my account" }));
    await waitFor(() => expect(within(screen.getByRole("region", { name: "Your drafts" })).getByText(claimed.title)).toBeInTheDocument());
    const claim = requests.find((r) => r.url.endsWith("/claim"))!;
    expect(claim.headers).toMatchObject({ "X-Lab-Token": "key-1", "X-CSRF-Token": CSRF });
    expect(loadKeys()).toEqual([]); // the retired key is forgotten
    expect(screen.queryByRole("region", { name: "Drafts in this browser (edit keys)" })).not.toBeInTheDocument();
  });

  it("in production, offers keyed drafts only for claiming (no link that would open them by key)", async () => {
    rememberKey({ id: lookup.items[0]!.id, token: "key-1" });
    const claimed = lookup.items[0]!;
    mockApi({ [MINE]: () => json({ items: [] }), [LOOKUP]: () => json({ items: [claimed] }), [EDITABLE]: () => json(list) });
    renderApp("/lab", { session: signedIn(), features: { lab: true, labRequiresAccount: true } });
    const keyed = await screen.findByRole("region", { name: "Drafts in this browser (edit keys)" });
    expect(within(keyed).getByText(claimed.title)).toBeInTheDocument();
    expect(within(keyed).queryByRole("link")).not.toBeInTheDocument();
    expect(within(keyed).getByText(/must be claimed before you can open it/)).toBeInTheDocument();
    expect(within(keyed).getByRole("button", { name: "Claim to my account" })).toBeEnabled();
  });

  it("creates drafts in the account without storing an edit key", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({
      [MINE]: () => json({ items: [] }),
      [EDITABLE]: () => json(list),
      "POST /api/lab/drafts": () => json({ draft: owned, token: null }, 201),
      [`GET /api/lab/drafts/${draft.id}`]: () => json(owned),
    });
    renderApp("/lab", { session: signedIn() });
    await user.click(await screen.findByRole("button", { name: "New blank puzzle" }));
    expect(await screen.findByRole("heading", { level: 1, name: draft.content.title })).toBeInTheDocument();
    expect(loadKeys()).toEqual([]);
    expect(requests.find((r) => r.method === "POST")!.headers["X-CSRF-Token"]).toBe(CSRF);
    // The editor opened it through the session, with no edit key header.
    expect(requests.find((r) => r.method === "GET" && r.url.endsWith(draft.id))!.headers).not.toHaveProperty("X-Lab-Token");
  });

  it("tells anonymous visitors to sign in for drafts that are not in this browser", async () => {
    mockApi({});
    renderApp(`/lab/${draft.id}`);
    expect(await screen.findByRole("alert")).toHaveTextContent(/If the draft belongs to your account, sign in/);
    expect(within(screen.getByRole("alert")).getByRole("link", { name: "Sign in" })).toHaveAttribute(
      "href",
      `/signin?next=${encodeURIComponent(`/lab/${draft.id}`)}`,
    );
  });
});

describe("Unpublishing your own puzzle", () => {
  const live = { ...owned, published_slug: "garden-draft", published_version: 1, published_live: true };
  const UNPUBLISH = "POST /api/lab/published/garden-draft/unpublish";
  const open = async () => {
    renderApp(`/lab/${draft.id}`, { session: signedIn() });
    await screen.findByRole("heading", { level: 1, name: draft.content.title });
    await userEvent.setup().click(screen.getByRole("tab", { name: "Publish" }));
  };

  it("asks for confirmation, sends the CSRF token, and shows the puzzle as unpublished", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({
      [`GET /api/lab/drafts/${draft.id}`]: [() => json(live), () => json({ ...live, published_live: false })],
      [UNPUBLISH]: () =>
        json({ slug: "garden-draft", outcome: "unpublished", message: "Unpublished. It no longer appears in the Arena; publish the draft again to restore it." }),
    });
    await open();
    expect(screen.getByRole("link", { name: "garden-draft" })).toHaveAttribute("href", "/arena/garden-draft");
    await user.click(screen.getByRole("button", { name: "Unpublish" }));
    const dialog = screen.getByRole("alertdialog", { name: "Unpublish puzzle" });
    expect(dialog).toHaveTextContent("Nothing is deleted");
    expect(requests.some((r) => r.url.endsWith("/unpublish"))).toBe(false); // not before confirming
    await user.click(within(dialog).getByRole("button", { name: "Unpublish" }));
    expect(await screen.findByText(/It no longer appears in the Arena/)).toBeInTheDocument();
    expect(requests.find((r) => r.url.endsWith("/unpublish"))!.headers["X-CSRF-Token"]).toBe(CSRF);
    expect(screen.getByText("Unpublished")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Unpublish" })).not.toBeInTheDocument();
  });

  it("does nothing when cancelled", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({ [`GET /api/lab/drafts/${draft.id}`]: () => json(live) });
    await open();
    await user.click(screen.getByRole("button", { name: "Unpublish" }));
    await user.click(within(screen.getByRole("alertdialog", { name: "Unpublish puzzle" })).getByRole("button", { name: "Cancel" }));
    expect(requests.some((r) => r.url.endsWith("/unpublish"))).toBe(false);
  });

  it("explains a refusal and says the puzzle is still published", async () => {
    const user = userEvent.setup();
    mockApi({
      [`GET /api/lab/drafts/${draft.id}`]: () => json(live),
      [UNPUBLISH]: () => apiError(404, "puzzle_not_found", "No published puzzle of yours has that name."),
    });
    await open();
    await user.click(screen.getByRole("button", { name: "Unpublish" }));
    await user.click(within(screen.getByRole("alertdialog", { name: "Unpublish puzzle" })).getByRole("button", { name: "Unpublish" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No published puzzle of yours has that name.");
    expect(alert).toHaveTextContent("It is still published.");
  });

  it("offers no unpublish button for drafts opened with an edit key", async () => {
    rememberKey({ id: draft.id, token: "key-1" });
    mockApi({ [`GET /api/lab/drafts/${draft.id}`]: () => json({ ...live, access: "edit_key" }) });
    renderApp(`/lab/${draft.id}`);
    await screen.findByRole("heading", { level: 1, name: draft.content.title });
    await userEvent.setup().click(screen.getByRole("tab", { name: "Publish" }));
    expect(screen.getByRole("link", { name: "garden-draft" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Unpublish" })).not.toBeInTheDocument();
  });
});

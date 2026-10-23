import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import dashboard from "../../test/fixtures/account/dashboard.json";
import { CSRF, renderApp, signedIn, TEST_USER } from "../../test/helpers";
import { apiError, json, mockApi } from "../../test/mockApi";

const DASHBOARD = "GET /api/me/progress";

describe("Account dashboard", () => {
  it("asks anonymous visitors to sign in instead of showing anything private", () => {
    const { requests } = mockApi({});
    renderApp("/account");
    expect(screen.getByRole("heading", { name: "Sign in to see your account" })).toBeInTheDocument();
    expect(within(screen.getByRole("main")).getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/signin?next=%2Faccount");
    expect(requests).toHaveLength(0);
  });

  it("shows loading, then the player's real progress with ways to resume", async () => {
    mockApi({ [DASHBOARD]: () => json(dashboard) });
    renderApp("/account", { session: signedIn() });
    expect(screen.getByRole("status")).toHaveTextContent("Loading your progress…");
    const cont = await screen.findByRole("region", { name: "Continue where you left off" });
    expect(within(cont).getByText("The Garden Party")).toBeInTheDocument();
    expect(within(cont).getByRole("link", { name: "Resume The Garden Party" })).toHaveAttribute("href", "/arena/garden-party");
    expect(within(cont).queryByText("The Wexcombe Sapphire")).not.toBeInTheDocument(); // solved, so not unfinished

    const cases = screen.getByRole("region", { name: "Detective cases" });
    expect(within(cases).getByText("Solved")).toBeInTheDocument();
    expect(within(cases).getByRole("link", { name: "Open The Wexcombe Sapphire" })).toHaveAttribute("href", "/cases/wexcombe-sapphire");
    const arena = screen.getByRole("region", { name: "Arena puzzles" });
    expect(within(arena).getByText(/1 \/ 6 placed · 1 checks/)).toBeInTheDocument();
    expect(screen.getByText("Completed").nextSibling).toHaveTextContent("1");
    expect(screen.getByText("Unfinished").nextSibling).toHaveTextContent("1");
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/account/settings");
    expect(screen.getByRole("link", { name: "Your Lab drafts" })).toHaveAttribute("href", "/lab");
  });

  it("has an honest empty state", async () => {
    mockApi({ [DASHBOARD]: () => json({ arena: [], cases: [] }) });
    renderApp("/account", { session: signedIn() });
    expect(await screen.findByText(/Nothing saved yet/)).toBeInTheDocument();
    expect(screen.queryByText("Completed")).not.toBeInTheDocument();
  });

  it("reports errors and retries", async () => {
    const user = userEvent.setup();
    mockApi({ [DASHBOARD]: [() => apiError(503, "database_unavailable", "The database is down."), () => json(dashboard)] });
    renderApp("/account", { session: signedIn() });
    expect(await screen.findByRole("alert")).toHaveTextContent("The database is down.");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("region", { name: "Arena puzzles" })).toBeInTheDocument();
  });

  it("marks progress on an older version as kept but not resumable", async () => {
    const old = { ...dashboard.arena[0]!, current_version: 2, is_current: false };
    mockApi({ [DASHBOARD]: () => json({ arena: [old], cases: [] }) });
    renderApp("/account", { session: signedIn() });
    expect(await screen.findByText(/Updated to version 2 since you played/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Resume/ })).not.toBeInTheDocument();
  });
});

describe("Account settings", () => {
  it("shows the profile and saves a new display name with the CSRF token", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({ "PATCH /api/account": () => json({ ...TEST_USER, display_name: "Ada L." }) });
    renderApp("/account/settings", { session: signedIn() });
    expect(screen.getByText(TEST_USER.email)).toBeInTheDocument();
    const name = screen.getByLabelText("Display name");
    await user.clear(name);
    await user.type(name, "Ada L.");
    await user.click(screen.getByRole("button", { name: "Save display name" }));
    expect(await screen.findByText("Display name saved.")).toBeInTheDocument();
    expect(requests[0]!.headers["X-CSRF-Token"]).toBe(CSRF);
    expect(requests[0]!.body).toEqual({ display_name: "Ada L." });
  });

  it("shows server field errors for the display name", async () => {
    const user = userEvent.setup();
    mockApi({
      "PATCH /api/account": () =>
        apiError(422, "validation_error", "Please correct the highlighted fields.", [
          { loc: ["body", "display_name"], msg: "Use at most 60 characters.", type: "value_error" },
        ]),
    });
    renderApp("/account/settings", { session: signedIn() });
    await user.type(screen.getByLabelText("Display name"), "x");
    await user.click(screen.getByRole("button", { name: "Save display name" }));
    await waitFor(() => expect(screen.getByLabelText("Display name")).toHaveAccessibleDescription("Use at most 60 characters."));
  });

  it("changes the password and switches to the new session's CSRF token", async () => {
    const user = userEvent.setup();
    const next = { ...signedIn(), csrf_token: "d".repeat(64) };
    const { requests } = mockApi({
      "POST /api/account/password": [
        () =>
          apiError(422, "validation_error", "Please correct the highlighted fields.", [
            { loc: ["body", "current_password"], msg: "That password is not correct.", type: "value_error" },
          ]),
        () => json(next),
      ],
      "POST /api/account/sessions/revoke-others": () => json({ revoked: 0 }),
    });
    renderApp("/account/settings", { session: signedIn() });
    await user.type(screen.getByLabelText("Current password"), "wrong one");
    await user.type(screen.getByLabelText("New password"), "brand new password");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText("That password is not correct.")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Current password"));
    await user.type(screen.getByLabelText("Current password"), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText(/Password changed/)).toBeInTheDocument();
    expect(screen.getByLabelText("Current password")).toHaveValue(""); // not kept in the form
    await user.click(screen.getByRole("button", { name: "Sign out other devices" }));
    expect(await screen.findByText("You were not signed in anywhere else.")).toBeInTheDocument();
    expect(requests.at(-1)!.headers["X-CSRF-Token"]).toBe("d".repeat(64));
  });

  it("deletes the account only after the password and the typed confirmation", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({
      "POST /api/account/delete": () => new Response(null, { status: 204 }),
      "GET /api/health": () => json({}),
    });
    renderApp("/account/settings", { session: signedIn() });
    expect(screen.getByText(/permanently removes your email address/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Delete my account…" }));
    const confirm = screen.getByRole("button", { name: "Permanently delete my account" });
    expect(confirm).toBeDisabled();
    await user.type(screen.getByLabelText("Your password"), "correct horse battery");
    expect(confirm).toBeDisabled();
    await user.type(screen.getByLabelText(/to confirm/), "delete my account");
    expect(confirm).toBeEnabled();
    await user.click(confirm);
    expect(await screen.findByRole("heading", { level: 1, name: "Mystery Engine" })).toBeInTheDocument();
    expect(requests.find((r) => r.url === "/api/account/delete")!.body).toEqual({
      password: "correct horse battery",
      confirm: "delete my account",
    });
    expect(within(screen.getByRole("navigation", { name: "Account" })).getByRole("link", { name: "Sign in" })).toBeInTheDocument();
  });
});

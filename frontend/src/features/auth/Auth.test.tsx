import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import session from "../../test/fixtures/account/session.json";
import dashboard from "../../test/fixtures/account/dashboard.json";
import { CSRF, renderApp, signedIn, TEST_USER } from "../../test/helpers";
import { apiError, json, mockApi } from "../../test/mockApi";
import { safeNext } from "./forms";

const SESSION = "GET /api/auth/session";
const LOGIN = "POST /api/auth/login";
const REGISTER = "POST /api/auth/register";
const DASHBOARD = "GET /api/me/progress";
const accountNav = () => screen.getByRole("navigation", { name: "Account" });

describe("Authentication state", () => {
  it("asks the server on start and shows the account entry when signed in", async () => {
    const { requests } = mockApi({ [SESSION]: () => json(session) });
    renderApp("/", { session: "fetch" });
    expect(await within(accountNav()).findByRole("link", { name: "Account" })).toHaveAttribute("href", "/account");
    expect(requests.map((r) => `${r.method} ${r.url}`)).toContain(SESSION);
    expect(requests[0]!.headers).not.toHaveProperty("X-CSRF-Token");
  });

  it("shows sign-in when the server says the browser is anonymous", async () => {
    mockApi({ [SESSION]: () => json({ authenticated: false, user: null, csrf_token: null, expires_at: null }) });
    renderApp("/arena-nowhere", { session: "fetch" });
    expect(await within(accountNav()).findByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/signin?next=%2Farena-nowhere");
  });

  it("treats an unreachable session check as signed out and offers to check again", async () => {
    const user = userEvent.setup();
    mockApi({ [SESSION]: [() => new TypeError("Failed to fetch"), () => json(session)], [DASHBOARD]: () => json(dashboard) });
    renderApp("/account", { session: "fetch" });
    expect(await screen.findByText(/could not be reached to check your session/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Check again" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Ada" })).toBeInTheDocument();
  });

  it("drops private state when the server reports the session has ended", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /api/account": () => json(TEST_USER),
      "PATCH /api/account": () => apiError(401, "not_authenticated", "Sign in to continue."),
    });
    renderApp("/account/settings", { session: signedIn() });
    const name = await screen.findByLabelText("Display name");
    await user.clear(name);
    await user.type(name, "Ada L.");
    await user.click(screen.getByRole("button", { name: "Save display name" }));
    expect(await screen.findByText(/Your session has ended/)).toBeInTheDocument();
    expect(within(accountNav()).getByRole("link", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.queryByText(TEST_USER.email)).not.toBeInTheDocument(); // private page replaced
  });
});

describe("Sign in", () => {
  it("signs in through the server, then goes where the player was headed", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({ [LOGIN]: () => json(session), "GET /api/arena/puzzles?limit=50": () => json({ items: [], total: 0, limit: 50, offset: 0 }) });
    renderApp("/signin?next=%2Farena");
    await user.type(screen.getByLabelText("Email address"), "ada@example.test");
    await user.type(screen.getByLabelText("Password"), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Choose a case file" })).toBeInTheDocument();
    expect(requests.find((r) => r.url === "/api/auth/login")!.body).toEqual({ email: "ada@example.test", password: "correct horse battery" });
    expect(within(accountNav()).getByRole("link", { name: "Account" })).toBeInTheDocument();
  });

  it("reports wrong credentials and stays signed out", async () => {
    const user = userEvent.setup();
    mockApi({ [LOGIN]: () => apiError(401, "invalid_credentials", "The email address or password is incorrect.") });
    renderApp("/signin");
    await user.type(screen.getByLabelText("Email address"), "ada@example.test");
    await user.type(screen.getByLabelText("Password"), "wrong password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The email address or password is incorrect.");
    expect(within(accountNav()).getByRole("link", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
  });

  it("checks required fields before sending anything", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({});
    renderApp("/signin");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(screen.getByLabelText("Email address")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Email address")).toHaveAccessibleDescription("Enter your email address.");
    expect(screen.getByLabelText("Password")).toHaveAccessibleDescription("Enter your password.");
    expect(requests).toHaveLength(0);
  });

  it("sends one request even if the button is pressed repeatedly", async () => {
    const user = userEvent.setup();
    let release!: () => void;
    const { requests } = mockApi({
      [LOGIN]: () => new Promise<Response>((resolve) => (release = () => resolve(json(session)))),
      [DASHBOARD]: () => json(dashboard),
    });
    renderApp("/signin");
    await user.type(screen.getByLabelText("Email address"), "ada@example.test");
    await user.type(screen.getByLabelText("Password"), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    const busy = screen.getByRole("button", { name: "Signing in…" });
    expect(busy).toBeDisabled();
    await user.click(busy);
    expect(requests.filter((r) => r.url === "/api/auth/login")).toHaveLength(1);
    // Not shown as signed in until the server answers.
    expect(within(accountNav()).getByRole("link", { name: "Sign in" })).toBeInTheDocument();
    release();
    expect(await screen.findByRole("heading", { level: 1, name: "Ada" })).toBeInTheDocument();
  });

  it("can show the password while typing", async () => {
    const user = userEvent.setup();
    mockApi({});
    renderApp("/signin");
    const password = screen.getByLabelText("Password");
    expect(password).toHaveAttribute("type", "password");
    await user.click(screen.getByLabelText("Show password"));
    expect(password).toHaveAttribute("type", "text");
  });

  it("links sign-in and registration both ways", () => {
    mockApi({});
    renderApp("/signin?next=%2Fcases");
    expect(screen.getByRole("link", { name: "Create an account" })).toHaveAttribute("href", "/register?next=%2Fcases");
  });

  it("only returns to paths on this site", () => {
    expect(safeNext("/arena/garden-party")).toBe("/arena/garden-party");
    for (const bad of ["//evil.example", "https://evil.example", "javascript:alert(1)", "/\\evil", null, ""]) {
      expect(safeNext(bad)).toBe("/account");
    }
  });
});

describe("Registration", () => {
  it("shows the server's field-level errors", async () => {
    const user = userEvent.setup();
    mockApi({
      [REGISTER]: () =>
        apiError(409, "email_unavailable", "This email address cannot be used to register. If you already have an account, sign in.", [
          { loc: ["body", "email"], msg: "This email address cannot be used to register.", type: "value_error" },
        ]),
    });
    renderApp("/register");
    await user.type(screen.getByLabelText("Email address"), "ada@example.test");
    await user.type(screen.getByLabelText("Display name"), "Ada");
    await user.type(screen.getByLabelText("Password"), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/cannot be used to register/);
    expect(screen.getByLabelText("Email address")).toHaveAttribute("aria-invalid", "true");
  });

  it("checks fields locally first, then creates the account and signs in", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({ [REGISTER]: () => json(session, 201), [DASHBOARD]: () => json(dashboard) });
    renderApp("/register");
    await user.type(screen.getByLabelText("Email address"), "not-an-email");
    await user.type(screen.getByLabelText("Password"), "short");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByLabelText("Email address")).toHaveAccessibleDescription(/valid email address/);
    expect(screen.getByLabelText("Display name")).toHaveAccessibleDescription(/Enter a display name/);
    expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(/Use at least 10 characters/);
    expect(requests).toHaveLength(0);

    await user.clear(screen.getByLabelText("Email address"));
    await user.type(screen.getByLabelText("Email address"), "ada@example.test");
    await user.type(screen.getByLabelText("Display name"), "Ada");
    await user.type(screen.getByLabelText("Password"), " and a longer tail");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Ada" })).toBeInTheDocument();
    expect(requests[0]!.body).toEqual({ email: "ada@example.test", display_name: "Ada", password: "short and a longer tail" });
  });
});

describe("Sign out", () => {
  it("revokes the session on the server, with the CSRF token, before showing signed out", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({
      [DASHBOARD]: () => json(dashboard),
      "POST /api/auth/logout": () => new Response(null, { status: 204 }),
      "GET /api/arena/puzzles?limit=50": () => json({ items: [], total: 0, limit: 50, offset: 0 }),
    });
    renderApp("/account", { session: signedIn() });
    await user.click(await screen.findByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(within(accountNav()).getByRole("link", { name: "Sign in" })).toBeInTheDocument());
    const logout = requests.find((r) => r.url === "/api/auth/logout")!;
    expect(logout.headers["X-CSRF-Token"]).toBe(CSRF);
    expect(await screen.findByRole("heading", { level: 1, name: "Mystery Engine" })).toBeInTheDocument();
  });

  it("shows a different user only their own data on a shared browser", async () => {
    const user = userEvent.setup();
    const bob = { ...signedIn({ ...TEST_USER, id: "b0b00000-0000-4000-8000-000000000000", email: "bob@example.test", display_name: "Bob" }), csrf_token: "b".repeat(64) };
    mockApi({
      [DASHBOARD]: [() => json(dashboard), () => json({ arena: [], cases: [] })],
      "POST /api/auth/logout": () => new Response(null, { status: 204 }),
      [LOGIN]: () => json(bob),
      "GET /api/health": () => json({}),
    });
    const { router } = renderApp("/account", { session: signedIn() });
    expect((await screen.findAllByText("The Garden Party")).length).toBeGreaterThan(0);
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(within(accountNav()).getByRole("link", { name: "Sign in" })).toBeInTheDocument());
    await router.navigate("/signin?next=%2Faccount");
    await user.type(await screen.findByLabelText("Email address"), "bob@example.test");
    await user.type(screen.getByLabelText("Password"), "bob's long password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Bob" })).toBeInTheDocument();
    expect(await screen.findByText(/Nothing saved yet/)).toBeInTheDocument();
    expect(screen.queryByText("The Garden Party")).not.toBeInTheDocument();
    expect(screen.queryByText(TEST_USER.email)).not.toBeInTheDocument();
  });

  it("says so when signing out fails, and stays signed in", async () => {
    const user = userEvent.setup();
    mockApi({ [DASHBOARD]: () => json(dashboard), "POST /api/auth/logout": () => new TypeError("Failed to fetch") });
    renderApp("/account", { session: signedIn() });
    await user.click(await screen.findByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/could not be reached/);
    expect(within(accountNav()).getByRole("link", { name: "Account" })).toBeInTheDocument();
  });
});

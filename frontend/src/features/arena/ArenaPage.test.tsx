import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import gardenParty from "../../test/fixtures/arena/garden-party.json";
import list from "../../test/fixtures/arena/list.json";
import { renderApp } from "../../test/helpers";
import { apiError, json, mockApi } from "../../test/mockApi";

const LIST = "GET /api/arena/puzzles?limit=50";

describe("Arena list", () => {
  it("shows a loading state, then the published puzzles from the API", async () => {
    let release!: () => void;
    mockApi({ [LIST]: () => new Promise<Response>((r) => (release = () => r(json(list)))) });

    renderApp("/arena");
    expect(screen.getByRole("status")).toHaveTextContent("Loading puzzles");

    release();
    const region = screen.getByRole("region", { name: "Available puzzles" });
    await within(region).findByRole("heading", { name: "The Garden Party" });
    const items = within(region).getAllByRole("listitem");
    expect(items).toHaveLength(list.items.length);
    expect(within(items[0]!).getByRole("heading", { name: "The Garden Party" })).toBeInTheDocument();
    expect(items[0]).toHaveTextContent("easy");
    expect(items[0]).toHaveTextContent("Logic grid · 3 x 3 · 4 clues");
    expect(items[2]).toHaveTextContent("Truth & lies");
    expect(screen.getByRole("link", { name: /The Midnight Race/ })).toHaveAttribute("href", "/arena/midnight-race");
  });

  it("shows an error with a working retry", async () => {
    const user = userEvent.setup();
    const { requests } = mockApi({ [LIST]: [() => new TypeError("Failed to fetch"), () => json(list)] });

    renderApp("/arena");
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be reached");

    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "The Garden Party" })).toBeInTheDocument();
    expect(requests).toHaveLength(2);
  });

  it("shows the server's error message", async () => {
    mockApi({ [LIST]: () => apiError(503, "database_unavailable", "The database is temporarily unavailable.") });
    renderApp("/arena");
    expect(await screen.findByRole("alert")).toHaveTextContent("The database is temporarily unavailable.");
  });

  it("has an empty state", async () => {
    mockApi({ [LIST]: () => json({ items: [], total: 0, limit: 50, offset: 0 }) });
    renderApp("/arena");
    expect(await screen.findByText(/No puzzles have been published yet/)).toBeInTheDocument();
  });

  it("opens a puzzle when one is selected", async () => {
    const user = userEvent.setup();
    mockApi({ [LIST]: () => json(list), "GET /api/arena/puzzles/garden-party": () => json(gardenParty) });

    renderApp("/arena");
    await user.click(await screen.findByRole("link", { name: /The Garden Party/ }));
    expect(await screen.findByRole("heading", { level: 1, name: "The Garden Party" })).toBeInTheDocument();
  });
});

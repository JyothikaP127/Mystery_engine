import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import arenaList from "../test/fixtures/arena/list.json";
import caseList from "../test/fixtures/cases/list.json";
import { healthReport, jsonResponse, mockFetch, renderApp } from "../test/helpers";
import { json, mockApi } from "../test/mockApi";

describe("App shell", () => {
  it("renders the title, description, and planned experiences", async () => {
    mockApi({ "GET /api/arena/puzzles?limit=50": () => json(arenaList), "GET /api/cases?limit=50": () => json(caseList) });

    renderApp();

    expect(screen.getByRole("heading", { level: 1, name: "EnigmaVerse" })).toBeInTheDocument();
    expect(screen.getByText("Think deeper. Follow the clues. Solve the impossible.")).toBeInTheDocument();
    expect(screen.getByText(/every solution is proven/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "EnigmaVerse" })).toHaveAttribute("href", "/"); // the header brand
    for (const name of ["Logic Puzzle Arena", "Detective Cases", "Mystery Lab"]) {
      expect(screen.getByRole("heading", { level: 3, name })).toBeInTheDocument();
    }
    // All three experiences are available from the home page.
    expect(screen.getByRole("link", { name: "Open the Arena →" })).toHaveAttribute("href", "/arena");
    expect(screen.getByRole("link", { name: "Open the case files →" })).toHaveAttribute("href", "/cases");
    expect(screen.getByRole("link", { name: "Open the Lab →" })).toHaveAttribute("href", "/lab");
    expect(screen.queryByText(/Coming in Phase/)).not.toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Main" })).toHaveTextContent("HomeArenaCasesLab");
    expect(await screen.findByRole("heading", { level: 3, name: arenaList.items[0]!.title })).toBeInTheDocument();
  });

  it("keeps the diagnostics on their own page", async () => {
    mockFetch(jsonResponse(healthReport()));

    renderApp("/status");

    expect(screen.getByRole("heading", { level: 1, name: "Service status" })).toBeInTheDocument();
    expect(await screen.findByText("All systems operational")).toBeInTheDocument();
  });

  it("shows a not-found page for unknown routes", () => {
    mockFetch();

    renderApp("/no-such-case");

    expect(screen.getByRole("heading", { name: "This lead goes nowhere." })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Return to the start" })).toHaveAttribute("href", "/");
  });
});

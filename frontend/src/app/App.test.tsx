import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { healthReport, jsonResponse, mockFetch, renderApp } from "../test/helpers";

describe("App shell", () => {
  it("renders the title, description, and planned experiences", async () => {
    mockFetch(jsonResponse(healthReport()));

    renderApp();

    expect(screen.getByRole("heading", { level: 1, name: "Mystery Engine" })).toBeInTheDocument();
    expect(screen.getByText(/every solution is proven/i)).toBeInTheDocument();
    for (const name of ["Logic Puzzle Arena", "Detective Mysteries", "Mystery Lab"]) {
      expect(screen.getByRole("heading", { level: 3, name })).toBeInTheDocument();
    }
    // Planned features are labelled as not yet available.
    expect(screen.getAllByText(/Coming in Phase/)).toHaveLength(3);
    expect(await screen.findByText("All systems operational")).toBeInTheDocument();
  });

  it("shows a not-found page for unknown routes", () => {
    mockFetch();

    renderApp("/no-such-case");

    expect(screen.getByRole("heading", { name: "This lead goes nowhere." })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Return to the start" })).toHaveAttribute("href", "/");
  });
});

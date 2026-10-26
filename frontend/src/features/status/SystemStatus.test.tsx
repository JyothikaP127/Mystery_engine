import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { healthReport, jsonResponse, mockFetch, renderApp } from "../../test/helpers";

function statusSection() {
  return screen.getByRole("region", { name: "System status" });
}

describe("System status", () => {
  it("shows a loading state while the health check is in flight", async () => {
    let resolve!: (r: Response) => void;
    mockFetch(new Promise<Response>((r) => (resolve = r)));

    renderApp("/status");

    const section = statusSection();
    expect(section).toHaveAttribute("aria-busy", "true");
    expect(within(section).getByRole("status")).toHaveTextContent("Checking…");
    expect(within(section).getByRole("button", { name: "Checking…" })).toBeDisabled();

    resolve(jsonResponse(healthReport()));
    expect(await within(section).findByText("All systems operational")).toBeInTheDocument();
    expect(section).toHaveAttribute("aria-busy", "false");
  });

  it("calls the real health endpoint and shows a healthy report", async () => {
    const fetchMock = mockFetch(jsonResponse(healthReport()));

    renderApp("/status");

    const section = statusSection();
    expect(await within(section).findByText("All systems operational")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/health");

    expect(within(section).getByText("Connected")).toBeInTheDocument();
    expect(within(section).getByText("0001")).toBeInTheDocument();
    expect(within(section).getByText("2.4 ms")).toBeInTheDocument();
    expect(within(section).queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows a degraded state when the API is up but the database is down", async () => {
    mockFetch(
      jsonResponse(
        healthReport({
          status: "degraded",
          database: {
            status: "unavailable",
            latency_ms: null,
            migration_revision: null,
            detail: "The database could not be reached.",
          },
        }),
        503,
      ),
    );

    renderApp("/status");

    const section = statusSection();
    expect(await within(section).findByText("Database unavailable")).toBeInTheDocument();
    expect(within(section).getByText("Responding")).toBeInTheDocument();
    expect(within(section).getByText("Unavailable")).toBeInTheDocument();
    expect(within(section).getByRole("alert")).toHaveTextContent("The database could not be reached.");
  });

  it("warns when the database is connected but migrations are missing", async () => {
    mockFetch(
      jsonResponse(
        healthReport({
          database: {
            status: "ok",
            latency_ms: 1,
            migration_revision: null,
            detail: "Connected, but no migrations have been applied.",
          },
        }),
      ),
    );

    renderApp("/status");

    expect(await screen.findByText("Not applied")).toBeInTheDocument();
  });

  it("shows an error when the backend is unreachable", async () => {
    mockFetch(new TypeError("Failed to fetch"));

    renderApp("/status");

    const section = statusSection();
    expect(await within(section).findByText("API unreachable")).toBeInTheDocument();
    expect(within(section).getByRole("alert")).toHaveTextContent("could not be reached");
    expect(within(section).queryByText("Connected")).not.toBeInTheDocument();
  });

  it("treats an unexpected response (e.g. a proxy error page) as unreachable", async () => {
    mockFetch(new Response("<html>Bad gateway</html>", { status: 502 }));

    renderApp("/status");

    expect(await screen.findByText("API unreachable")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("HTTP 502");
  });

  it("does not trust a 200 response that is not a health report", async () => {
    mockFetch(jsonResponse({ hello: "world" }));

    renderApp("/status");

    expect(await screen.findByText("API unreachable")).toBeInTheDocument();
  });

  it("retries the health check and recovers", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(new TypeError("Failed to fetch"), jsonResponse(healthReport()));

    renderApp("/status");

    const section = statusSection();
    expect(await within(section).findByText("API unreachable")).toBeInTheDocument();

    await user.click(within(section).getByRole("button", { name: "Check again" }));

    expect(await within(section).findByText("All systems operational")).toBeInTheDocument();
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(within(section).queryByRole("alert")).not.toBeInTheDocument();
  });
});

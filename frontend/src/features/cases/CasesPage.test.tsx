import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import list from "../../test/fixtures/cases/list.json";
import wexcombe from "../../test/fixtures/cases/wexcombe-sapphire.json";
import { renderApp } from "../../test/helpers";
import { apiError, json, mockApi } from "../../test/mockApi";

const LIST = "GET /api/cases?limit=50";

describe("Case list", () => {
  it("loads published cases from the API", async () => {
    let release!: () => void;
    mockApi({ [LIST]: () => new Promise<Response>((r) => (release = () => r(json(list)))) });
    renderApp("/cases");
    expect(screen.getByRole("status")).toHaveTextContent("Loading case files");
    release();
    const region = screen.getByRole("region", { name: "Available cases" });
    await within(region).findByRole("heading", { name: "The Wexcombe Sapphire" });
    const items = within(region).getAllByRole("listitem");
    expect(items).toHaveLength(list.items.length);
    const wexcombe = items.find((i) => within(i).queryByRole("heading", { name: "The Wexcombe Sapphire" }))!;
    expect(wexcombe).toHaveTextContent("Country house");
    expect(wexcombe).toHaveTextContent("4 suspects · 8 evidence items (6 key) · 6 timeline events");
    expect(within(region).getByRole("link", { name: /Silence at Halvard Station/ })).toHaveAttribute("href", "/cases/halvard-station");
  });

  it("retries after an error", async () => {
    const user = userEvent.setup();
    mockApi({ [LIST]: [() => apiError(503, "database_unavailable", "The database is temporarily unavailable."), () => json(list)] });
    renderApp("/cases");
    expect(await screen.findByRole("alert")).toHaveTextContent("temporarily unavailable");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "The Marlow Ledger" })).toBeInTheDocument();
  });

  it("has an empty state", async () => {
    mockApi({ [LIST]: () => json({ items: [], total: 0, limit: 50, offset: 0 }) });
    renderApp("/cases");
    expect(await screen.findByText(/No cases have been published yet/)).toBeInTheDocument();
  });

  it("opens a case", async () => {
    const user = userEvent.setup();
    mockApi({ [LIST]: () => json(list), "GET /api/cases/wexcombe-sapphire": () => json(wexcombe) });
    renderApp("/cases");
    await user.click(await screen.findByRole("link", { name: /The Wexcombe Sapphire/ }));
    expect(await screen.findByRole("heading", { level: 1, name: "The Wexcombe Sapphire" })).toBeInTheDocument();
  });
});

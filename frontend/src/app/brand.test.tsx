import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import indexHtml from "../../index.html?raw";
import manifestText from "../../public/manifest.webmanifest?raw";
import arenaList from "../test/fixtures/arena/list.json";
import puzzle from "../test/fixtures/arena/garden-party.json";
import { renderApp } from "../test/helpers";
import { json, mockApi } from "../test/mockApi";
import { BRAND, HOME_TITLE } from "./brand";

const page = new DOMParser().parseFromString(indexHtml, "text/html");
const meta = (selector: string) => page.querySelector(selector)?.getAttribute("content");
const href = (selector: string) => page.querySelector(selector)?.getAttribute("href");

describe("Brand metadata", () => {
  it("index.html carries the same title and description as the app", () => {
    expect(page.title).toBe(HOME_TITLE);
    expect(meta('meta[name="description"]')).toBe(BRAND.description);
    expect(meta('meta[property="og:title"]')).toBe(HOME_TITLE);
    expect(meta('meta[property="og:description"]')).toBe(BRAND.description);
    expect(meta('meta[property="og:site_name"]')).toBe(BRAND.name);
    expect(meta('meta[property="og:image"]')).toMatch(/^https:\/\/.+\/og-image\.png$/);
    expect(href('link[rel="icon"][type="image/svg+xml"]')).toBe("/favicon.svg");
    expect(href('link[rel="apple-touch-icon"]')).toBe("/apple-touch-icon.png");
    expect(href('link[rel="manifest"]')).toBe("/manifest.webmanifest");
    expect(indexHtml).not.toMatch(/Mystery Engine/i);
  });

  it("the web app manifest names the site and uses the theme colour", () => {
    const manifest = JSON.parse(manifestText) as { name: string; short_name: string; theme_color: string; icons: { src: string }[] };
    expect(manifest.name).toBe(BRAND.name);
    expect(manifest.short_name).toBe(BRAND.name);
    expect(manifest.theme_color).toBe(meta('meta[name="theme-color"]'));
    expect(manifest.icons.map((i) => i.src)).toEqual(["/favicon.svg", "/icon-192.png", "/icon-512.png"]);
  });
});

describe("Browser-tab titles", () => {
  it.each([
    ["/", HOME_TITLE],
    ["/arena", "Logic Puzzle Arena · EnigmaVerse"],
    ["/cases", "Detective Cases · EnigmaVerse"],
    ["/lab", "Mystery Lab · EnigmaVerse"],
    ["/signin", "Sign in · EnigmaVerse"],
    ["/register", "Create an account · EnigmaVerse"],
    ["/account", "Sign in · EnigmaVerse"],
    ["/status", "Service status · EnigmaVerse"],
    ["/no-such-page", "Page not found · EnigmaVerse"],
  ])("names %s", async (path, title) => {
    mockApi({});
    renderApp(path);
    await waitFor(() => expect(document.title).toBe(title));
  });

  it("names a puzzle once it has loaded", async () => {
    mockApi({ [`GET /api/arena/puzzles/${puzzle.slug}`]: () => json(puzzle), "GET /api/arena/puzzles?limit=50": () => json(arenaList) });
    renderApp(`/arena/${puzzle.slug}`);
    expect(await screen.findByRole("heading", { level: 1, name: puzzle.title })).toBeInTheDocument();
    expect(document.title).toBe(`${puzzle.title} · EnigmaVerse`);
  });

  it("names the Lab when it is switched off", async () => {
    mockApi({});
    renderApp("/lab", { features: { lab: false } });
    await waitFor(() => expect(document.title).toBe("Mystery Lab · EnigmaVerse"));
    expect(screen.getByRole("heading", { level: 1, name: "The Mystery Lab isn't available on this site." })).toBeInTheDocument();
  });
});

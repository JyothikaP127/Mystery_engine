import { describe, expect, it } from "vitest";

import { apiUrl } from "./client";

describe("apiUrl", () => {
  it("uses same-origin paths when no base URL is configured", () => {
    expect(apiUrl("/api/health", "")).toBe("/api/health");
  });

  it("joins a configured base URL without doubled slashes", () => {
    expect(apiUrl("/api/health", "https://api.example.com/")).toBe("https://api.example.com/api/health");
    expect(apiUrl("api/health", "https://api.example.com")).toBe("https://api.example.com/api/health");
  });
});

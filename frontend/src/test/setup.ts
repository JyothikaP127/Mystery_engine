import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

import { setCsrfToken, setUnauthorizedHandler } from "../api/http";

// Waiting longer never changes what a test checks; it only keeps a slow,
// busy machine from failing tests that are correct (saves are debounced).
configure({ asyncUtilTimeout: 5000 });

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  setCsrfToken(null);
  setUnauthorizedHandler(null);
});

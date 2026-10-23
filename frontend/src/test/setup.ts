import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

import { setCsrfToken, setUnauthorizedHandler } from "../api/http";

// Upper bound for findBy*/waitFor. Account progress is saved after a 1.2 s
// pause (SAVE_DELAY_MS), longer than Testing Library's 1 s default, so tests
// that wait for a save need more. It is only a ceiling: passing tests return as
// soon as their condition holds. Tests must not depend on machine speed;
// timing rules themselves are tested with fake timers (useSyncedProgress.test.ts).
configure({ asyncUtilTimeout: 5000 });

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  setCsrfToken(null);
  setUnauthorizedHandler(null);
});

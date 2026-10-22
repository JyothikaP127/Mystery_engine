import { useCallback, useEffect, useState } from "react";

import { fetchHealth, type HealthResult } from "../../api/health";

export type HealthState = { kind: "loading" } | HealthResult;

/** Loads backend health on mount; `retry` checks again. */
export function useHealth() {
  const [state, setState] = useState<HealthState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState({ kind: "loading" });
    fetchHealth(controller.signal)
      .then(setState)
      .catch(() => {
        // Only reached when this effect was cleaned up (request cancelled).
      });
    return () => controller.abort();
  }, [attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { state, retry };
}

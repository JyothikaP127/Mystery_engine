import { apiUrl } from "./client";

export interface HealthReport {
  status: "ok" | "degraded";
  app: { name: string; version: string; environment: string };
  database: {
    status: "ok" | "unavailable";
    latency_ms: number | null;
    migration_revision: string | null;
    detail: string | null;
  };
  /** Optional features of this deployment. Absent from older servers; read defensively. */
  features?: { lab?: unknown; lab_requires_account?: unknown };
  checked_at: string;
}

export type HealthResult =
  /** The API answered with a health report (database may still be down). */
  | { kind: "report"; report: HealthReport }
  /** The API could not be reached, or answered with something unexpected. */
  | { kind: "unreachable"; message: string };

export const UNREACHABLE_MESSAGE =
  "The Mystery Engine API could not be reached. Check that the backend server is running.";

const TIMEOUT_MS = 8000;

function isHealthReport(value: unknown): value is HealthReport {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  const db = v.database as Record<string, unknown> | undefined;
  return (
    (v.status === "ok" || v.status === "degraded") &&
    typeof v.app === "object" &&
    v.app !== null &&
    typeof db === "object" &&
    db !== null &&
    (db.status === "ok" || db.status === "unavailable")
  );
}

/**
 * Asks the backend for its health. Never throws for network or server
 * problems; those become an "unreachable" result the UI can show.
 */
export async function fetchHealth(signal?: AbortSignal): Promise<HealthResult> {
  const timeout = AbortSignal.timeout(TIMEOUT_MS);
  const combined = signal ? AbortSignal.any([signal, timeout]) : timeout;

  let response: Response;
  try {
    response = await fetch(apiUrl("/api/health"), {
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal: combined,
    });
  } catch (error) {
    if (signal?.aborted) throw error; // the caller cancelled; let it handle that
    const timedOut = timeout.aborted;
    return {
      kind: "unreachable",
      message: timedOut ? "The API did not respond in time. Try again shortly." : UNREACHABLE_MESSAGE,
    };
  }

  // 200 = healthy, 503 = API up but database down. Both carry a report.
  if (response.status === 200 || response.status === 503) {
    const body: unknown = await response.json().catch(() => null);
    if (isHealthReport(body)) return { kind: "report", report: body };
  }
  return {
    kind: "unreachable",
    message: `${UNREACHABLE_MESSAGE} (HTTP ${response.status})`,
  };
}

import { useDocumentTitle } from "../app/DocumentTitle";
import { SystemStatus } from "../features/status/SystemStatus";

/** Diagnostics for operators: the live GET /api/health report (linked from the footer). */
export function StatusPage() {
  useDocumentTitle("Service status");
  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:px-6 sm:py-14">
      <p className="font-mono text-xs uppercase tracking-[0.24em] text-brass">Diagnostics</p>
      <h1 className="mt-3 font-display text-4xl text-paper">Service status</h1>
      <p className="mt-3 max-w-prose text-paper-muted">
        The live result of the API's health check: whether the server answers, whether the database is reachable, and
        which schema version it runs.
      </p>
      <div className="mt-8">
        <SystemStatus />
      </div>
    </div>
  );
}

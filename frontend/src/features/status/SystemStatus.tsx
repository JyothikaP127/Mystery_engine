import type { ReactNode } from "react";

import type { HealthReport } from "../../api/health";
import { useHealth, type HealthState } from "./useHealth";

type Tone = "pending" | "ok" | "warn" | "bad";

const toneStyles: Record<Tone, string> = {
  pending: "border-paper/20 text-paper-muted",
  ok: "border-verdigris/50 text-verdigris",
  warn: "border-brass/60 text-brass",
  bad: "border-evidence/60 text-evidence",
};

const toneText: Record<Tone, string> = {
  pending: "text-paper-muted",
  ok: "text-verdigris",
  warn: "text-brass",
  bad: "text-evidence",
};

const toneDot: Record<Tone, string> = {
  pending: "bg-paper-muted animate-pulse",
  ok: "bg-verdigris",
  warn: "bg-brass",
  bad: "bg-evidence",
};

function summarize(state: HealthState): { tone: Tone; label: string } {
  if (state.kind === "loading") return { tone: "pending", label: "Checking…" };
  if (state.kind === "unreachable") return { tone: "bad", label: "API unreachable" };
  return state.report.status === "ok"
    ? { tone: "ok", label: "All systems operational" }
    : { tone: "warn", label: "Database unavailable" };
}

function Row({ label, value, tone }: { label: string; value: ReactNode; tone?: Tone }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-dashed border-paper/10 py-2.5 last:border-b-0">
      <dt className="font-mono text-xs uppercase tracking-[0.14em] text-paper-muted">{label}</dt>
      <dd className={`text-right text-sm ${tone ? toneText[tone] : "text-paper"}`}>{value}</dd>
    </div>
  );
}

function ReportRows({ report }: { report: HealthReport }) {
  const db = report.database;
  const dbOk = db.status === "ok";
  return (
    <>
      <Row label="API" value="Responding" tone="ok" />
      <Row label="Database" value={dbOk ? "Connected" : "Unavailable"} tone={dbOk ? "ok" : "bad"} />
      <Row
        label="Migration"
        value={db.migration_revision ?? (dbOk ? "Not applied" : "—")}
        tone={dbOk && !db.migration_revision ? "warn" : undefined}
      />
      <Row label="Latency" value={db.latency_ms !== null ? `${db.latency_ms} ms` : "—"} />
      <Row label="Environment" value={`${report.app.environment} · v${report.app.version}`} />
      <Row label="Checked" value={new Date(report.checked_at).toLocaleTimeString()} />
    </>
  );
}

export function SystemStatus() {
  const { state, retry } = useHealth();
  const { tone, label } = summarize(state);
  const loading = state.kind === "loading";

  return (
    <section
      aria-labelledby="system-status-heading"
      aria-busy={loading}
      className="relative rounded-sm border border-paper/15 bg-ink-raised/80 p-5 shadow-[0_1px_0_0_rgba(243,237,225,0.06)_inset] sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-mono text-[0.7rem] uppercase tracking-[0.2em] text-brass/80">Case file 000 · Diagnostics</p>
          <h2 id="system-status-heading" className="mt-1 font-display text-2xl text-paper">
            System status
          </h2>
        </div>
        <p
          role="status"
          aria-live="polite"
          className={`inline-flex items-center gap-2 rounded-sm border px-2.5 py-1 font-mono text-xs uppercase tracking-wider ${toneStyles[tone]}`}
        >
          <span aria-hidden="true" className={`h-2 w-2 rounded-full ${toneDot[tone]}`} />
          {label}
        </p>
      </div>

      <div className="mt-5">
        {state.kind === "loading" && (
          <p className="text-sm text-paper-muted">Contacting the backend and checking the database…</p>
        )}

        {state.kind === "unreachable" && (
          <div role="alert" className="border-l-2 border-evidence pl-3 text-sm text-paper">
            <p>{state.message}</p>
            <p className="mt-1 text-paper-muted">
              Start it from <code className="font-mono text-paper">backend/</code> with{" "}
              <code className="font-mono text-paper">uvicorn app.main:create_app --factory --reload</code>.
            </p>
          </div>
        )}

        {state.kind === "report" && (
          <>
            {state.report.database.status !== "ok" && (
              <div role="alert" className="mb-4 border-l-2 border-brass pl-3 text-sm text-paper">
                <p>{state.report.database.detail ?? "The database could not be reached."}</p>
                <p className="mt-1 text-paper-muted">
                  Check that PostgreSQL is running and that <code className="font-mono text-paper">backend/.env</code>{" "}
                  has the right credentials.
                </p>
              </div>
            )}
            <dl>
              <ReportRows report={state.report} />
            </dl>
          </>
        )}
      </div>

      <div className="mt-5 flex justify-end">
        <button
          type="button"
          onClick={retry}
          disabled={loading}
          className="rounded-sm border border-brass/60 px-4 py-2 font-mono text-xs uppercase tracking-[0.16em] text-brass transition hover:bg-brass hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brass disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-transparent disabled:hover:text-brass"
        >
          {loading ? "Checking…" : "Check again"}
        </button>
      </div>
    </section>
  );
}

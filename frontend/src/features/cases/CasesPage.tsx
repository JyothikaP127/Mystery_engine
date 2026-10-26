import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";

import { useDocumentTitle } from "../../app/DocumentTitle";
import { listCases, type CaseList } from "../../api/cases";
import { ApiError } from "../../api/http";
import { secondaryButton } from "../../components/buttons";
import { DifficultyBadge } from "../arena/labels";

type State = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; data: CaseList };

export function CasesPage() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  useDocumentTitle("Detective Cases");

  useEffect(() => {
    const controller = new AbortController();
    setState({ kind: "loading" });
    listCases(controller.signal)
      .then((data) => setState({ kind: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({ kind: "error", message: error instanceof ApiError ? error.message : "The cases could not be loaded." });
      });
    return () => controller.abort();
  }, [attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <p className="font-mono text-xs uppercase tracking-[0.24em] text-brass">Detective Cases</p>
      <h1 className="mt-3 font-display text-4xl text-paper">Open case files</h1>
      <p className="mt-3 max-w-prose text-paper-muted">
        Original fictional cases. Study the suspects, the evidence and the timeline, then make your accusation. Every
        case has been checked by the solver: the evidence points to exactly one account of events.
      </p>

      <section aria-labelledby="case-list-heading" aria-busy={state.kind === "loading"} className="mt-8">
        <h2 id="case-list-heading" className="sr-only">
          Available cases
        </h2>
        {state.kind === "loading" && (
          <p role="status" className="text-paper-muted">
            Loading case files…
          </p>
        )}
        {state.kind === "error" && (
          <div role="alert" className="rounded-sm border border-evidence/50 p-4">
            <p className="text-paper">{state.message}</p>
            <button type="button" onClick={retry} className={`${secondaryButton} mt-3`}>
              Try again
            </button>
          </div>
        )}
        {state.kind === "ready" && state.data.items.length === 0 && (
          <p role="status" className="rounded-sm border border-paper/15 p-4 text-paper-muted">
            No cases have been published yet. Run the seed command on the server to add the starter cases.
          </p>
        )}
        {state.kind === "ready" && state.data.items.length > 0 && (
          <ul className="space-y-4">
            {state.data.items.map((c) => (
              <li key={c.slug}>
                <Link
                  to={`/cases/${c.slug}`}
                  className="group block rounded-sm border border-paper/15 bg-ink-raised/60 p-5 transition hover:border-brass/60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brass"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <DifficultyBadge difficulty={c.difficulty} />
                    <span className="font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">{c.setting}</span>
                  </div>
                  <h3 className="mt-3 font-display text-2xl text-paper group-hover:text-brass">{c.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-paper-muted">{c.summary}</p>
                  <p className="mt-3 font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">
                    {c.suspect_count} suspects · {c.evidence_count} evidence items ({c.key_evidence_count} key) ·{" "}
                    {c.event_count} timeline events
                  </p>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

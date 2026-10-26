import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";

import { useDocumentTitle } from "../../app/DocumentTitle";
import { listPuzzles, type PuzzleList } from "../../api/arena";
import { ApiError } from "../../api/http";
import { DifficultyBadge, typeLabel } from "./labels";

type State = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; data: PuzzleList };

export function ArenaPage() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  useDocumentTitle("Logic Puzzle Arena");

  useEffect(() => {
    const controller = new AbortController();
    setState({ kind: "loading" });
    listPuzzles(controller.signal)
      .then((data) => setState({ kind: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({
          kind: "error",
          message: error instanceof ApiError ? error.message : "The puzzles could not be loaded.",
        });
      });
    return () => controller.abort();
  }, [attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <p className="font-mono text-xs uppercase tracking-[0.24em] text-brass">Logic Puzzle Arena</p>
      <h1 className="mt-3 font-display text-4xl text-paper">Choose a case file</h1>
      <p className="mt-3 max-w-prose text-paper-muted">
        Every puzzle here has been checked by the solver and has exactly one solution. Work it out from the clues.
      </p>

      <section aria-labelledby="puzzle-list-heading" aria-busy={state.kind === "loading"} className="mt-8">
        <h2 id="puzzle-list-heading" className="sr-only">
          Available puzzles
        </h2>

        {state.kind === "loading" && (
          <p role="status" className="text-paper-muted">
            Loading puzzles…
          </p>
        )}

        {state.kind === "error" && (
          <div role="alert" className="rounded-sm border border-evidence/50 p-4">
            <p className="text-paper">{state.message}</p>
            <button
              type="button"
              onClick={retry}
              className="mt-3 rounded-sm border border-brass/60 px-4 py-2 font-mono text-xs uppercase tracking-[0.16em] text-brass hover:bg-brass hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brass"
            >
              Try again
            </button>
          </div>
        )}

        {state.kind === "ready" && state.data.items.length === 0 && (
          <p role="status" className="rounded-sm border border-paper/15 p-4 text-paper-muted">
            No puzzles have been published yet. Run the seed command on the server to add the starter puzzles.
          </p>
        )}

        {state.kind === "ready" && state.data.items.length > 0 && (
          <ul className="grid gap-4 sm:grid-cols-2">
            {state.data.items.map((p) => (
              <li key={p.slug}>
                <Link
                  to={`/arena/${p.slug}`}
                  className="group block h-full rounded-sm border border-paper/15 bg-ink-raised/60 p-5 transition hover:border-brass/60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brass"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <DifficultyBadge difficulty={p.difficulty} />
                    <span className="font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">
                      {typeLabel(p.puzzle_type)} · {p.size_label} · {p.clue_count} clues
                    </span>
                  </div>
                  <h3 className="mt-3 font-display text-xl text-paper group-hover:text-brass">{p.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-paper-muted">{p.summary}</p>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

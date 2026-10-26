import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router";

import { useDocumentTitle } from "../../app/DocumentTitle";
import { checkAnswer, getPuzzle, requestHint, type HintResult, type PuzzleDetail } from "../../api/arena";
import { ApiError } from "../../api/http";
import { getArenaProgress, restartArenaProgress, saveArenaProgress, type ArenaProgressOut } from "../../api/progress";
import { useAuth } from "../auth/AuthProvider";
import { LocalSaveNote, SaveStatus } from "../progress/SaveStatus";
import { useSyncedProgress, type ProgressAdapter } from "../progress/useSyncedProgress";
import {
  applyFact,
  assignmentFrom,
  cellKey,
  gridShape,
  knownFacts,
  progress,
  setMark,
  splitKey,
  type GridShape,
  type MarkValue,
} from "./gridModel";
import { DifficultyBadge, typeLabel } from "./labels";
import { PuzzleGrid } from "./PuzzleGrid";
import { EMPTY_PROGRESS, loadProgress, NOTES_LIMIT, storageKey, useArenaProgress, type ArenaProgress } from "./useArenaProgress";

type LoadState = { kind: "loading" } | { kind: "error"; message: string; notFound: boolean } | { kind: "ready"; puzzle: PuzzleDetail };

const buttonBase =
  "rounded-sm border px-4 py-2 font-mono text-xs uppercase tracking-[0.16em] transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brass disabled:cursor-not-allowed disabled:opacity-40";
const primaryButton = `${buttonBase} border-brass bg-brass text-ink hover:bg-brass/90`;
const secondaryButton = `${buttonBase} border-brass/60 text-brass hover:bg-brass hover:text-ink disabled:hover:bg-transparent disabled:hover:text-brass`;
const quietButton = `${buttonBase} border-paper/20 text-paper-muted hover:border-paper/50 hover:text-paper`;

function message(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

export function PuzzlePage() {
  const { slug = "" } = useParams();
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  useDocumentTitle(state.kind === "ready" ? state.puzzle.title : "Logic Puzzle Arena");

  useEffect(() => {
    const controller = new AbortController();
    setState({ kind: "loading" });
    getPuzzle(slug, controller.signal)
      .then((puzzle) => setState({ kind: "ready", puzzle }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({
          kind: "error",
          message: message(error, "The puzzle could not be loaded."),
          notFound: error instanceof ApiError && error.status === 404,
        });
      });
    return () => controller.abort();
  }, [slug, attempt]);

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <Link to="/arena" className="font-mono text-xs uppercase tracking-[0.18em] text-paper-muted hover:text-brass">
        ← All puzzles
      </Link>

      {state.kind === "loading" && (
        <p role="status" className="mt-8 text-paper-muted">
          Loading puzzle…
        </p>
      )}

      {state.kind === "error" && (
        <div role="alert" className="mt-8 rounded-sm border border-evidence/50 p-4">
          <p className="text-paper">{state.message}</p>
          {!state.notFound && (
            <button type="button" onClick={() => setAttempt((n) => n + 1)} className={`${secondaryButton} mt-3`}>
              Try again
            </button>
          )}
        </div>
      )}

      {state.kind === "ready" && <PuzzleBoard puzzle={state.puzzle} onReload={() => setAttempt((n) => n + 1)} />}
    </div>
  );
}

function PuzzleBoard({ puzzle, onReload }: { puzzle: PuzzleDetail; onReload: () => void }) {
  const shape = gridShape(puzzle);
  if (!shape) {
    return (
      <div role="alert" className="mt-8 rounded-sm border border-paper/20 p-4 text-paper">
        This puzzle uses a layout the Arena cannot display yet.
      </div>
    );
  }
  return <ProgressSource puzzle={puzzle} shape={shape} onReload={onReload} />;
}

/** Where progress lives: this browser (anonymous) or the signed-in account. */
function ProgressSource({ puzzle, shape, onReload }: { puzzle: PuzzleDetail; shape: GridShape; onReload: () => void }) {
  const auth = useAuth();
  if (auth.status === "loading") {
    return (
      <p role="status" className="mt-8 text-paper-muted">
        Checking your account…
      </p>
    );
  }
  if (auth.workingUserId) {
    // Keyed by account: another user signing in starts from a clean slate.
    return <AccountBoard key={auth.workingUserId} puzzle={puzzle} shape={shape} onReload={onReload} />;
  }
  return <LocalBoard puzzle={puzzle} shape={shape} onReload={onReload} />;
}

function LocalBoard({ puzzle, shape, onReload }: { puzzle: PuzzleDetail; shape: GridShape; onReload: () => void }) {
  const [saved, update] = useArenaProgress(storageKey(puzzle.slug, puzzle.version));
  const restart = () => {
    update((prev) => ({ ...EMPTY_PROGRESS, notes: prev.notes }));
    return true;
  };
  return (
    <Board
      puzzle={puzzle}
      shape={shape}
      onReload={onReload}
      saved={saved}
      update={update}
      onRestart={restart}
      saveStatus={<LocalSaveNote />}
      notesNote="saved in this browser only, never sent to the server."
    />
  );
}

const fromServer = (r: ArenaProgressOut): ArenaProgress => ({
  marks: r.state.marks,
  notes: r.state.notes,
  attempts: r.attempts,
  hintsUsed: r.hints_used,
  solved: r.status === "solved",
});

function AccountBoard({ puzzle, shape, onReload }: { puzzle: PuzzleDetail; shape: GridShape; onReload: () => void }) {
  const { slug, version } = puzzle;
  const adapter = useMemo<ProgressAdapter<ArenaProgress, ArenaProgressOut>>(
    () => ({
      key: `${slug}:${version}`,
      load: (signal) => getArenaProgress(slug, version, signal),
      save: (revision, p, keepalive) => saveArenaProgress(slug, version, revision, { marks: p.marks, notes: p.notes }, keepalive),
      restart: (revision) => restartArenaProgress(slug, version, revision),
      fromServer,
      // Counters only grow on the server; never let an older response lower them.
      merge: (r, local) => ({
        ...local,
        attempts: Math.max(local.attempts, r.attempts),
        hintsUsed: Math.max(local.hintsUsed, r.hints_used),
        solved: local.solved || r.status === "solved",
      }),
      persistedChanged: (a, b) => a.marks !== b.marks || a.notes !== b.notes,
    }),
    [slug, version],
  );
  const { progress, update, sync, restart } = useSyncedProgress(adapter, EMPTY_PROGRESS);
  const [importDismissed, setImportDismissed] = useState(false);
  const local = useMemo(() => loadProgress(storageKey(slug, version)), [slug, version]);
  const canImport =
    !importDismissed && sync.status === "saved" && sync.revision === 0 && (Object.keys(local.marks).length > 0 || local.notes !== "");

  if (sync.status === "loading" || sync.status === "load-error") {
    return (
      <div className="mt-6 space-y-4">
        <h1 className="font-display text-3xl text-paper sm:text-4xl">{puzzle.title}</h1>
        <SaveStatus sync={sync} />
      </div>
    );
  }
  return (
    <Board
      puzzle={puzzle}
      shape={shape}
      onReload={onReload}
      saved={progress}
      update={update}
      onRestart={restart}
      notesNote="saved to your account."
      saveStatus={
        <>
          <SaveStatus sync={sync} />
          {canImport && (
            <div role="group" aria-label="Import progress" className="rounded-sm border border-brass/40 p-3 text-sm text-paper">
              <p>This browser has progress on this puzzle from before you signed in. Add it to your account?</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button
                  type="button"
                  className={secondaryButton}
                  onClick={() => {
                    update((prev) => ({ ...prev, marks: local.marks, notes: local.notes }));
                    setImportDismissed(true);
                    void sync.saveNow();
                  }}
                >
                  Import from this browser
                </button>
                <button type="button" className={quietButton} onClick={() => setImportDismissed(true)}>
                  Not now
                </button>
              </div>
            </div>
          )}
        </>
      }
    />
  );
}

type Feedback = { tone: "good" | "bad" | "info"; text: string; reload?: boolean } | null;

interface BoardProps {
  puzzle: PuzzleDetail;
  shape: GridShape;
  onReload: () => void;
  saved: ArenaProgress;
  update: (change: (prev: ArenaProgress) => ArenaProgress) => void;
  onRestart: () => boolean | Promise<boolean>;
  saveStatus: ReactNode;
  notesNote: string;
}

function Board({ puzzle, shape, onReload, saved, update, onRestart, saveStatus, notesNote }: BoardProps) {
  const [busy, setBusy] = useState<"check" | "hint" | null>(null);
  const [feedback, setFeedback] = useState<Feedback>(null);
  const [hint, setHint] = useState<HintResult | null>(null);
  const [confirmRestart, setConfirmRestart] = useState(false);

  const { placed, total } = progress(shape, saved.marks);
  const assignment = assignmentFrom(shape, saved.marks);
  const names = Object.fromEntries(puzzle.grid.categories.flatMap((c) => c.entities.map((e) => [e.id, e.name])));
  const hintCell = hint?.hint ? cellKey(hint.hint.entity, hint.hint.row) : null;
  const hintClues = new Set(hint?.hint?.clue_ids ?? []);

  const onSet = useCallback(
    (entity: string, row: string, value: MarkValue | null) => {
      const result = setMark(shape, saved.marks, entity, row, value);
      if (!result.ok) {
        const [otherEntity, otherRow] = splitKey(result.conflict);
        setFeedback({
          tone: "info",
          text: `${names[otherEntity]} is already marked with ${names[otherRow]}. Clear that mark first.`,
        });
        return;
      }
      setFeedback((f) => (f?.tone === "info" || f?.tone === "bad" ? null : f));
      update((prev) => ({ ...prev, marks: result.marks }));
    },
    [shape, saved.marks, names, update],
  );

  const handleError = (error: unknown, fallback: string) => {
    const mismatch = error instanceof ApiError && error.code === "version_mismatch";
    setFeedback({ tone: "bad", text: message(error, fallback), reload: mismatch });
  };

  const onCheck = async () => {
    if (!assignment) return;
    setBusy("check");
    setFeedback(null);
    try {
      const result = await checkAnswer(puzzle.slug, puzzle.version, assignment);
      update((prev) => ({ ...prev, attempts: prev.attempts + 1, solved: prev.solved || result.correct }));
      setFeedback({ tone: result.correct ? "good" : "bad", text: result.message });
    } catch (error) {
      handleError(error, "Your answer could not be checked.");
    } finally {
      setBusy(null);
    }
  };

  const onHint = async () => {
    setBusy("hint");
    setFeedback(null);
    try {
      const { placed: known, ruledOut } = knownFacts(saved.marks);
      const result = await requestHint(puzzle.slug, puzzle.version, known, ruledOut);
      setHint(result);
      if (result.hint) update((prev) => ({ ...prev, hintsUsed: prev.hintsUsed + 1 }));
    } catch (error) {
      handleError(error, "A hint could not be fetched.");
    } finally {
      setBusy(null);
    }
  };

  const applyHint = () => {
    const h = hint?.hint;
    if (!h) return;
    update((prev) => ({
      ...prev,
      marks: applyFact(shape, prev.marks, h.entity, h.row, h.kind === "assignment" ? "yes" : "no"),
    }));
    setHint(null);
  };

  const restart = async () => {
    setConfirmRestart(false);
    if (!(await onRestart())) return; // the save status explains what went wrong
    setHint(null);
    setFeedback({ tone: "info", text: "Puzzle restarted. Your notes were kept." });
  };

  return (
    <article className="mt-6" aria-labelledby="puzzle-title">
      <header>
        <div className="flex flex-wrap items-center gap-2">
          <DifficultyBadge difficulty={puzzle.difficulty} />
          <span className="font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">
            {typeLabel(puzzle.puzzle_type)} · verified unique solution
          </span>
        </div>
        <h1 id="puzzle-title" className="mt-3 font-display text-3xl text-paper sm:text-4xl">
          {puzzle.title}
        </h1>
        <p className="mt-3 max-w-prose leading-relaxed text-paper-muted">{puzzle.instructions}</p>
      </header>

      <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="min-w-0 space-y-5">
          <PuzzleGrid
            shape={shape}
            marks={saved.marks}
            readOnly={saved.solved}
            highlight={hintCell}
            onSet={onSet}
          />

          <section aria-label="Puzzle actions" className="space-y-3">
            <dl className="flex flex-wrap gap-x-6 gap-y-1 font-mono text-xs uppercase tracking-wider text-paper-muted">
              <div>
                <dt className="inline">Placed </dt>
                <dd className="inline text-paper">
                  {placed} / {total}
                </dd>
              </div>
              <div>
                <dt className="inline">Checks </dt>
                <dd className="inline text-paper">{saved.attempts}</dd>
              </div>
              <div>
                <dt className="inline">Hints </dt>
                <dd className="inline text-paper">{saved.hintsUsed}</dd>
              </div>
              <div>
                <dt className="inline">Status </dt>
                <dd className={`inline ${saved.solved ? "text-verdigris" : "text-paper"}`}>
                  {saved.solved ? "Solved" : "In progress"}
                </dd>
              </div>
            </dl>
            {saveStatus}

            <div className="flex flex-wrap gap-3">
              {!saved.solved && (
                <>
                  <button type="button" className={primaryButton} disabled={!assignment || busy !== null} onClick={onCheck}>
                    {busy === "check" ? "Checking…" : "Check answer"}
                  </button>
                  <button type="button" className={secondaryButton} disabled={busy !== null} onClick={onHint}>
                    {busy === "hint" ? "Thinking…" : "Hint"}
                  </button>
                </>
              )}
              <button type="button" className={quietButton} disabled={busy !== null} onClick={() => setConfirmRestart(true)}>
                Restart
              </button>
            </div>
            {!saved.solved && !assignment && (
              <p className="text-xs text-paper-muted">Place every item (one ● per row and column) to check your answer.</p>
            )}

            {confirmRestart && (
              <div role="group" aria-label="Confirm restart" className="rounded-sm border border-paper/20 p-3 text-sm text-paper">
                <p>Restart clears your marks, hints, and result. Your notes are kept.</p>
                <div className="mt-2 flex gap-3">
                  <button type="button" className={secondaryButton} onClick={restart}>
                    Yes, restart
                  </button>
                  <button type="button" className={quietButton} onClick={() => setConfirmRestart(false)}>
                    Cancel
                  </button>
                </div>
              </div>
            )}

            <div aria-live="polite">
              {saved.solved && !feedback && (
                <p className="rounded-sm border-l-2 border-verdigris pl-3 text-sm text-paper">
                  Solved — confirmed by the server. Restart to play again.
                </p>
              )}
              {feedback && (
                <div
                  role={feedback.tone === "bad" ? "alert" : "status"}
                  className={`rounded-sm border-l-2 pl-3 text-sm text-paper ${
                    feedback.tone === "good" ? "border-verdigris" : feedback.tone === "bad" ? "border-evidence" : "border-brass"
                  }`}
                >
                  <p>{feedback.text}</p>
                  {feedback.reload && (
                    <button type="button" className={`${secondaryButton} mt-2`} onClick={onReload}>
                      Reload puzzle
                    </button>
                  )}
                </div>
              )}
            </div>

            {hint && <HintPanel result={hint} onApply={applyHint} onDismiss={() => setHint(null)} clueNumber={(id) => puzzle.clues.find((c) => c.id === id)?.number} />}
          </section>
        </div>

        <aside className="space-y-6">
          <section aria-labelledby="clues-heading">
            <h2 id="clues-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
              Clues
            </h2>
            <ol className="mt-3 space-y-2">
              {puzzle.clues.map((clue) => (
                <li
                  key={clue.id}
                  id={`clue-${clue.id}`}
                  className={`rounded-sm border p-3 text-sm leading-relaxed ${
                    hintClues.has(clue.id) ? "border-verdigris bg-verdigris/10" : "border-paper/10"
                  }`}
                >
                  <span className="mr-2 font-mono text-xs text-brass">{clue.number}.</span>
                  <span className="text-paper">{clue.text}</span>
                  {clue.statements.length > 0 && (
                    <ul className="mt-2 space-y-1 border-l border-paper/15 pl-3">
                      {clue.statements.map((s) => (
                        <li key={s.id} className="text-paper-muted">
                          {s.speaker_name && <span className="text-paper">{s.speaker_name}: </span>}“{s.text}”
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              ))}
            </ol>
          </section>

          <section>
            <h2 className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
              <label htmlFor="puzzle-notes">Your notes</label>
            </h2>
            <textarea
              id="puzzle-notes"
              value={saved.notes}
              maxLength={NOTES_LIMIT}
              rows={6}
              placeholder="Jot down your reasoning…"
              onChange={(event) => {
                const notes = event.target.value.slice(0, NOTES_LIMIT);
                update((prev) => ({ ...prev, notes }));
              }}
              className="mt-3 w-full rounded-sm border border-paper/15 bg-ink-raised p-3 text-sm text-paper placeholder:text-paper-muted/60 focus-visible:border-brass focus-visible:outline-none"
            />
            <p className="mt-1 text-xs text-paper-muted">
              {saved.notes.length} / {NOTES_LIMIT} · {notesNote}
            </p>
          </section>
        </aside>
      </div>
    </article>
  );
}

function HintPanel({
  result,
  onApply,
  onDismiss,
  clueNumber,
}: {
  result: HintResult;
  onApply: () => void;
  onDismiss: () => void;
  clueNumber: (id: string) => number | undefined;
}) {
  const h = result.hint;
  const clues = (h?.clue_ids ?? []).map(clueNumber).filter((n): n is number => n !== undefined);
  return (
    <section aria-label="Hint" className={`rounded-sm border p-4 ${result.status === "conflict" ? "border-evidence/60" : "border-verdigris/50"}`}>
      <p className="text-sm text-paper">{result.message}</p>
      {h && (
        <>
          <p className="mt-2 font-display text-lg text-paper">
            {h.kind === "assignment" ? `${h.entity_name} goes with ${h.row_name}.` : `${h.entity_name} does not go with ${h.row_name}.`}
          </p>
          <p className="mt-1 text-sm text-paper-muted">{h.explanation}</p>
          <p className="mt-1 text-xs text-paper-muted">
            {clues.length > 0
              ? `Based on clue ${clues.join(", ")}.`
              : h.rule
                ? `Based on the grid rule: ${h.rule}`
                : "This combines earlier deductions rather than a single clue."}
          </p>
          <div className="mt-3 flex gap-3">
            <button type="button" className={secondaryButton} onClick={onApply}>
              Mark it on the grid
            </button>
            <button type="button" className={quietButton} onClick={onDismiss}>
              Dismiss
            </button>
          </div>
        </>
      )}
      {!h && (
        <button type="button" className={`${quietButton} mt-3`} onClick={onDismiss}>
          OK
        </button>
      )}
    </section>
  );
}

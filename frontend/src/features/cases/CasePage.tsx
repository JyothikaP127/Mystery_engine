import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Link, useParams } from "react-router";

import { accuse, getCase, requestCaseHint, type CaseDetail, type CaseHintResult } from "../../api/cases";
import { ApiError } from "../../api/http";
import { quietButton, secondaryButton } from "../../components/buttons";
import { DifficultyBadge } from "../arena/labels";
import { AccusationPanel } from "./AccusationPanel";
import { addHypothesis, applyProvenFact, hintInput, removeHypothesis, setAnswer } from "./caseModel";
import { Briefing, BoardPanel, EvidencePanel, names, ProvenFacts, RestartConfirm, SuspectsPanel, TimelinePanel } from "./sections";
import { caseStorageKey, EMPTY_CASE_PROGRESS, NOTES_LIMIT, useCaseProgress } from "./useCaseProgress";

type LoadState = { kind: "loading" } | { kind: "error"; message: string; notFound: boolean } | { kind: "ready"; detail: CaseDetail };

const message = (error: unknown, fallback: string) => (error instanceof ApiError ? error.message : fallback);

export function CasePage() {
  const { slug = "" } = useParams();
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState({ kind: "loading" });
    getCase(slug, controller.signal)
      .then((detail) => setState({ kind: "ready", detail }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({
          kind: "error",
          message: message(error, "The case file could not be loaded."),
          notFound: error instanceof ApiError && error.status === 404,
        });
      });
    return () => controller.abort();
  }, [slug, attempt]);

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <Link to="/cases" className="font-mono text-xs uppercase tracking-[0.18em] text-paper-muted hover:text-brass">
        ← All cases
      </Link>
      {state.kind === "loading" && (
        <p role="status" className="mt-8 text-paper-muted">
          Opening case file…
        </p>
      )}
      {state.kind === "error" && (
        <div role="alert" className="mt-8 rounded-sm border border-evidence/50 p-4">
          <p className="text-paper">{state.message}</p>
          {!state.notFound && (
            <button type="button" className={`${secondaryButton} mt-3`} onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </button>
          )}
        </div>
      )}
      {state.kind === "ready" && <Workspace detail={state.detail} onReload={() => setAttempt((n) => n + 1)} />}
    </div>
  );
}

const TABS = [
  { id: "briefing", label: "Briefing" },
  { id: "suspects", label: "Suspects" },
  { id: "evidence", label: "Evidence" },
  { id: "timeline", label: "Timeline" },
  { id: "board", label: "Board" },
  { id: "accusation", label: "Accusation" },
] as const;
type TabId = (typeof TABS)[number]["id"];

type Feedback = { tone: "good" | "bad" | "info"; text: string; reload?: boolean } | null;

function Workspace({ detail, onReload }: { detail: CaseDetail; onReload: () => void }) {
  const [progress, setProgress] = useCaseProgress(caseStorageKey(detail.slug, detail.version));
  const [tab, setTab] = useState<TabId>("briefing");
  const [busy, setBusy] = useState<"accuse" | "hint" | null>(null);
  const [feedback, setFeedback] = useState<Feedback>(null);
  const [hint, setHint] = useState<CaseHintResult | null>(null);
  const [confirmRestart, setConfirmRestart] = useState(false);
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const n = names(detail);

  const onTabKey = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const delta = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!delta) return;
    event.preventDefault();
    const next = TABS[(index + delta + TABS.length) % TABS.length]!;
    setTab(next.id);
    tabRefs.current[next.id]?.focus();
  };

  const handleError = (error: unknown, fallback: string) =>
    setFeedback({
      tone: "bad",
      text: message(error, fallback),
      reload: error instanceof ApiError && error.code === "version_mismatch",
    });

  const onAccuse = async () => {
    setBusy("accuse");
    setFeedback(null);
    try {
      const result = await accuse(detail.slug, detail.version, progress.draft);
      setProgress((p) => ({
        ...p,
        attempts: p.attempts + 1,
        solved: p.solved || result.correct,
        culpritName: result.correct ? result.culprit_name : p.culpritName,
        epilogue: result.correct ? result.epilogue : p.epilogue,
      }));
      setFeedback({ tone: result.correct ? "good" : "bad", text: result.message });
    } catch (error) {
      handleError(error, "Your accusation could not be checked.");
    } finally {
      setBusy(null);
    }
  };

  const onHint = async () => {
    setBusy("hint");
    setFeedback(null);
    try {
      const { placed, ruledOut } = hintInput(progress.draft, progress.facts);
      const result = await requestCaseHint(detail.slug, detail.version, placed, ruledOut);
      setHint(result);
      if (result.hint) setProgress((p) => ({ ...p, hintsUsed: p.hintsUsed + 1 }));
    } catch (error) {
      handleError(error, "A hint could not be fetched.");
    } finally {
      setBusy(null);
    }
  };

  const acceptHint = () => {
    if (!hint?.hint) return;
    const h = hint.hint;
    setProgress((p) => ({ ...p, ...applyProvenFact(detail, p.draft, p.facts, h) }));
    setHint(null);
  };

  const restart = () => {
    setProgress((p) => ({ ...EMPTY_CASE_PROGRESS, notes: p.notes }));
    setHint(null);
    setConfirmRestart(false);
    setFeedback({ tone: "info", text: "Investigation restarted. Your notes were kept." });
  };

  return (
    <article className="mt-6" aria-labelledby="case-title">
      <header>
        <div className="flex flex-wrap items-center gap-2">
          <DifficultyBadge difficulty={detail.difficulty} />
          <span className="font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">
            {detail.setting_label} · verified single solution
          </span>
        </div>
        <h1 id="case-title" className="mt-3 font-display text-3xl text-paper sm:text-4xl">
          {detail.title}
        </h1>
        <p className="mt-2 max-w-prose text-paper-muted">{detail.summary}</p>
      </header>

      {progress.solved && (
        <section aria-label="Case closed" className="mt-6 rounded-sm border border-verdigris/60 bg-verdigris/5 p-4">
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-verdigris">Case closed, confirmed by the server</p>
          {progress.culpritName && <p className="mt-2 font-display text-2xl text-paper">{progress.culpritName}</p>}
          {progress.epilogue && <p className="mt-2 leading-relaxed text-paper">{progress.epilogue}</p>}
        </section>
      )}

      <div className="mt-6 grid gap-8 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="min-w-0">
          <div role="tablist" aria-label="Case file sections" className="flex max-w-full gap-1 overflow-x-auto border-b border-paper/15">
            {TABS.map((t, i) => (
              <button
                key={t.id}
                ref={(el) => {
                  tabRefs.current[t.id] = el;
                }}
                type="button"
                role="tab"
                id={`tab-${t.id}`}
                aria-selected={tab === t.id}
                aria-controls={`panel-${t.id}`}
                tabIndex={tab === t.id ? 0 : -1}
                onClick={() => setTab(t.id)}
                onKeyDown={(e) => onTabKey(e, i)}
                className={`shrink-0 border-b-2 px-3 py-2 font-mono text-xs uppercase tracking-[0.14em] focus-visible:outline-2 focus-visible:outline-brass ${
                  tab === t.id ? "border-brass text-brass" : "border-transparent text-paper-muted hover:text-paper"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
          <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="pt-5">
            {tab === "briefing" && <Briefing detail={detail} />}
            {tab === "suspects" && <SuspectsPanel detail={detail} progress={progress} />}
            {tab === "evidence" && (
              <EvidencePanel
                detail={detail}
                progress={progress}
                highlight={hint?.hint?.evidence_ids ?? []}
                onAdd={(h) => setProgress((p) => ({ ...p, hypotheses: addHypothesis(p.hypotheses, h) }))}
                onRemove={(id) => setProgress((p) => ({ ...p, hypotheses: removeHypothesis(p.hypotheses, id) }))}
              />
            )}
            {tab === "timeline" && <TimelinePanel detail={detail} />}
            {tab === "board" && (
              <BoardPanel
                detail={detail}
                progress={progress}
                onRemove={(id) => setProgress((p) => ({ ...p, hypotheses: removeHypothesis(p.hypotheses, id) }))}
              />
            )}
            {tab === "accusation" && (
              <AccusationPanel
                detail={detail}
                draft={progress.draft}
                facts={progress.facts}
                readOnly={progress.solved}
                busy={busy === "accuse"}
                onAnswer={(category, suspect, entity) =>
                  setProgress((p) => ({ ...p, draft: setAnswer(detail, p.draft, category, suspect, entity) }))
                }
                onAccuse={onAccuse}
              />
            )}
          </div>
        </div>

        <aside className="space-y-6" aria-label="Investigation tools">
          <section aria-label="Case status" className="space-y-3">
            <dl className="flex flex-wrap gap-x-5 gap-y-1 font-mono text-xs uppercase tracking-wider text-paper-muted">
              <div>
                <dt className="inline">Status </dt>
                <dd className={`inline ${progress.solved ? "text-verdigris" : "text-paper"}`}>{progress.solved ? "Solved" : "Open"}</dd>
              </div>
              <div>
                <dt className="inline">Accusations </dt>
                <dd className="inline text-paper">{progress.attempts}</dd>
              </div>
              <div>
                <dt className="inline">Hints </dt>
                <dd className="inline text-paper">{progress.hintsUsed}</dd>
              </div>
            </dl>
            <div className="flex flex-wrap gap-2">
              {!progress.solved && (
                <button type="button" className={secondaryButton} disabled={busy !== null} onClick={onHint}>
                  {busy === "hint" ? "Thinking…" : "Hint"}
                </button>
              )}
              <button type="button" className={quietButton} disabled={busy !== null} onClick={() => setConfirmRestart(true)}>
                Restart
              </button>
            </div>
            {confirmRestart && <RestartConfirm onConfirm={restart} onCancel={() => setConfirmRestart(false)} />}
            <div aria-live="polite">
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
                      Reload case
                    </button>
                  )}
                </div>
              )}
            </div>
            {hint && (
              <section aria-label="Hint" className={`rounded-sm border p-3 text-sm ${hint.status === "conflict" ? "border-evidence/60" : "border-verdigris/50"}`}>
                <p className="text-paper">{hint.message}</p>
                {hint.hint && (
                  <>
                    <p className="mt-2 font-display text-lg text-paper">
                      {hint.hint.kind === "assignment"
                        ? `${hint.hint.suspect_name}: ${hint.hint.entity_name}.`
                        : `${hint.hint.suspect_name}: not ${hint.hint.entity_name}.`}
                    </p>
                    <p className="mt-1 text-paper-muted">{hint.hint.explanation}</p>
                    <p className="mt-1 text-xs text-paper-muted">
                      {hint.hint.evidence_ids.length > 0
                        ? `Based on: ${hint.hint.evidence_ids.map((id) => n.evidence[id]).join(", ")}.`
                        : hint.hint.rule
                          ? `Based on the rule: ${hint.hint.rule}`
                          : "This combines earlier deductions rather than a single piece of evidence."}
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button type="button" className={secondaryButton} onClick={acceptHint}>
                        Add to proven facts
                      </button>
                      <button type="button" className={quietButton} onClick={() => setHint(null)}>
                        Dismiss
                      </button>
                    </div>
                  </>
                )}
                {!hint.hint && (
                  <button type="button" className={`${quietButton} mt-2`} onClick={() => setHint(null)}>
                    OK
                  </button>
                )}
              </section>
            )}
          </section>

          <ProvenFacts detail={detail} facts={progress.facts} />

          <section>
            <h2 className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
              <label htmlFor="case-notes">Case notes</label>
            </h2>
            <textarea
              id="case-notes"
              value={progress.notes}
              maxLength={NOTES_LIMIT}
              rows={7}
              placeholder="Your reasoning, suspicions, open questions…"
              onChange={(e) => {
                const notes = e.target.value.slice(0, NOTES_LIMIT);
                setProgress((p) => ({ ...p, notes }));
              }}
              className="mt-3 w-full rounded-sm border border-paper/15 bg-ink-raised p-3 text-sm text-paper placeholder:text-paper-muted/60 focus-visible:border-brass focus-visible:outline-none"
            />
            <p className="mt-1 text-xs text-paper-muted">
              {progress.notes.length} / {NOTES_LIMIT} · saved in this browser only, never sent to the server.
            </p>
          </section>
        </aside>
      </div>
    </article>
  );
}

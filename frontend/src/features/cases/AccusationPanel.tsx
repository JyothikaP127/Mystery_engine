import type { CaseDetail } from "../../api/cases";
import { primaryButton } from "../../components/buttons";
import { accused, answerFor, entitiesToPlace, isComplete, type Draft, type ProvenFact } from "./caseModel";
import { names } from "./sections";

interface Props {
  detail: CaseDetail;
  draft: Draft;
  facts: ProvenFact[];
  readOnly: boolean;
  busy: boolean;
  onAnswer: (category: string, suspect: string, entity: string | null) => void;
  onAccuse: () => void;
}

export function AccusationPanel({ detail, draft, facts, readOnly, busy, onAnswer, onAccuse }: Props) {
  const n = names(detail);
  const total = entitiesToPlace(detail).length;
  const placed = entitiesToPlace(detail).filter((e) => draft[e]).length;
  const suspectAccused = accused(detail, draft);
  const proven = new Set(facts.filter((f) => f.kind === "assignment").map((f) => `${f.entity}|${f.suspect}`));

  return (
    <div className="space-y-6">
      <p className="text-sm text-paper-muted">
        Your account must place every item: the server checks it against all the evidence. A wrong account only tells you
        how many pieces of evidence it contradicts.
      </p>

      {detail.questions.map((q) => (
        <fieldset key={q.category} className="rounded-sm border border-paper/15 p-4" disabled={readOnly}>
          <legend className="px-1 font-mono text-xs uppercase tracking-[0.2em] text-brass">{q.prompt}</legend>
          {q.ordered && <p className="mb-2 text-xs text-paper-muted">Options are listed in order, first to last.</p>}
          <div className="grid gap-3 sm:grid-cols-2">
            {detail.suspects.map((s) => {
              const value = answerFor(detail, draft, q.category, s.id) ?? "";
              const id = `answer-${q.category}-${s.id}`;
              return (
                <div key={s.id} className="flex flex-col gap-1">
                  <label htmlFor={id} className="text-sm text-paper">
                    {s.name}
                    {value && proven.has(`${value}|${s.id}`) && (
                      <span className="ml-2 font-mono text-[0.6rem] uppercase tracking-wider text-verdigris">proven</span>
                    )}
                  </label>
                  <select
                    id={id}
                    value={value}
                    onChange={(e) => onAnswer(q.category, s.id, e.target.value || null)}
                    className="rounded-sm border border-paper/20 bg-ink-raised px-2 py-1.5 text-sm text-paper disabled:opacity-60"
                  >
                    <option value="">Unknown</option>
                    {q.options.map((o) => {
                      const takenBy = draft[o.id] && draft[o.id] !== s.id ? n.suspects[draft[o.id]!] : null;
                      return (
                        <option key={o.id} value={o.id}>
                          {o.name}
                          {takenBy ? ` (now: ${takenBy})` : ""}
                        </option>
                      );
                    })}
                  </select>
                </div>
              );
            })}
          </div>
        </fieldset>
      ))}

      <section aria-labelledby="accusation-heading" className="rounded-sm border border-brass/40 p-4">
        <h2 id="accusation-heading" className="font-display text-xl text-paper">
          {detail.culprit.question}
        </h2>
        <p className="mt-1 text-sm text-paper-muted">{detail.culprit.rule}</p>
        <p className="mt-3 text-paper">
          Your account names:{" "}
          <strong className="font-display text-lg text-brass">{suspectAccused ? n.suspects[suspectAccused] : "nobody yet"}</strong>
        </p>
        {!readOnly && (
          <>
            <p className="mt-2 text-xs text-paper-muted">
              {placed} of {total} items placed.
              {!isComplete(detail, draft) && " Complete every answer above to accuse."}
            </p>
            <button type="button" className={`${primaryButton} mt-3`} disabled={!isComplete(detail, draft) || busy} onClick={onAccuse}>
              {busy ? "Checking…" : "Make the accusation"}
            </button>
          </>
        )}
      </section>
    </div>
  );
}

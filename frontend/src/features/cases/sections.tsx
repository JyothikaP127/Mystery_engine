import { useId, useState, type ReactNode } from "react";

import type { CaseDetail, CaseEvent, Evidence, Suspect } from "../../api/cases";
import { secondaryButton, smallButton } from "../../components/buttons";
import { answerFor, type Hypothesis, type ProvenFact, type Stance } from "./caseModel";
import type { CaseProgress } from "./useCaseProgress";

export const STANCE_LABEL: Record<Stance, string> = {
  implicates: "points to",
  clears: "speaks for",
  relates: "relates to",
};

const KIND_LABEL: Record<Evidence["kind"], string> = {
  testimony: "Testimony",
  document: "Document",
  physical: "Physical",
  forensic: "Forensic",
  record: "Record",
};

export function names(detail: CaseDetail) {
  const suspects = Object.fromEntries(detail.suspects.map((s) => [s.id, s.name]));
  const entities = Object.fromEntries(detail.questions.flatMap((q) => q.options.map((o) => [o.id, o.name])));
  const events = Object.fromEntries(detail.timeline.map((e) => [e.id, e.title]));
  const locations = Object.fromEntries(detail.locations.map((l) => [l.id, l.name]));
  const evidence = Object.fromEntries(detail.evidence.map((e) => [e.id, e.title]));
  return { suspects, entities, events, locations, evidence };
}

/** A labelled pill marking where information comes from. */
export function SourceTag({ source }: { source: "fact" | "claim" | "theory" | "proven" | "background" }) {
  const styles = {
    fact: "border-paper/30 text-paper",
    claim: "border-brass/50 text-brass",
    theory: "border-brass/50 text-brass",
    proven: "border-verdigris/60 text-verdigris",
    background: "border-paper/15 text-paper-muted",
  } as const;
  const labels = {
    fact: "Case fact",
    claim: "Their claim, unverified",
    theory: "Your hypothesis",
    proven: "Proven by the evidence",
    background: "Background",
  } as const;
  return (
    <span className={`rounded-sm border px-1.5 py-0.5 font-mono text-[0.6rem] uppercase tracking-wider ${styles[source]}`}>
      {labels[source]}
    </span>
  );
}

function Expandable({ title, meta, children }: { title: ReactNode; meta?: ReactNode; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <div className="rounded-sm border border-paper/15 bg-ink-raised/60">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-start justify-between gap-3 p-4 text-left focus-visible:outline-2 focus-visible:outline-brass"
      >
        <span>
          <span className="block font-display text-lg text-paper">{title}</span>
          {meta && <span className="mt-1 block text-xs text-paper-muted">{meta}</span>}
        </span>
        <span aria-hidden="true" className="font-mono text-brass">
          {open ? "−" : "+"}
        </span>
      </button>
      {open && (
        <div id={id} className="border-t border-paper/10 p-4 text-sm leading-relaxed">
          {children}
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ briefing

export function Briefing({ detail }: { detail: CaseDetail }) {
  return (
    <div className="space-y-6">
      <section aria-labelledby="premise-heading">
        <h2 id="premise-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
          The case
        </h2>
        <p className="mt-2 leading-relaxed text-paper">{detail.premise}</p>
        <p className="mt-2 text-sm text-paper-muted">{detail.setting}</p>
      </section>
      <section aria-labelledby="objectives-heading">
        <h2 id="objectives-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
          Your objectives
        </h2>
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-paper">
          {detail.objectives.map((o) => (
            <li key={o}>{o}</li>
          ))}
        </ol>
        <p className="mt-3 rounded-sm border-l-2 border-brass pl-3 text-sm text-paper">
          <span className="font-medium">{detail.culprit.question}</span> {detail.culprit.rule}
        </p>
      </section>
      <section aria-labelledby="locations-heading">
        <h2 id="locations-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
          Locations
        </h2>
        <dl className="mt-2 grid gap-3 sm:grid-cols-2">
          {detail.locations.map((l) => (
            <div key={l.id} className="rounded-sm border border-paper/10 p-3">
              <dt className="text-paper">{l.name}</dt>
              <dd className="mt-1 text-sm text-paper-muted">{l.description}</dd>
            </div>
          ))}
        </dl>
      </section>
    </div>
  );
}

// ------------------------------------------------------------------ suspects

export function SuspectsPanel({ detail, progress }: { detail: CaseDetail; progress: CaseProgress }) {
  const n = names(detail);
  return (
    <ul className="space-y-3" aria-label="Suspects">
      {detail.suspects.map((s) => (
        <li key={s.id}>
          <Expandable title={s.name} meta={s.occupation}>
            <SuspectBody suspect={s} detail={detail} progress={progress} n={n} />
          </Expandable>
        </li>
      ))}
    </ul>
  );
}

function SuspectBody({ suspect, detail, progress, n }: { suspect: Suspect; detail: CaseDetail; progress: CaseProgress; n: ReturnType<typeof names> }) {
  const relationships = detail.relationships.filter((r) => r.a === suspect.id || r.b === suspect.id);
  const evidence = detail.evidence.filter((e) => e.suspect_ids.includes(suspect.id));
  const hypotheses = progress.hypotheses.filter((h) => h.targetType === "suspect" && h.targetId === suspect.id);
  const facts = progress.facts.filter((f) => f.suspect === suspect.id);
  return (
    <div className="space-y-3">
      <p className="text-paper">{suspect.description}</p>
      {suspect.attributes.length > 0 && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
          {suspect.attributes.map((a) => (
            <div key={a.label} className="contents">
              <dt className="text-paper-muted">{a.label}</dt>
              <dd className="text-paper">{a.value}</dd>
            </div>
          ))}
        </dl>
      )}
      {(suspect.alibi || suspect.statement) && (
        <div className="space-y-1">
          {suspect.alibi && (
            <p>
              <SourceTag source="claim" /> <span className="text-paper-muted">Alibi:</span> <span className="text-paper">{suspect.alibi}</span>
            </p>
          )}
          {suspect.statement && (
            <p>
              <SourceTag source="claim" /> <span className="text-paper-muted">Statement:</span>{" "}
              <span className="text-paper">{suspect.statement}</span>
            </p>
          )}
        </div>
      )}
      {relationships.length > 0 && (
        <div>
          <h4 className="text-xs uppercase tracking-wider text-paper-muted">Relationships</h4>
          <ul className="mt-1 space-y-1">
            {relationships.map((r) => (
              <li key={`${r.a}-${r.b}`} className="text-paper">
                {r.kind} with {n.suspects[r.a === suspect.id ? r.b : r.a]}: <span className="text-paper-muted">{r.description}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {evidence.length > 0 && (
        <p className="text-paper-muted">Mentioned in: {evidence.map((e) => e.title).join(", ")}</p>
      )}
      {facts.length > 0 && (
        <ul className="space-y-1">
          {facts.map((f) => (
            <li key={`${f.kind}-${f.entity}`}>
              <SourceTag source="proven" />{" "}
              <span className="text-paper">
                {f.kind === "assignment" ? `${n.entities[f.entity]}: yes` : `${n.entities[f.entity]}: no`}
              </span>
            </li>
          ))}
        </ul>
      )}
      {hypotheses.length > 0 && (
        <ul className="space-y-1">
          {hypotheses.map((h) => (
            <li key={h.id}>
              <SourceTag source="theory" /> <span className="text-paper">{n.evidence[h.evidenceId]} {STANCE_LABEL[h.stance]} them</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ evidence

interface EvidenceProps {
  detail: CaseDetail;
  progress: CaseProgress;
  highlight: string[];
  onAdd: (h: Omit<Hypothesis, "id">) => void;
  onRemove: (id: string) => void;
}

export function EvidencePanel({ detail, progress, highlight, onAdd, onRemove }: EvidenceProps) {
  const n = names(detail);
  return (
    <ul className="space-y-3" aria-label="Evidence">
      {detail.evidence.map((e) => (
        <li key={e.id} className={highlight.includes(e.id) ? "rounded-sm ring-1 ring-verdigris" : undefined}>
          <Expandable
            title={e.title}
            meta={
              <span className="inline-flex flex-wrap items-center gap-2">
                <span>{KIND_LABEL[e.kind]}</span>
                {e.location_id && <span>· {n.locations[e.location_id]}</span>}
                <SourceTag source={e.affects_solution ? "fact" : "background"} />
              </span>
            }
          >
            <EvidenceBody evidence={e} detail={detail} progress={progress} n={n} onAdd={onAdd} onRemove={onRemove} />
          </Expandable>
        </li>
      ))}
    </ul>
  );
}

function EvidenceBody({
  evidence,
  detail,
  progress,
  n,
  onAdd,
  onRemove,
}: { evidence: Evidence; detail: CaseDetail; progress: CaseProgress; n: ReturnType<typeof names> } & Pick<EvidenceProps, "onAdd" | "onRemove">) {
  const [target, setTarget] = useState("");
  const [stance, setStance] = useState<Stance>("implicates");
  const formId = useId();
  const links = progress.hypotheses.filter((h) => h.evidenceId === evidence.id);

  const submit = () => {
    if (!target) return;
    const [targetType, targetId] = target.split(":") as ["suspect" | "event", string];
    onAdd({ evidenceId: evidence.id, targetType, targetId, stance });
    setTarget("");
  };

  return (
    <div className="space-y-3">
      <p className="text-paper">{evidence.description}</p>
      <p className="text-xs text-paper-muted">
        {evidence.affects_solution
          ? `Bears on the solution (formal fact ${evidence.constraint_ids.join(", ")}).`
          : "Background: it does not change who did what."}
      </p>
      {evidence.suspect_ids.length > 0 && (
        <p className="text-paper-muted">Concerns: {evidence.suspect_ids.map((id) => n.suspects[id]).join(", ")}</p>
      )}
      {evidence.event_ids.length > 0 && (
        <p className="text-paper-muted">Timeline: {evidence.event_ids.map((id) => n.events[id]).join(", ")}</p>
      )}

      <div>
        <h4 className="text-xs uppercase tracking-wider text-paper-muted">Your connections</h4>
        {links.length === 0 && <p className="mt-1 text-paper-muted">None yet.</p>}
        <ul className="mt-1 space-y-1">
          {links.map((h) => (
            <li key={h.id} className="flex flex-wrap items-center gap-2">
              <SourceTag source="theory" />
              <span className="text-paper">
                {STANCE_LABEL[h.stance]} {h.targetType === "suspect" ? n.suspects[h.targetId] : n.events[h.targetId]}
              </span>
              <button type="button" className={smallButton} onClick={() => onRemove(h.id)} aria-label={`Remove connection to ${h.targetType === "suspect" ? n.suspects[h.targetId] : n.events[h.targetId]}`}>
                Remove
              </button>
            </li>
          ))}
        </ul>
        <div className="mt-2 flex flex-wrap items-end gap-2" role="group" aria-label={`Connect ${evidence.title}`}>
          <label className="text-xs text-paper-muted" htmlFor={`${formId}-stance`}>
            This evidence
          </label>
          <select
            id={`${formId}-stance`}
            value={stance}
            onChange={(e) => setStance(e.target.value as Stance)}
            className="rounded-sm border border-paper/20 bg-ink-raised px-2 py-1 text-sm text-paper"
          >
            {(Object.keys(STANCE_LABEL) as Stance[]).map((s) => (
              <option key={s} value={s}>
                {STANCE_LABEL[s]}
              </option>
            ))}
          </select>
          <label className="sr-only" htmlFor={`${formId}-target`}>
            Connect to
          </label>
          <select
            id={`${formId}-target`}
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            className="rounded-sm border border-paper/20 bg-ink-raised px-2 py-1 text-sm text-paper"
          >
            <option value="">Choose…</option>
            <optgroup label="Suspects">
              {detail.suspects.map((s) => (
                <option key={s.id} value={`suspect:${s.id}`}>
                  {s.name}
                </option>
              ))}
            </optgroup>
            <optgroup label="Timeline events">
              {detail.timeline.map((ev) => (
                <option key={ev.id} value={`event:${ev.id}`}>
                  {ev.title}
                </option>
              ))}
            </optgroup>
          </select>
          <button type="button" className={smallButton} disabled={!target} onClick={submit}>
            Add connection
          </button>
        </div>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ timeline

export function TimelinePanel({ detail }: { detail: CaseDetail }) {
  const n = names(detail);
  const known = detail.timeline.filter((e) => e.sequence !== null);
  const unknown = detail.timeline.filter((e) => e.sequence === null);
  const related = (ev: CaseEvent) => detail.evidence.filter((e) => e.event_ids.includes(ev.id)).map((e) => e.title);
  const item = (ev: CaseEvent) => (
    <li key={ev.id} className="relative border-l border-paper/20 pb-5 pl-5 last:pb-0">
      <span aria-hidden="true" className={`absolute -left-[5px] top-1.5 h-2.5 w-2.5 rounded-full ${ev.certainty === "unknown" ? "border border-paper/40 bg-ink" : "bg-brass"}`} />
      <p className="font-mono text-xs uppercase tracking-wider text-brass">
        {ev.time ?? "Time unknown"}
        {ev.certainty !== "confirmed" && <span className="ml-2 text-paper-muted">({ev.certainty})</span>}
      </p>
      <h3 className="mt-1 text-paper">{ev.title}</h3>
      <p className="mt-1 text-sm text-paper-muted">{ev.description}</p>
      {ev.location_id && <p className="mt-1 text-xs text-paper-muted">Location: {n.locations[ev.location_id]}</p>}
      {related(ev).length > 0 && <p className="mt-1 text-xs text-paper-muted">Evidence: {related(ev).join(", ")}</p>}
    </li>
  );
  return (
    <div className="space-y-6">
      <section aria-labelledby="known-order-heading">
        <h2 id="known-order-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
          Known sequence
        </h2>
        <ol className="mt-3">{known.map(item)}</ol>
      </section>
      {unknown.length > 0 && (
        <section aria-labelledby="unknown-order-heading">
          <h2 id="unknown-order-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
            Order not established
          </h2>
          <p className="mt-1 text-sm text-paper-muted">These events happened, but when they fit into the sequence is not known.</p>
          <ul className="mt-3">{unknown.map(item)}</ul>
        </section>
      )}
    </div>
  );
}

// --------------------------------------------------------------------- board

export function BoardPanel({ detail, progress, onRemove }: { detail: CaseDetail; progress: CaseProgress; onRemove: (id: string) => void }) {
  const n = names(detail);
  return (
    <div className="space-y-8">
      <section aria-labelledby="theory-heading">
        <div className="flex flex-wrap items-center gap-2">
          <h2 id="theory-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
            Your working theory
          </h2>
          <SourceTag source="theory" />
        </div>
        <div className="mt-3 max-w-full overflow-x-auto">
          <table className="min-w-full border-collapse text-sm">
            <thead>
              <tr>
                <th scope="col" className="p-2 text-left text-paper-muted">
                  Suspect
                </th>
                {detail.questions.map((q) => (
                  <th key={q.category} scope="col" className="p-2 text-left text-paper-muted">
                    {q.category_name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {detail.suspects.map((s) => (
                <tr key={s.id} className="border-t border-paper/10">
                  <th scope="row" className="p-2 text-left font-normal text-paper">
                    {s.name}
                  </th>
                  {detail.questions.map((q) => {
                    const answer = answerFor(detail, progress.draft, q.category, s.id);
                    return (
                      <td key={q.category} className="p-2 text-paper">
                        {answer ? n.entities[answer] : <span className="text-paper-muted">?</span>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-xs text-paper-muted">Edit your theory on the Accusation tab. It is only a draft until the server checks it.</p>
      </section>

      <section aria-labelledby="connections-heading">
        <div className="flex flex-wrap items-center gap-2">
          <h2 id="connections-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
            Your evidence connections
          </h2>
          <SourceTag source="theory" />
        </div>
        {progress.hypotheses.length === 0 ? (
          <p className="mt-2 text-sm text-paper-muted">No connections yet. Open an evidence item to connect it to a suspect or event.</p>
        ) : (
          <ul className="mt-2 space-y-1 text-sm">
            {progress.hypotheses.map((h) => (
              <li key={h.id} className="flex flex-wrap items-center gap-2">
                <span className="text-paper">
                  {n.evidence[h.evidenceId]} {STANCE_LABEL[h.stance]}{" "}
                  {h.targetType === "suspect" ? n.suspects[h.targetId] : n.events[h.targetId]}
                </span>
                <button type="button" className={smallButton} onClick={() => onRemove(h.id)}>
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <ProvenFacts detail={detail} facts={progress.facts} />
    </div>
  );
}

export function ProvenFacts({ detail, facts }: { detail: CaseDetail; facts: ProvenFact[] }) {
  const n = names(detail);
  return (
    <section aria-labelledby="proven-heading">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="proven-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-verdigris">
          Proven by the evidence
        </h2>
        <SourceTag source="proven" />
      </div>
      {facts.length === 0 ? (
        <p className="mt-2 text-sm text-paper-muted">Nothing yet. Facts appear here when you add a hint from the solver.</p>
      ) : (
        <ul className="mt-2 space-y-2 text-sm">
          {facts.map((f) => (
            <li key={`${f.kind}-${f.entity}-${f.suspect}`} className="rounded-sm border border-verdigris/30 p-2">
              <p className="text-paper">
                {f.kind === "assignment"
                  ? `${n.suspects[f.suspect]}: ${n.entities[f.entity]}`
                  : `${n.suspects[f.suspect]}: not ${n.entities[f.entity]}`}
              </p>
              <p className="text-xs text-paper-muted">{f.explanation}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function RestartConfirm({ onConfirm, onCancel }: { onConfirm: () => void; onCancel: () => void }) {
  return (
    <div role="group" aria-label="Confirm restart" className="rounded-sm border border-paper/20 p-3 text-sm text-paper">
      <p>Restart clears your theory, connections, proven facts, and result. Your notes are kept.</p>
      <div className="mt-2 flex gap-3">
        <button type="button" className={secondaryButton} onClick={onConfirm}>
          Yes, restart
        </button>
        <button type="button" className={smallButton} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </div>
  );
}

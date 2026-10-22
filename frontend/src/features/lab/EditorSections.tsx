import { useState } from "react";

import type { PuzzleDetail } from "../../api/arena";
import type { ConstraintType, LabCategory, LabContent, ValidationReport } from "../../api/lab";
import { secondaryButton, smallButton } from "../../components/buttons";
import { gridShape, setMark, type Marks, type MarkValue } from "../arena/gridModel";
import { PuzzleGrid } from "../arena/PuzzleGrid";
import { ConstraintEditor } from "./ConstraintEditor";
import {
  allIds,
  anchorOf,
  brokenReferences,
  cluesReferencing,
  CONSTRAINT_LABELS,
  entityNames,
  LIMITS,
  newConstraint,
  nextClueId,
  nextConstraintId,
  sizesEqual,
  uniqueId,
} from "./draftModel";
import { StatusBadge } from "./StatusBadge";

const field = "max-w-full min-w-0 rounded-sm border border-paper/20 bg-ink-raised px-2 py-1.5 text-sm text-paper";
const heading = "font-mono text-xs uppercase tracking-[0.2em] text-brass";

type Update = (change: (c: LabContent) => LabContent) => void;

// ------------------------------------------------------------------ details

export function DetailsSection({ content, update }: { content: LabContent; update: Update }) {
  const text = (key: "title" | "slug" | "summary" | "instructions", label: string, max: number, area = false) => (
    <label className="flex flex-col gap-1 text-sm text-paper-muted">
      {label}
      {area ? (
        <textarea className={field} rows={3} maxLength={max} value={content[key]} onChange={(e) => update((c) => ({ ...c, [key]: e.target.value }))} />
      ) : (
        <input className={field} maxLength={max} value={content[key]} onChange={(e) => update((c) => ({ ...c, [key]: e.target.value }))} />
      )}
    </label>
  );
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {text("title", "Title", 120)}
      {text("slug", "Slug (address in the Arena: lowercase, digits, hyphens)", 80)}
      <div className="sm:col-span-2">{text("summary", "Short description (puzzle list)", 300, true)}</div>
      <div className="sm:col-span-2">{text("instructions", "Instructions for players", 2000, true)}</div>
      <label className="flex flex-col gap-1 text-sm text-paper-muted">
        Difficulty
        <select className={field} value={content.difficulty} onChange={(e) => update((c) => ({ ...c, difficulty: e.target.value as LabContent["difficulty"] }))}>
          <option value="easy">Easy</option>
          <option value="medium">Medium</option>
          <option value="hard">Hard</option>
        </select>
      </label>
      <label className="flex flex-col gap-1 text-sm text-paper-muted">
        Puzzle type
        <select className={field} value={content.puzzle_type} onChange={(e) => update((c) => ({ ...c, puzzle_type: e.target.value as LabContent["puzzle_type"] }))}>
          <option value="grid">Logic grid</option>
          <option value="ordering">Ordering</option>
          <option value="truth">Truth &amp; lies</option>
        </select>
      </label>
    </div>
  );
}

// --------------------------------------------------------------------- grid

export function GridSection({ content, update }: { content: LabContent; update: Update }) {
  const [pending, setPending] = useState<{ ids: string[]; label: string; apply: () => void } | null>(null);
  const anchor = anchorOf(content);
  const broken = brokenReferences(content);

  const confirmRemoval = (ids: string[], label: string, apply: () => void) => {
    const affected = cluesReferencing(content, ids);
    if (affected.length === 0) apply();
    else setPending({ ids, label, apply });
  };

  const setCategory = (i: number, change: (c: LabCategory) => LabCategory) =>
    update((c) => ({ ...c, categories: c.categories.map((cat, j) => (j === i ? change(cat) : cat)) }));

  const addCategory = () =>
    update((c) => {
      const taken = allIds(c);
      const id = uniqueId("category", taken);
      const size = c.categories[0]?.entities.length ?? 3;
      const names = new Set<string>([...taken, id]);
      const entities = Array.from({ length: size }, (_, n) => {
        const eid = uniqueId(`${id}-${n + 1}`, names);
        names.add(eid);
        return { id: eid, name: `Item ${n + 1}` };
      });
      return { ...c, categories: [...c.categories, { id, name: "New category", ordered: false, entities }] };
    });

  return (
    <div className="space-y-6">
      {!sizesEqual(content) && (
        <p role="alert" className="rounded-sm border-l-2 border-evidence pl-3 text-sm text-paper">
          Categories have different numbers of items. Every category needs the same number, one per row.
        </p>
      )}
      {Object.keys(broken).length > 0 && (
        <p role="alert" className="rounded-sm border-l-2 border-evidence pl-3 text-sm text-paper">
          {Object.keys(broken).length} clue(s) refer to items or categories that no longer exist. Fix or delete them on the
          Clues tab; they are never rewritten automatically.
        </p>
      )}
      {pending && (
        <div role="alertdialog" aria-label="Confirm removal" className="rounded-sm border border-evidence/60 p-4 text-sm text-paper">
          <p>
            Removing {pending.label} will leave {cluesReferencing(content, pending.ids).length} clue(s) referring to something
            that no longer exists. They will be marked for you to fix or delete.
          </p>
          <div className="mt-3 flex gap-2">
            <button type="button" className={secondaryButton} onClick={() => { pending.apply(); setPending(null); }}>
              Remove anyway
            </button>
            <button type="button" className={smallButton} onClick={() => setPending(null)}>
              Keep it
            </button>
          </div>
        </div>
      )}

      {content.categories.map((cat, i) => (
        <fieldset key={cat.id} className="rounded-sm border border-paper/15 p-4">
          <legend className="px-1 text-sm text-paper">{cat.name || `Category ${i + 1}`}</legend>
          <div className="flex flex-wrap items-end gap-3">
            <label className="flex min-w-0 max-w-full flex-col gap-1 text-xs text-paper-muted">
              Category name
              <input className={field} maxLength={120} value={cat.name} onChange={(e) => setCategory(i, (c) => ({ ...c, name: e.target.value }))} />
            </label>
            <label className="flex items-center gap-2 text-sm text-paper-muted">
              <input type="radio" name="anchor" checked={anchor?.id === cat.id} onChange={() => update((c) => ({ ...c, anchor: cat.id }))} />
              Rows of the grid
            </label>
            <label className="flex items-center gap-2 text-sm text-paper-muted">
              <input type="checkbox" checked={cat.ordered ?? false} onChange={(e) => setCategory(i, (c) => ({ ...c, ordered: e.target.checked }))} />
              Ordered (first to last)
            </label>
            {content.categories.length > 2 && (
              <button
                type="button"
                className={smallButton}
                onClick={() =>
                  confirmRemoval([cat.id, ...cat.entities.map((e) => e.id)], `the category ${cat.name}`, () =>
                    update((c) => ({ ...c, categories: c.categories.filter((x) => x.id !== cat.id), anchor: c.anchor === cat.id ? null : c.anchor })),
                  )
                }
              >
                Remove category
              </button>
            )}
          </div>
          <ol className="mt-3 space-y-2">
            {cat.entities.map((e, n) => (
              <li key={e.id} className="flex flex-wrap items-center gap-2">
                <input
                  aria-label={`${cat.name} item ${n + 1} name`}
                  className={field}
                  maxLength={120}
                  value={e.name}
                  onChange={(ev) => setCategory(i, (c) => ({ ...c, entities: c.entities.map((x) => (x.id === e.id ? { ...x, name: ev.target.value } : x)) }))}
                />
                <span className="font-mono text-[0.65rem] text-paper-muted">id {e.id}</span>
                {cat.ordered && n > 0 && (
                  <button
                    type="button"
                    className={smallButton}
                    aria-label={`Move ${e.name} earlier`}
                    onClick={() =>
                      setCategory(i, (c) => {
                        const list = [...c.entities];
                        [list[n - 1], list[n]] = [list[n]!, list[n - 1]!];
                        return { ...c, entities: list };
                      })
                    }
                  >
                    ↑
                  </button>
                )}
                <button
                  type="button"
                  className={smallButton}
                  aria-label={`Remove ${e.name}`}
                  onClick={() =>
                    confirmRemoval([e.id], e.name, () => setCategory(i, (c) => ({ ...c, entities: c.entities.filter((x) => x.id !== e.id) })))
                  }
                >
                  Remove
                </button>
              </li>
            ))}
          </ol>
          {cat.entities.length < LIMITS.entities && (
            <button
              type="button"
              className={`${smallButton} mt-3`}
              onClick={() =>
                update((c) => {
                  const id = uniqueId(`${cat.id}-${cat.entities.length + 1}`, allIds(c));
                  return { ...c, categories: c.categories.map((x) => (x.id === cat.id ? { ...x, entities: [...x.entities, { id, name: `Item ${x.entities.length + 1}` }] } : x)) };
                })
              }
            >
              Add item to {cat.name || "category"}
            </button>
          )}
        </fieldset>
      ))}
      {content.categories.length < LIMITS.categories && (
        <button type="button" className={secondaryButton} onClick={addCategory}>
          Add category
        </button>
      )}
    </div>
  );
}

// -------------------------------------------------------------------- clues

export function CluesSection({ content, update, report }: { content: LabContent; update: Update; report: ValidationReport | null }) {
  const [newType, setNewType] = useState<Record<string, ConstraintType>>({});
  const broken = brokenReferences(content);
  const names = entityNames(content);
  const issuesFor = (clueId: string) => (report?.issues ?? []).filter((i) => i.clue_id === clueId);
  const setClue = (id: string, change: (clue: LabContent["clues"][number]) => LabContent["clues"][number]) =>
    update((c) => ({ ...c, clues: c.clues.map((x) => (x.id === id ? change(x) : x)) }));

  return (
    <div className="space-y-4">
      <p className="text-sm text-paper-muted">
        Each clue has text for players and one or more formal constraints for the solver. The solver never reads the text:
        you are responsible for making the wording say exactly what the constraints say.
      </p>
      {content.clues.length === 0 && <p className="text-paper-muted">No clues yet.</p>}
      {content.clues.map((clue, i) => (
        <section key={clue.id} aria-label={`Clue ${i + 1}`} className={`rounded-sm border p-4 ${broken[clue.id] || issuesFor(clue.id).length ? "border-evidence/60" : "border-paper/15"}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-display text-lg text-paper">Clue {i + 1}</h3>
            <button type="button" className={smallButton} onClick={() => update((c) => ({ ...c, clues: c.clues.filter((x) => x.id !== clue.id) }))}>
              Delete clue
            </button>
          </div>
          {broken[clue.id] && (
            <p role="alert" className="mt-2 text-sm text-evidence">
              Refers to removed items: {broken[clue.id]!.join(", ")}. Choose new items or delete the constraint.
            </p>
          )}
          {issuesFor(clue.id).map((issue) => (
            <p key={issue.path + issue.code} className="mt-2 text-sm text-evidence">
              {issue.message}
            </p>
          ))}
          <label className="mt-3 flex flex-col gap-1 text-sm text-paper-muted">
            Clue text (shown to players)
            <textarea className={field} rows={2} maxLength={1000} value={clue.text} onChange={(e) => setClue(clue.id, (x) => ({ ...x, text: e.target.value }))} />
          </label>
          <div className="mt-3 space-y-3">
            {clue.constraints.map((k, n) => (
              <div key={k.id} className="rounded-sm border border-paper/10 p-3">
                <div className="mb-2 flex items-center justify-between">
                  <span className="font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">
                    Constraint {k.id} · {k.type.replace("_", " ")}
                  </span>
                  <button
                    type="button"
                    className={smallButton}
                    aria-label={`Remove constraint ${k.id} from clue ${i + 1}`}
                    onClick={() => setClue(clue.id, (x) => ({ ...x, constraints: x.constraints.filter((y) => y.id !== k.id) }))}
                  >
                    Remove
                  </button>
                </div>
                <ConstraintEditor
                  ctx={{ content, label: `Clue ${i + 1} constraint ${n + 1}` }}
                  k={k}
                  onChange={(next) => setClue(clue.id, (x) => ({ ...x, constraints: x.constraints.map((y) => (y.id === k.id ? next : y)) }))}
                />
              </div>
            ))}
          </div>
          {clue.constraints.length < LIMITS.constraintsPerClue && (
            <div className="mt-3 flex flex-wrap items-end gap-2">
              <label className="flex min-w-0 max-w-full flex-col gap-1 text-xs text-paper-muted">
                Add a constraint
                <select
                  aria-label={`New constraint type for clue ${i + 1}`}
                  className={field}
                  value={newType[clue.id] ?? "same"}
                  onChange={(e) => setNewType({ ...newType, [clue.id]: e.target.value as ConstraintType })}
                >
                  {(Object.keys(CONSTRAINT_LABELS) as ConstraintType[]).map((t) => (
                    <option key={t} value={t}>
                      {CONSTRAINT_LABELS[t]}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                className={smallButton}
                onClick={() =>
                  update((c) => ({
                    ...c,
                    clues: c.clues.map((x) => (x.id === clue.id ? { ...x, constraints: [...x.constraints, newConstraint(newType[clue.id] ?? "same", nextConstraintId(c))] } : x)),
                  }))
                }
              >
                Add constraint
              </button>
            </div>
          )}
        </section>
      ))}
      {content.clues.length < LIMITS.clues && (
        <button
          type="button"
          className={secondaryButton}
          onClick={() => update((c) => ({ ...c, clues: [...c.clues, { id: nextClueId(c), text: "", constraints: [newConstraint("same", nextConstraintId(c))] }] }))}
        >
          Add clue
        </button>
      )}
      <p className="text-xs text-paper-muted">Items: {Object.values(names).join(", ")}</p>
    </div>
  );
}

// --------------------------------------------------------------- validation

export function ValidationSection({ report, stale, content }: { report: ValidationReport | null; stale: boolean; content: LabContent }) {
  if (!report) return <p className="text-paper-muted">Not validated yet. Use “Validate” to check this draft with the solver on the server.</p>;
  const s = report.solver;
  const clueNumber = (id: string) => content.clues.findIndex((c) => c.id === id) + 1;
  return (
    <div className="space-y-5">
      {stale && (
        <p role="status" className="rounded-sm border-l-2 border-brass pl-3 text-sm text-paper">
          The draft changed after this check. Validate again before publishing.
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <StatusBadge status={s ? s.status : "INVALID"} />
        <span className="text-sm text-paper-muted">Checked revision {report.revision}</span>
      </div>

      {!report.definition_valid && (
        <section aria-labelledby="issues-heading">
          <h3 id="issues-heading" className={heading}>
            Problems in the definition
          </h3>
          <ul className="mt-2 space-y-1 text-sm">
            {report.issues.map((i) => (
              <li key={i.path + i.code} className="text-paper">
                {i.clue_id ? `Clue ${clueNumber(i.clue_id)}: ` : ""}
                {i.message} <span className="font-mono text-xs text-paper-muted">({i.path})</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {s && (
        <section aria-labelledby="solver-heading">
          <h3 id="solver-heading" className={heading}>
            Solver result
          </h3>
          <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            <dt className="text-paper-muted">Proven</dt>
            <dd className="text-paper">{s.proven ? "Yes" : "No: the search was cut short, so nothing is proven"}</dd>
            <dt className="text-paper-muted">Exhaustive search</dt>
            <dd className="text-paper">{s.exhaustive ? "Yes" : "No"}</dd>
            <dt className="text-paper-muted">Solutions found</dt>
            <dd className="text-paper">
              {s.solutions_found}
              {s.proven_solution_count !== null ? " (exact)" : s.status === "MULTIPLE" ? " (stopped at 2: at least two exist)" : ""}
            </dd>
            <dt className="text-paper-muted">Search</dt>
            <dd className="text-paper">
              {s.nodes} guesses, {s.forced_deductions} direct deductions, {s.elapsed_ms} ms
            </dd>
            <dt className="text-paper-muted">Limits</dt>
            <dd className="text-paper">
              {s.limits.max_nodes} guesses, {s.limits.max_time_ms} ms{s.stop_reason ? `; stopped by ${s.stop_reason.replace("_", " ")}` : ""}
            </dd>
          </dl>
          {s.contradiction && (
            <p className="mt-3 text-sm text-paper">
              Contradiction: {s.contradiction}
              {s.contradiction_clue_ids.length > 0 && ` (clues ${s.contradiction_clue_ids.map(clueNumber).join(", ")})`}
            </p>
          )}
          {s.ambiguities.length > 0 && (
            <div className="mt-3 text-sm text-paper">
              <p>These items can be placed in more than one way:</p>
              <ul className="mt-1 list-disc pl-5">
                {s.ambiguities.map((a) => (
                  <li key={a.entity}>
                    {a.entity_name}: {a.rows.join(" or ")}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {s.solution && (
            <div className="mt-4">
              <h4 className="text-sm text-paper">Solution (author only, never shown to players)</h4>
              <p className="text-xs text-paper-muted">{s.solution_verified ? "Independently verified against every constraint." : "Verification failed."}</p>
              <div className="mt-2 max-w-full overflow-x-auto">
                <table className="border-collapse text-sm">
                  <tbody>
                    {Object.entries(s.solution).map(([row, cells]) => (
                      <tr key={row} className="border-t border-paper/10">
                        <th scope="row" className="p-1.5 pr-4 text-left font-normal text-paper">
                          {row}
                        </th>
                        {Object.entries(cells).filter(([cat]) => cat !== anchorOf(content)?.id).map(([cat, value]) => (
                          <td key={cat} className="p-1.5 pr-4 text-paper-muted">
                            {value}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>
      )}

      <section aria-labelledby="blockers-heading">
        <h3 id="blockers-heading" className={heading}>
          Publication
        </h3>
        {report.eligible_to_publish ? (
          <p className="mt-2 text-sm text-verdigris">✓ Eligible to publish (the server checks again when you publish).</p>
        ) : (
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-paper">
            {report.publish_blockers.map((b) => (
              <li key={b}>{b}</li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

// ------------------------------------------------------------------ preview

export function PreviewSection({ preview }: { preview: PuzzleDetail }) {
  const [marks, setMarks] = useState<Marks>({});
  const shape = gridShape(preview);
  return (
    <div className="space-y-5">
      <p role="note" className="rounded-sm border-l-2 border-brass pl-3 text-sm text-paper-muted">
        Player preview of the last saved revision. Nothing is published, and marks here are not saved.
      </p>
      <h3 className="font-display text-2xl text-paper">{preview.title}</h3>
      <p className="text-paper-muted">{preview.instructions || "(no instructions yet)"}</p>
      <ol className="space-y-2">
        {preview.clues.map((clue) => (
          <li key={clue.id} className="rounded-sm border border-paper/10 p-3 text-sm text-paper">
            <span className="mr-2 font-mono text-xs text-brass">{clue.number}.</span>
            {clue.text}
            {clue.statements.length > 0 && (
              <ul className="mt-2 space-y-1 border-l border-paper/15 pl-3 text-paper-muted">
                {clue.statements.map((s) => (
                  <li key={s.id}>
                    {s.speaker_name && <span className="text-paper">{s.speaker_name}: </span>}“{s.text}”
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
      {shape ? (
        <PuzzleGrid
          shape={shape}
          marks={marks}
          readOnly={false}
          highlight={null}
          onSet={(entity: string, row: string, value: MarkValue | null) => {
            const r = setMark(shape, marks, entity, row, value);
            if (r.ok) setMarks(r.marks);
          }}
        />
      ) : (
        <p className="text-paper-muted">This layout cannot be drawn as a grid yet.</p>
      )}
    </div>
  );
}

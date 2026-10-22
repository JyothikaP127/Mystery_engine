import type { Claim, ClaimType, LabConstraint, LabContent, Statement } from "../../api/lab";
import { smallButton } from "../../components/buttons";
import { anchorOf, atomDefaults, CLAIM_LABELS, CONSTRAINT_LABELS, LIMITS } from "./draftModel";

const field = "max-w-full min-w-0 rounded-sm border border-paper/20 bg-ink-raised px-2 py-1 text-sm text-paper";

interface Ctx {
  content: LabContent;
  label: string; // accessible prefix, e.g. "Clue 2 constraint 1"
}

/** All items grouped by category; a value that no longer exists stays visible as missing. */
function EntitySelect({ ctx, value, onChange, label, only }: { ctx: Ctx; value?: string; onChange: (v: string) => void; label: string; only?: "rows" | "non-anchor" }) {
  const anchor = anchorOf(ctx.content);
  const cats = ctx.content.categories.filter((c) =>
    only === "rows" ? c.id === anchor?.id : only === "non-anchor" ? c.id !== anchor?.id : true,
  );
  const exists = !value || cats.some((c) => c.entities.some((e) => e.id === value));
  return (
    <label className="flex min-w-0 max-w-full flex-col gap-1 text-xs text-paper-muted">
      {label}
      <select aria-label={`${ctx.label} ${label}`} className={`${field} ${exists ? "" : "border-evidence text-evidence"}`} value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
        <option value="">Choose…</option>
        {!exists && <option value={value}>Missing item: {value}</option>}
        {cats.map((c) => (
          <optgroup key={c.id} label={c.name}>
            {c.entities.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
    </label>
  );
}

function OrderedSelect({ ctx, value, onChange }: { ctx: Ctx; value?: string; onChange: (v: string) => void }) {
  const ordered = ctx.content.categories.filter((c) => c.ordered);
  return (
    <label className="flex min-w-0 max-w-full flex-col gap-1 text-xs text-paper-muted">
      Ordered by
      <select aria-label={`${ctx.label} ordered by`} className={field} value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
        <option value="">{ordered.length ? "Choose…" : "No ordered category yet"}</option>
        {ordered.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
        {value && !ordered.some((c) => c.id === value) && <option value={value}>Missing or unordered: {value}</option>}
      </select>
    </label>
  );
}

function OffsetInput({ ctx, value, onChange }: { ctx: Ctx; value?: number; onChange: (v: number) => void }) {
  return (
    <label className="flex min-w-0 max-w-full flex-col gap-1 text-xs text-paper-muted">
      Places (N)
      <input
        aria-label={`${ctx.label} offset`}
        type="number"
        className={`${field} w-20`}
        value={value ?? 1}
        min={-(LIMITS.entities - 1)}
        max={LIMITS.entities - 1}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </label>
  );
}

/** Fields for one relation between two items (shared by constraints and claims). */
function RelationFields({ ctx, node, onChange }: { ctx: Ctx; node: { type: string; a?: string; b?: string; by?: string; offset?: number }; onChange: (patch: Partial<Claim & LabConstraint>) => void }) {
  const ordered = ["before", "after", "adjacent", "offset"].includes(node.type);
  return (
    <div className="flex flex-wrap items-end gap-2">
      <EntitySelect ctx={ctx} label="A" value={node.a} onChange={(a) => onChange({ a })} />
      <EntitySelect ctx={ctx} label="B" value={node.b} onChange={(b) => onChange({ b })} />
      {ordered && <OrderedSelect ctx={ctx} value={node.by} onChange={(by) => onChange({ by })} />}
      {node.type === "offset" && <OffsetInput ctx={ctx} value={node.offset} onChange={(offset) => onChange({ offset })} />}
    </div>
  );
}

export function ClaimEditor({ ctx, claim, onChange, depth = 1 }: { ctx: Ctx; claim: Claim; onChange: (c: Claim) => void; depth?: number }) {
  const types = (Object.keys(CLAIM_LABELS) as ClaimType[]).filter(
    (t) => depth < LIMITS.claimDepth || !["not", "and", "or", "iff"].includes(t),
  );
  const child = (c: Claim, update: (c: Claim) => void, suffix: string) => (
    <div className="border-l border-paper/15 pl-3">
      <ClaimEditor ctx={{ ...ctx, label: `${ctx.label} ${suffix}` }} claim={c} onChange={update} depth={depth + 1} />
    </div>
  );
  return (
    <div className="space-y-2">
      <label className="flex min-w-0 max-w-full flex-col gap-1 text-xs text-paper-muted">
        Statement form
        <select aria-label={`${ctx.label} statement form`} className={field} value={claim.type} onChange={(e) => onChange(atomDefaults(e.target.value as ClaimType))}>
          {types.map((t) => (
            <option key={t} value={t}>
              {CLAIM_LABELS[t]}
            </option>
          ))}
        </select>
      </label>
      {claim.type === "not" && child(claim.claim ?? { type: "same" }, (c) => onChange({ ...claim, claim: c }), "inner")}
      {(claim.type === "and" || claim.type === "or") && (
        <div className="space-y-2">
          {(claim.claims ?? []).map((c, i) => (
            <div key={i} className="flex items-start gap-2">
              {child(c, (n) => onChange({ ...claim, claims: claim.claims!.map((x, j) => (j === i ? n : x)) }), `part ${i + 1}`)}
              {(claim.claims?.length ?? 0) > 2 && (
                <button type="button" className={smallButton} onClick={() => onChange({ ...claim, claims: claim.claims!.filter((_, j) => j !== i) })}>
                  Remove part
                </button>
              )}
            </div>
          ))}
          {(claim.claims?.length ?? 0) < 8 && (
            <button type="button" className={smallButton} onClick={() => onChange({ ...claim, claims: [...(claim.claims ?? []), { type: "same" }] })}>
              Add part
            </button>
          )}
        </div>
      )}
      {claim.type === "iff" && (
        <div className="space-y-2">
          {child(claim.left ?? { type: "same" }, (c) => onChange({ ...claim, left: c }), "left")}
          <p className="text-xs text-paper-muted">…is true exactly when…</p>
          {child(claim.right ?? { type: "same" }, (c) => onChange({ ...claim, right: c }), "right")}
        </div>
      )}
      {!["not", "and", "or", "iff"].includes(claim.type) && (
        <RelationFields ctx={ctx} node={claim} onChange={(patch) => onChange({ ...claim, ...patch })} />
      )}
    </div>
  );
}

function StatementsEditor({ ctx, k, onChange }: { ctx: Ctx; k: LabConstraint; onChange: (k: LabConstraint) => void }) {
  const statements = k.statements ?? [];
  const update = (i: number, s: Statement) => onChange({ ...k, statements: statements.map((x, j) => (j === i ? s : x)) });
  const nextId = () => {
    const used = new Set(statements.map((s) => s.id));
    for (let i = 1; ; i++) if (!used.has(`s${i}`)) return `s${i}`;
  };
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-3">
        {(["min_true", "max_true"] as const).map((f) => (
          <label key={f} className="flex flex-col gap-1 text-xs text-paper-muted">
            {f === "min_true" ? "At least true" : "At most true"}
            <input
              aria-label={`${ctx.label} ${f === "min_true" ? "at least true" : "at most true"}`}
              type="number"
              min={0}
              max={statements.length}
              className={`${field} w-20`}
              value={k[f] ?? 0}
              onChange={(e) => onChange({ ...k, [f]: Number(e.target.value) })}
            />
          </label>
        ))}
      </div>
      {statements.map((s, i) => (
        <fieldset key={s.id} className="space-y-2 rounded-sm border border-paper/10 p-3">
          <legend className="px-1 text-xs text-paper-muted">Statement {i + 1}</legend>
          <EntitySelect ctx={{ ...ctx, label: `${ctx.label} statement ${i + 1}` }} label="Speaker (optional)" value={s.speaker ?? ""} onChange={(v) => update(i, { ...s, speaker: v || null })} />
          <label className="flex min-w-0 max-w-full flex-col gap-1 text-xs text-paper-muted">
            What they say (shown to players)
            <input aria-label={`${ctx.label} statement ${i + 1} text`} className={field} value={s.text ?? ""} maxLength={1000} onChange={(e) => update(i, { ...s, text: e.target.value })} />
          </label>
          <ClaimEditor ctx={{ ...ctx, label: `${ctx.label} statement ${i + 1}` }} claim={s.claim} onChange={(c) => update(i, { ...s, claim: c })} />
          {statements.length > 1 && (
            <button type="button" className={smallButton} onClick={() => onChange({ ...k, statements: statements.filter((_, j) => j !== i) })}>
              Remove statement
            </button>
          )}
        </fieldset>
      ))}
      {statements.length < 20 && (
        <button type="button" className={smallButton} onClick={() => onChange({ ...k, statements: [...statements, { id: nextId(), text: "", claim: { type: "same" } }] })}>
          Add statement
        </button>
      )}
    </div>
  );
}

export function ConstraintEditor({ ctx, k, onChange }: { ctx: Ctx; k: LabConstraint; onChange: (k: LabConstraint) => void }) {
  return (
    <div className="space-y-2">
      <p className="text-xs text-paper-muted">{CONSTRAINT_LABELS[k.type]}</p>
      {(k.type === "same" || k.type === "different" || ["before", "after", "adjacent", "offset"].includes(k.type)) && (
        <RelationFields ctx={ctx} node={k} onChange={(patch) => onChange({ ...k, ...patch })} />
      )}
      {(k.type === "fixed" || k.type === "excluded") && (
        <div className="flex flex-wrap gap-2">
          <EntitySelect ctx={ctx} label="Item" only="non-anchor" value={k.entity} onChange={(entity) => onChange({ ...k, entity })} />
          <EntitySelect ctx={ctx} label="Row" only="rows" value={k.row} onChange={(row) => onChange({ ...k, row })} />
        </div>
      )}
      {k.type === "all_different" && (
        <fieldset className="flex flex-wrap gap-x-4 gap-y-1">
          <legend className="text-xs text-paper-muted">Items that must be in different rows</legend>
          {ctx.content.categories.flatMap((c) =>
            c.entities.map((e) => (
              <label key={e.id} className="flex items-center gap-1 text-sm text-paper">
                <input
                  type="checkbox"
                  checked={k.entities?.includes(e.id) ?? false}
                  onChange={(ev) =>
                    onChange({ ...k, entities: ev.target.checked ? [...(k.entities ?? []), e.id] : (k.entities ?? []).filter((x) => x !== e.id) })
                  }
                />
                {e.name}
              </label>
            )),
          )}
        </fieldset>
      )}
      {k.type === "claim" && <ClaimEditor ctx={ctx} claim={k.claim ?? { type: "same" }} onChange={(claim) => onChange({ ...k, claim })} />}
      {k.type === "truth_count" && <StatementsEditor ctx={ctx} k={k} onChange={onChange} />}
    </div>
  );
}

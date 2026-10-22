/**
 * Pure helpers for editing a Lab draft in the browser.
 *
 * These only help the author edit and spot obvious problems early. The
 * server re-checks everything; nothing here decides validity or uniqueness.
 */
import type { Claim, ClaimType, ConstraintType, LabCategory, LabClue, LabConstraint, LabContent } from "../../api/lab";

export const LIMITS = { categories: 5, entities: 8, clues: 60, constraintsPerClue: 4, claimDepth: 4 };

export const CONSTRAINT_LABELS: Record<ConstraintType, string> = {
  same: "Same: two items go together",
  different: "Different: two items do not go together",
  fixed: "Fixed: an item belongs to a given row",
  excluded: "Excluded: an item does not belong to a given row",
  all_different: "All different: listed items are in different rows",
  before: "Before: A comes before B in an ordered category",
  after: "After: A comes after B in an ordered category",
  adjacent: "Adjacent: A and B are next to each other",
  offset: "Offset: B is exactly N places after A",
  claim: "Logical claim (not / and / or / iff)",
  truth_count: "Truth count: N of these statements are true",
};

export const CLAIM_LABELS: Record<ClaimType, string> = {
  same: "A and B go together",
  different: "A and B do not go together",
  before: "A comes before B",
  after: "A comes after B",
  adjacent: "A is next to B",
  offset: "B is N places after A",
  not: "NOT (…)",
  and: "ALL of (…)",
  or: "AT LEAST ONE of (…)",
  iff: "(…) exactly when (…)",
};

export function slugify(text: string): string {
  return text.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40) || "item";
}

/** A new id based on `base` that is not in `taken`. Ids never change on rename. */
export function uniqueId(base: string, taken: Set<string>): string {
  const root = slugify(base);
  if (!taken.has(root)) return root;
  for (let i = 2; ; i++) if (!taken.has(`${root}-${i}`)) return `${root}-${i}`;
}

export function allIds(content: LabContent): Set<string> {
  return new Set(content.categories.flatMap((c) => [c.id, ...c.entities.map((e) => e.id)]));
}

export function anchorOf(content: LabContent): LabCategory | undefined {
  return content.categories.find((c) => c.id === content.anchor) ?? content.categories[0];
}

export function entityNames(content: LabContent): Record<string, string> {
  return Object.fromEntries(content.categories.flatMap((c) => c.entities.map((e) => [e.id, e.name])));
}

export function nextConstraintId(content: LabContent): string {
  const used = new Set(content.clues.flatMap((c) => c.constraints.map((k) => k.id)));
  for (let i = 1; ; i++) if (!used.has(`k${i}`)) return `k${i}`;
}

export function nextClueId(content: LabContent): string {
  const used = new Set(content.clues.map((c) => c.id));
  for (let i = 1; ; i++) if (!used.has(`clue-${i}`)) return `clue-${i}`;
}

export const atomDefaults = (type: ClaimType): Claim => {
  if (type === "not") return { type, claim: { type: "same" } };
  if (type === "and" || type === "or") return { type, claims: [{ type: "same" }, { type: "same" }] };
  if (type === "iff") return { type, left: { type: "same" }, right: { type: "same" } };
  if (type === "offset") return { type, offset: 1 };
  return { type };
};

export function newConstraint(type: ConstraintType, id: string): LabConstraint {
  switch (type) {
    case "all_different":
      return { id, type, entities: [] };
    case "offset":
      return { id, type, offset: 1 };
    case "claim":
      return { id, type, claim: { type: "same" } };
    case "truth_count":
      return { id, type, statements: [{ id: "s1", text: "", claim: { type: "same" } }], min_true: 1, max_true: 1 };
    default:
      return { id, type };
  }
}

// --------------------------------------------------------- reference checks

function claimRefs(c: Claim | undefined, out: string[]): void {
  if (!c) return;
  for (const v of [c.a, c.b, c.by]) if (v) out.push(v);
  claimRefs(c.claim, out);
  c.claims?.forEach((x) => claimRefs(x, out));
  claimRefs(c.left, out);
  claimRefs(c.right, out);
}

/** Every id a constraint mentions (entities, rows, categories, speakers). */
export function constraintRefs(k: LabConstraint): string[] {
  const out: string[] = [];
  for (const v of [k.a, k.b, k.by, k.entity, k.row]) if (v) out.push(v);
  k.entities?.forEach((e) => out.push(e));
  claimRefs(k.claim, out);
  k.statements?.forEach((s) => {
    if (s.speaker) out.push(s.speaker);
    claimRefs(s.claim, out);
  });
  return out;
}

/** clue id -> ids it mentions that no longer exist (e.g. after removing an entity). */
export function brokenReferences(content: LabContent): Record<string, string[]> {
  const ids = allIds(content);
  const broken: Record<string, string[]> = {};
  for (const clue of content.clues) {
    const missing = [...new Set(clue.constraints.flatMap(constraintRefs).filter((r) => !ids.has(r)))];
    if (missing.length) broken[clue.id] = missing;
  }
  return broken;
}

/** Clues that mention any of `ids` (used to warn before removing them). */
export function cluesReferencing(content: LabContent, ids: string[]): LabClue[] {
  const set = new Set(ids);
  return content.clues.filter((clue) => clue.constraints.some((k) => constraintRefs(k).some((r) => set.has(r))));
}

function claimIncomplete(c: Claim | undefined, depth: number): boolean {
  if (!c) return true;
  if (depth > LIMITS.claimDepth) return true;
  if (c.type === "not") return claimIncomplete(c.claim, depth + 1);
  if (c.type === "and" || c.type === "or") return !c.claims || c.claims.length < 2 || c.claims.some((x) => claimIncomplete(x, depth + 1));
  if (c.type === "iff") return claimIncomplete(c.left, depth + 1) || claimIncomplete(c.right, depth + 1);
  if (!c.a || !c.b) return true;
  return (c.type === "before" || c.type === "after" || c.type === "adjacent" || c.type === "offset") && !c.by;
}

/** Fields the author has not filled in yet. Saving is blocked until they are. */
export function incompleteFields(content: LabContent): string[] {
  const problems: string[] = [];
  if (!content.title.trim()) problems.push("The title is empty.");
  if (!/^[a-z0-9]+(-[a-z0-9]+)*$/.test(content.slug)) problems.push("The slug may only use a-z, 0-9 and single hyphens.");
  content.categories.forEach((c, i) => {
    if (!c.name.trim()) problems.push(`Category ${i + 1} has no name.`);
    if (c.entities.length === 0) problems.push(`Category ${c.name || i + 1} has no items.`);
    c.entities.forEach((e) => !e.name.trim() && problems.push(`An item in ${c.name || `category ${i + 1}`} has no name.`));
  });
  content.clues.forEach((clue, i) => {
    clue.constraints.forEach((k) => {
      const missing =
        ((k.type === "same" || k.type === "different") && (!k.a || !k.b)) ||
        ((k.type === "fixed" || k.type === "excluded") && (!k.entity || !k.row)) ||
        (k.type === "all_different" && (k.entities?.length ?? 0) < 2) ||
        (["before", "after", "adjacent", "offset"].includes(k.type) && (!k.a || !k.b || !k.by)) ||
        (k.type === "claim" && claimIncomplete(k.claim, 1)) ||
        (k.type === "truth_count" && (!k.statements?.length || k.statements.some((s) => claimIncomplete(s.claim, 1))));
      if (missing) problems.push(`Clue ${i + 1}: a ${k.type.replace("_", " ")} constraint has empty fields.`);
    });
  });
  return problems;
}

export function sizesEqual(content: LabContent): boolean {
  return new Set(content.categories.map((c) => c.entities.length)).size <= 1;
}

/**
 * Investigation state for one case, as pure functions.
 *
 * Three kinds of information are kept strictly apart:
 *  - case facts: the dossier from the server (read-only);
 *  - the player's own work: a working theory (draft answers) and
 *    tentative evidence connections (hypotheses);
 *  - proven facts: deductions the server's solver returned as hints.
 * Nothing here decides whether the player is right; the server does.
 */
import type { CaseDetail, CaseHint } from "../../api/cases";

/** entity id -> suspect id: the player's working theory (the accusation draft). */
export type Draft = Record<string, string>;

export type Stance = "implicates" | "clears" | "relates";

export interface Hypothesis {
  id: string;
  evidenceId: string;
  targetType: "suspect" | "event";
  targetId: string;
  stance: Stance;
}

export interface ProvenFact {
  kind: "elimination" | "assignment";
  entity: string;
  suspect: string;
  explanation: string;
  evidenceIds: string[];
}

export const MAX_HYPOTHESES = 200;

/** Every entity the accusation must place (all non-suspect categories). */
export function entitiesToPlace(detail: CaseDetail): string[] {
  return detail.questions.flatMap((q) => q.options.map((o) => o.id));
}

export function categoryOf(detail: CaseDetail, entity: string): string | undefined {
  return detail.questions.find((q) => q.options.some((o) => o.id === entity))?.category;
}

/** Which entity of `category` the player paired with `suspect`, if any. */
export function answerFor(detail: CaseDetail, draft: Draft, category: string, suspect: string): string | undefined {
  const question = detail.questions.find((q) => q.category === category);
  return question?.options.find((o) => draft[o.id] === suspect)?.id;
}

/** Pair `suspect` with `entity` (or clear with null) in one category, keeping it one-to-one. */
export function setAnswer(detail: CaseDetail, draft: Draft, category: string, suspect: string, entity: string | null): Draft {
  const next = { ...draft };
  const previous = answerFor(detail, draft, category, suspect);
  if (previous) delete next[previous];
  if (entity) next[entity] = suspect; // moves the entity away from any other suspect
  return next;
}

export function isComplete(detail: CaseDetail, draft: Draft): boolean {
  return entitiesToPlace(detail).every((e) => draft[e] !== undefined);
}

/** The suspect the working theory currently accuses, if the culprit entity is placed. */
export function accused(detail: CaseDetail, draft: Draft): string | undefined {
  return draft[detail.culprit.entity];
}

export function addHypothesis(list: Hypothesis[], h: Omit<Hypothesis, "id">): Hypothesis[] {
  const duplicate = list.some(
    (x) => x.evidenceId === h.evidenceId && x.targetType === h.targetType && x.targetId === h.targetId && x.stance === h.stance,
  );
  if (duplicate || list.length >= MAX_HYPOTHESES) return list;
  const id = `${h.evidenceId}:${h.targetType}:${h.targetId}:${h.stance}`;
  return [...list, { ...h, id }];
}

export function removeHypothesis(list: Hypothesis[], id: string): Hypothesis[] {
  return list.filter((h) => h.id !== id);
}

/** Record a proven fact from a hint and make the working theory agree with it. */
export function applyProvenFact(detail: CaseDetail, draft: Draft, facts: ProvenFact[], hint: CaseHint): { draft: Draft; facts: ProvenFact[] } {
  const fact: ProvenFact = {
    kind: hint.kind,
    entity: hint.entity,
    suspect: hint.suspect,
    explanation: hint.explanation,
    evidenceIds: hint.evidence_ids,
  };
  const exists = facts.some((f) => f.kind === fact.kind && f.entity === fact.entity && f.suspect === fact.suspect);
  const nextFacts = exists ? facts : [...facts, fact];
  let nextDraft = draft;
  if (hint.kind === "assignment") {
    nextDraft = setAnswer(detail, draft, hint.category, hint.suspect, hint.entity);
  } else if (draft[hint.entity] === hint.suspect) {
    nextDraft = { ...draft };
    delete nextDraft[hint.entity];
  }
  return { draft: nextDraft, facts: nextFacts };
}

/** What the hint endpoint should treat as known: the theory plus proven facts. */
export function hintInput(draft: Draft, facts: ProvenFact[]): { placed: Record<string, string>; ruledOut: [string, string][] } {
  const placed: Record<string, string> = { ...draft };
  const ruledOut: [string, string][] = [];
  for (const f of facts) {
    if (f.kind === "assignment") placed[f.entity] = f.suspect;
    else ruledOut.push([f.entity, f.suspect]);
  }
  return { placed, ruledOut };
}

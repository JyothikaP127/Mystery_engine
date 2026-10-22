/**
 * Per-case investigation state, kept in this browser only (localStorage),
 * following the Arena's convention. Notes and hypotheses never leave the
 * browser; the working theory is sent only when asking for a hint or
 * accusing. Storage may be unavailable; the case still works without it.
 */
import { useEffect, useState } from "react";

import { MAX_HYPOTHESES, type Draft, type Hypothesis, type ProvenFact } from "./caseModel";

export const NOTES_LIMIT = 4000;

export interface CaseProgress {
  notes: string;
  draft: Draft;
  hypotheses: Hypothesis[];
  facts: ProvenFact[];
  attempts: number;
  hintsUsed: number;
  solved: boolean;
  culpritName: string | null;
  epilogue: string | null;
}

export const EMPTY_CASE_PROGRESS: CaseProgress = {
  notes: "",
  draft: {},
  hypotheses: [],
  facts: [],
  attempts: 0,
  hintsUsed: 0,
  solved: false,
  culpritName: null,
  epilogue: null,
};

export const caseStorageKey = (slug: string, version: number) => `mystery-engine:case:${slug}:v${version}`;

const isStringMap = (v: unknown): v is Record<string, string> =>
  typeof v === "object" && v !== null && !Array.isArray(v) && Object.values(v).every((x) => typeof x === "string");

export function loadCaseProgress(key: string): CaseProgress {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return EMPTY_CASE_PROGRESS;
    const d = JSON.parse(raw) as Partial<CaseProgress>;
    const count = (v: unknown) => (Number.isInteger(v) && (v as number) >= 0 ? (v as number) : 0);
    return {
      notes: typeof d.notes === "string" ? d.notes.slice(0, NOTES_LIMIT) : "",
      draft: isStringMap(d.draft) ? d.draft : {},
      hypotheses: Array.isArray(d.hypotheses)
        ? d.hypotheses
            .filter((h): h is Hypothesis => typeof h?.id === "string" && typeof h.evidenceId === "string" && typeof h.targetId === "string")
            .slice(0, MAX_HYPOTHESES)
        : [],
      facts: Array.isArray(d.facts) ? d.facts.filter((f): f is ProvenFact => typeof f?.entity === "string" && typeof f.suspect === "string") : [],
      attempts: count(d.attempts),
      hintsUsed: count(d.hintsUsed),
      solved: d.solved === true,
      culpritName: typeof d.culpritName === "string" ? d.culpritName : null,
      epilogue: typeof d.epilogue === "string" ? d.epilogue : null,
    };
  } catch {
    return EMPTY_CASE_PROGRESS;
  }
}

export function useCaseProgress(key: string) {
  const [state, setState] = useState<CaseProgress>(() => loadCaseProgress(key));
  const [loadedKey, setLoadedKey] = useState(key);
  if (loadedKey !== key) {
    setLoadedKey(key);
    setState(loadCaseProgress(key));
  }
  useEffect(() => {
    try {
      window.localStorage.setItem(key, JSON.stringify(state));
    } catch {
      // Storage unavailable: keep investigating without persistence.
    }
  }, [key, state]);
  return [state, setState] as const;
}

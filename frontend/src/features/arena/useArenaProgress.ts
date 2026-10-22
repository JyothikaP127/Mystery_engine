/**
 * Per-puzzle progress kept in this browser only (localStorage).
 *
 * Nothing here is sent to the server except, on request, the marks needed
 * for a hint or an answer check. Notes never leave the browser. Storage can
 * be unavailable (private mode, blocked site data); the game still works,
 * it just will not remember progress.
 */
import { useCallback, useEffect, useState } from "react";

import type { Marks } from "./gridModel";

export const NOTES_LIMIT = 2000;

export interface ArenaProgress {
  marks: Marks;
  notes: string;
  attempts: number;
  solved: boolean;
  hintsUsed: number;
}

export const EMPTY_PROGRESS: ArenaProgress = { marks: {}, notes: "", attempts: 0, solved: false, hintsUsed: 0 };

export const storageKey = (slug: string, version: number) => `mystery-engine:arena:${slug}:v${version}`;

function isValidMarks(value: unknown): value is Marks {
  if (typeof value !== "object" || value === null) return false;
  return Object.entries(value).every(
    ([key, mark]) =>
      key.includes("|") &&
      typeof mark === "object" &&
      mark !== null &&
      ((mark as { value?: unknown }).value === "yes" || (mark as { value?: unknown }).value === "no") &&
      ((mark as { source?: unknown }).source === "player" || (mark as { source?: unknown }).source === "hint"),
  );
}

export function loadProgress(key: string): ArenaProgress {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return EMPTY_PROGRESS;
    const data = JSON.parse(raw) as Partial<ArenaProgress>;
    return {
      marks: isValidMarks(data.marks) ? data.marks : {},
      notes: typeof data.notes === "string" ? data.notes.slice(0, NOTES_LIMIT) : "",
      attempts: Number.isInteger(data.attempts) && (data.attempts as number) >= 0 ? (data.attempts as number) : 0,
      solved: data.solved === true,
      hintsUsed: Number.isInteger(data.hintsUsed) && (data.hintsUsed as number) >= 0 ? (data.hintsUsed as number) : 0,
    };
  } catch {
    return EMPTY_PROGRESS;
  }
}

function saveProgress(key: string, progress: ArenaProgress): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(progress));
  } catch {
    // Storage unavailable: keep playing without persistence.
  }
}

export function useArenaProgress(key: string) {
  const [state, setState] = useState<ArenaProgress>(() => loadProgress(key));

  // Switching to another puzzle (or version) loads that puzzle's progress.
  const [loadedKey, setLoadedKey] = useState(key);
  if (loadedKey !== key) {
    setLoadedKey(key);
    setState(loadProgress(key));
  }

  useEffect(() => {
    saveProgress(key, state);
  }, [key, state]);

  const update = useCallback((change: (prev: ArenaProgress) => ArenaProgress) => setState(change), []);
  return [state, update] as const;
}

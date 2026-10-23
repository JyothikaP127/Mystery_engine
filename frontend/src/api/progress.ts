/**
 * Saved progress API (signed-in players). Types mirror
 * backend/app/schemas/progress.py. The server stores the player's own work
 * (marks, notes, working theory); completion and attempt counts are recorded
 * by the server's answer checks and can only be read here.
 */
import { requestJson } from "./http";

export type ProgressStatus = "in_progress" | "solved";

export interface HistoryEntry {
  at: string;
  correct: boolean;
  count: number;
}

interface ProgressMeta {
  slug: string;
  version: number;
  revision: number;
  status: ProgressStatus;
  completed: boolean;
  solved_at: string | null;
  attempts: number;
  hints_used: number;
  history: HistoryEntry[];
  updated_at: string | null;
}

export interface ArenaState {
  marks: Record<string, { value: "yes" | "no"; source: "player" | "hint" }>;
  notes: string;
}

export interface ArenaProgressOut extends ProgressMeta {
  state: ArenaState;
}

export interface CaseStateApi {
  notes: string;
  draft: Record<string, string>;
  hypotheses: {
    id: string;
    evidence_id: string;
    target_type: "suspect" | "event";
    target_id: string;
    stance: "implicates" | "clears" | "relates";
  }[];
  facts: { kind: "elimination" | "assignment"; entity: string; suspect: string; explanation: string; evidence_ids: string[] }[];
}

export interface CaseProgressOut extends ProgressMeta {
  state: CaseStateApi;
  culprit_name: string | null;
  epilogue: string | null;
}

export interface ProgressItem {
  kind: "arena" | "case";
  slug: string;
  title: string;
  version: number;
  current_version: number | null;
  is_current: boolean;
  status: ProgressStatus;
  completed: boolean;
  solved_at: string | null;
  attempts: number;
  hints_used: number;
  placed: number;
  total: number;
  updated_at: string;
}

export interface Dashboard {
  arena: ProgressItem[];
  cases: ProgressItem[];
}

const enc = encodeURIComponent;

export const getDashboard = (signal?: AbortSignal) => requestJson<Dashboard>("/api/me/progress", { signal });

export const getArenaProgress = (slug: string, version: number, signal?: AbortSignal) =>
  requestJson<ArenaProgressOut>(`/api/me/arena/${enc(slug)}/progress?version=${version}`, { signal });

export const saveArenaProgress = (slug: string, version: number, revision: number, state: ArenaState, keepalive = false) =>
  requestJson<ArenaProgressOut>(`/api/me/arena/${enc(slug)}/progress`, {
    method: "PUT",
    body: { version, revision, state },
    keepalive,
  });

export const restartArenaProgress = (slug: string, version: number, revision: number) =>
  requestJson<ArenaProgressOut>(`/api/me/arena/${enc(slug)}/progress/restart`, { method: "POST", body: { version, revision } });

export const getCaseProgress = (slug: string, version: number, signal?: AbortSignal) =>
  requestJson<CaseProgressOut>(`/api/me/cases/${enc(slug)}/progress?version=${version}`, { signal });

export const saveCaseProgress = (slug: string, version: number, revision: number, state: CaseStateApi, keepalive = false) =>
  requestJson<CaseProgressOut>(`/api/me/cases/${enc(slug)}/progress`, {
    method: "PUT",
    body: { version, revision, state },
    keepalive,
  });

export const restartCaseProgress = (slug: string, version: number, revision: number) =>
  requestJson<CaseProgressOut>(`/api/me/cases/${enc(slug)}/progress/restart`, { method: "POST", body: { version, revision } });

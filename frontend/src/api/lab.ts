/**
 * Mystery Lab API (author-only). Mirrors backend/app/schemas/lab.py.
 * Every draft operation sends the draft's edit key as X-Lab-Token.
 */
import type { Difficulty, PuzzleDetail, PuzzleList } from "./arena";
import { requestJson } from "./http";

export type Id = string;

export interface LabEntity {
  id: Id;
  name: string;
}

export interface LabCategory {
  id: Id;
  name: string;
  ordered?: boolean;
  entities: LabEntity[];
}

export type AtomType = "same" | "different" | "before" | "after" | "adjacent" | "offset";
export type ClaimType = AtomType | "not" | "and" | "or" | "iff";

export interface Claim {
  type: ClaimType;
  a?: Id;
  b?: Id;
  by?: Id;
  offset?: number;
  claim?: Claim;
  claims?: Claim[];
  left?: Claim;
  right?: Claim;
}

export interface Statement {
  id: Id;
  speaker?: Id | null;
  text?: string;
  claim: Claim;
}

export type ConstraintType =
  | "same" | "different" | "fixed" | "excluded" | "all_different"
  | "before" | "after" | "adjacent" | "offset" | "claim" | "truth_count";

export interface LabConstraint {
  id: Id;
  type: ConstraintType;
  a?: Id;
  b?: Id;
  by?: Id;
  offset?: number;
  entity?: Id;
  row?: Id;
  entities?: Id[];
  claim?: Claim;
  statements?: Statement[];
  min_true?: number;
  max_true?: number;
}

export interface LabClue {
  id: Id;
  text: string;
  constraints: LabConstraint[];
}

export interface LabContent {
  title: string;
  slug: string;
  summary: string;
  instructions: string;
  difficulty: Difficulty;
  puzzle_type: "grid" | "ordering" | "truth";
  anchor?: Id | null;
  categories: LabCategory[];
  clues: LabClue[];
}

export type SolverStatus = "INCONSISTENT" | "UNIQUE" | "MULTIPLE" | "UNVERIFIED";
export type DraftStatus = "VALIDATION_NEEDED" | "INVALID" | SolverStatus;

export interface ValidationSummary {
  revision: number;
  status: "INVALID" | SolverStatus;
  eligible_to_publish: boolean;
  checked_at: string;
}

export interface Draft {
  id: string;
  revision: number;
  origin: "blank" | "generated" | "published";
  content: LabContent;
  validation: ValidationSummary | null;
  published_slug: string | null;
  published_version: number | null;
  based_on_slug: string | null;
  updated_at: string;
  /** "account": owned by the signed-in user; "edit_key": opened with its edit key. */
  access: "account" | "edit_key";
  /** True while the puzzle this draft published is live in the Arena. */
  published_live?: boolean;
}

export interface DraftSummary {
  id: string;
  title: string;
  slug: string;
  revision: number;
  origin: Draft["origin"];
  status: DraftStatus;
  published_slug: string | null;
  published_version: number | null;
  updated_at: string;
  access: "account" | "edit_key";
}

export interface Issue {
  path: string;
  code: string;
  message: string;
  clue_id: string | null;
}

export interface SolverReport {
  status: SolverStatus;
  exhaustive: boolean;
  proven: boolean;
  solutions_found: number;
  proven_solution_count: number | null;
  stop_reason: string | null;
  nodes: number;
  elapsed_ms: number;
  forced_deductions: number;
  limits: Record<string, number>;
  contradiction: string | null;
  contradiction_clue_ids: string[];
  ambiguities: { entity: string; entity_name: string; rows: string[] }[];
  solution: Record<string, Record<string, string>> | null;
  solution_verified: boolean | null;
}

export interface ValidationReport {
  draft_id: string;
  revision: number;
  checked_at: string;
  definition_valid: boolean;
  issues: Issue[];
  solver: SolverReport | null;
  publish_blockers: string[];
  eligible_to_publish: boolean;
}

export interface GenerationReport {
  seed: number;
  attempts: number;
  candidate_clues: number;
  final_clues: number;
  solver_calls: number;
  elapsed_ms: number;
  minimal: boolean;
  notes: string[];
}

/** The edit-key header, only for keyed (anonymous or legacy) drafts. Owned drafts use the session cookie. */
const key = (token?: string): Record<string, string> => (token ? { "X-Lab-Token": token } : {});
const draftPath = (id: string) => `/api/lab/drafts/${encodeURIComponent(id)}`;

/** `token` is null when the draft was created while signed in (it belongs to the account). */
export interface Created {
  draft: Draft;
  token: string | null;
}

export const createDraft = (content?: LabContent) =>
  requestJson<Created>("/api/lab/drafts", { method: "POST", body: content ? { content } : {} });

export const listMyDrafts = (signal?: AbortSignal) => requestJson<{ items: DraftSummary[] }>("/api/lab/drafts", { signal });

export const lookupDrafts = (drafts: { id: string; token: string }[], signal?: AbortSignal) =>
  requestJson<{ items: DraftSummary[] }>("/api/lab/drafts/lookup", { method: "POST", body: { drafts }, signal });

export const claimDraft = (id: string, token: string) =>
  requestJson<Draft>(`${draftPath(id)}/claim`, { method: "POST", headers: key(token) });

export const getDraft = (id: string, token?: string, signal?: AbortSignal) =>
  requestJson<Draft>(draftPath(id), { headers: key(token), signal });

export const saveDraft = (id: string, token: string | undefined, revision: number, content: LabContent) =>
  requestJson<Draft>(draftPath(id), { method: "PUT", headers: key(token), body: { revision, content } });

export const deleteDraft = (id: string, token?: string) =>
  requestJson<void>(draftPath(id), { method: "DELETE", headers: key(token) });

export const validateDraft = (id: string, token?: string) =>
  requestJson<ValidationReport>(`${draftPath(id)}/validate`, { method: "POST", headers: key(token) });

export const previewDraft = (id: string, token?: string, signal?: AbortSignal) =>
  requestJson<PuzzleDetail>(`${draftPath(id)}/preview`, { headers: key(token), signal });

export const publishDraft = (id: string, token: string | undefined, revision: number) =>
  requestJson<{ slug: string; version: number; outcome: string; message: string }>(`${draftPath(id)}/publish`, {
    method: "POST",
    headers: key(token),
    body: { revision },
  });

/** Take one of your own published puzzles out of the Arena (signed in; publish the draft again to restore it). */
export const unpublishPuzzle = (slug: string) =>
  requestJson<{ slug: string; outcome: "unpublished" | "already_unpublished"; message: string }>(
    `/api/lab/published/${encodeURIComponent(slug)}/unpublish`,
    { method: "POST" },
  );

/** Published puzzles this visitor may open as a draft (in production: only their own). */
export const listEditablePuzzles = (signal?: AbortSignal) => requestJson<PuzzleList>("/api/lab/editable-puzzles", { signal });

export const draftFromPuzzle = (slug: string) =>
  requestJson<Created>(`/api/lab/drafts/from-puzzle/${encodeURIComponent(slug)}`, { method: "POST" });

export const generatePuzzle = (options: { size: number; categories: number; ordered: boolean; seed?: number }) =>
  requestJson<Created & { report: GenerationReport }>("/api/lab/generate", {
    method: "POST",
    body: options,
  });

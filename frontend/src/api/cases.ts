/**
 * Detective Mysteries API. Types mirror backend/app/schemas/cases.py; the
 * backend contract test keeps src/test/fixtures/cases in sync with the API.
 */
import type { Difficulty } from "./arena";
import { requestJson } from "./http";

export interface CaseSummary {
  slug: string;
  title: string;
  summary: string;
  setting: string;
  difficulty: Difficulty;
  version: number;
  suspect_count: number;
  evidence_count: number;
  key_evidence_count: number;
  event_count: number;
  question_count: number;
  verified: "UNIQUE";
}

export interface CaseList {
  items: CaseSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface Suspect {
  id: string;
  name: string;
  occupation: string;
  description: string;
  attributes: { label: string; value: string }[];
  alibi: string | null;
  statement: string | null;
}

export type EvidenceKind = "testimony" | "document" | "physical" | "forensic" | "record";

export interface Evidence {
  id: string;
  title: string;
  kind: EvidenceKind;
  description: string;
  location_id: string | null;
  suspect_ids: string[];
  event_ids: string[];
  constraint_ids: string[];
  affects_solution: boolean;
}

export interface CaseEvent {
  id: string;
  time: string | null;
  sequence: number | null;
  title: string;
  description: string;
  location_id: string | null;
  suspect_ids: string[];
  certainty: "confirmed" | "estimated" | "unknown";
}

export interface Question {
  category: string;
  category_name: string;
  prompt: string;
  ordered: boolean;
  options: { id: string; name: string }[];
}

export interface CaseDetail {
  slug: string;
  title: string;
  summary: string;
  setting_label: string;
  difficulty: Difficulty;
  version: number;
  verified: "UNIQUE";
  premise: string;
  objectives: string[];
  setting: string;
  suspect_category: string;
  locations: { id: string; name: string; description: string }[];
  suspects: Suspect[];
  evidence: Evidence[];
  timeline: CaseEvent[];
  relationships: { a: string; b: string; kind: string; description: string }[];
  questions: Question[];
  culprit: { category: string; entity: string; entity_name: string; question: string; rule: string };
}

export interface AccuseResult {
  correct: boolean;
  message: string;
  contradicted_evidence_count: number;
  culprit_name: string | null;
  epilogue: string | null;
}

export interface CaseHint {
  kind: "elimination" | "assignment";
  entity: string;
  entity_name: string;
  category: string;
  suspect: string;
  suspect_name: string;
  explanation: string;
  evidence_ids: string[];
  rule: string | null;
}

export interface CaseHintResult {
  status: "hint" | "conflict" | "none";
  message: string;
  hint: CaseHint | null;
}

const base = (slug: string) => `/api/cases/${encodeURIComponent(slug)}`;

export const listCases = (signal?: AbortSignal) => requestJson<CaseList>("/api/cases?limit=50", { signal });

export const getCase = (slug: string, signal?: AbortSignal) => requestJson<CaseDetail>(base(slug), { signal });

export const accuse = (slug: string, version: number, assignment: Record<string, string>) =>
  requestJson<AccuseResult>(`${base(slug)}/accuse`, { method: "POST", body: { version, assignment } });

export const requestCaseHint = (
  slug: string,
  version: number,
  placed: Record<string, string>,
  ruledOut: [string, string][],
) => requestJson<CaseHintResult>(`${base(slug)}/hint`, { method: "POST", body: { version, placed, ruled_out: ruledOut } });

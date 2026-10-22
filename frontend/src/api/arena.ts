/**
 * Logic Puzzle Arena API. Types mirror backend/app/schemas/arena.py; the
 * backend test tests/arena/test_contract.py keeps the fixtures in
 * src/test/fixtures/arena in sync with the real responses.
 */
import { requestJson } from "./http";

export type Difficulty = "easy" | "medium" | "hard";

export interface PuzzleSummary {
  slug: string;
  title: string;
  summary: string;
  difficulty: Difficulty;
  puzzle_type: string;
  version: number;
  size_label: string;
  clue_count: number;
  verified: "UNIQUE";
}

export interface PuzzleList {
  items: PuzzleSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface GridEntity {
  id: string;
  name: string;
}

export interface GridCategory {
  id: string;
  name: string;
  ordered: boolean;
  entities: GridEntity[];
}

export interface ClueStatement {
  id: string;
  speaker: string | null;
  speaker_name: string | null;
  text: string;
}

export interface Clue {
  id: string;
  number: number;
  text: string;
  statements: ClueStatement[];
}

export interface PuzzleDetail {
  slug: string;
  title: string;
  summary: string;
  instructions: string;
  difficulty: Difficulty;
  puzzle_type: string;
  version: number;
  verified: "UNIQUE";
  grid: { anchor: string; categories: GridCategory[] };
  clues: Clue[];
}

export interface CheckResult {
  correct: boolean;
  message: string;
  broken_clue_count: number;
}

export interface HintDetail {
  kind: "elimination" | "assignment";
  entity: string;
  entity_name: string;
  category: string;
  row: string;
  row_name: string;
  explanation: string;
  clue_ids: string[];
  rule: string | null;
}

export interface HintResult {
  status: "hint" | "conflict" | "none";
  message: string;
  hint: HintDetail | null;
}

export function listPuzzles(signal?: AbortSignal): Promise<PuzzleList> {
  return requestJson<PuzzleList>("/api/arena/puzzles?limit=50", { signal });
}

export function getPuzzle(slug: string, signal?: AbortSignal): Promise<PuzzleDetail> {
  return requestJson<PuzzleDetail>(`/api/arena/puzzles/${encodeURIComponent(slug)}`, { signal });
}

export function checkAnswer(slug: string, version: number, assignment: Record<string, string>): Promise<CheckResult> {
  return requestJson<CheckResult>(`/api/arena/puzzles/${encodeURIComponent(slug)}/check`, {
    method: "POST",
    body: { version, assignment },
  });
}

export function requestHint(
  slug: string,
  version: number,
  placed: Record<string, string>,
  ruledOut: [string, string][],
): Promise<HintResult> {
  return requestJson<HintResult>(`/api/arena/puzzles/${encodeURIComponent(slug)}/hint`, {
    method: "POST",
    body: { version, placed, ruled_out: ruledOut },
  });
}

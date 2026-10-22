/**
 * Grid state for one puzzle, as pure functions.
 *
 * A cell relates one row (an anchor entity, e.g. a person) to one entity of
 * another category (e.g. a pet). Its mark is "yes" (they go together), "no"
 * (they do not), or absent (unknown). Marks the player makes are tentative;
 * marks applied from a server hint are proven facts and are styled apart.
 * The server stays the only judge of whether a grid is correct.
 */
import type { GridCategory, PuzzleDetail } from "../../api/arena";

export type MarkValue = "yes" | "no";
export type MarkSource = "player" | "hint";

export interface Mark {
  value: MarkValue;
  source: MarkSource;
}

export type Marks = Record<string, Mark>;

export const cellKey = (entity: string, row: string) => `${entity}|${row}`;

export function splitKey(key: string): [string, string] {
  const at = key.indexOf("|");
  return [key.slice(0, at), key.slice(at + 1)];
}

export interface GridShape {
  anchor: GridCategory;
  others: GridCategory[];
}

/** Returns null when the puzzle cannot be drawn as an Arena grid. */
export function gridShape(puzzle: PuzzleDetail): GridShape | null {
  const anchor = puzzle.grid.categories.find((c) => c.id === puzzle.grid.anchor);
  const others = puzzle.grid.categories.filter((c) => c.id !== puzzle.grid.anchor);
  if (!anchor || others.length === 0 || anchor.entities.length === 0) return null;
  if (others.some((c) => c.entities.length !== anchor.entities.length)) return null;
  return { anchor, others };
}

function categoryOf(shape: GridShape, entity: string): GridCategory | undefined {
  return shape.others.find((c) => c.entities.some((e) => e.id === entity));
}

/** Another "yes" that a new "yes" at (entity, row) would contradict. */
export function conflictingYes(shape: GridShape, marks: Marks, entity: string, row: string): string | null {
  const category = categoryOf(shape, entity);
  if (!category) return null;
  for (const other of category.entities) {
    if (other.id !== entity && marks[cellKey(other.id, row)]?.value === "yes") return cellKey(other.id, row);
  }
  for (const r of shape.anchor.entities) {
    if (r.id !== row && marks[cellKey(entity, r.id)]?.value === "yes") return cellKey(entity, r.id);
  }
  return null;
}

export type SetResult = { ok: true; marks: Marks } | { ok: false; marks: Marks; conflict: string };

/** Set or clear (value = null) a player mark. A "yes" that would put two items
 * in one row, or one item in two rows, is refused. */
export function setMark(shape: GridShape, marks: Marks, entity: string, row: string, value: MarkValue | null): SetResult {
  const key = cellKey(entity, row);
  const next = { ...marks };
  if (value === null) {
    delete next[key];
    return { ok: true, marks: next };
  }
  if (value === "yes") {
    const conflict = conflictingYes(shape, marks, entity, row);
    if (conflict) return { ok: false, marks, conflict };
  }
  next[key] = { value, source: "player" };
  return { ok: true, marks: next };
}

/** Cycle used by clicks and Space: unknown -> no -> yes -> unknown. */
export function nextValue(current: MarkValue | undefined): MarkValue | null {
  if (current === undefined) return "no";
  if (current === "no") return "yes";
  return null;
}

/** Apply a proven fact from a hint, removing any player marks it contradicts. */
export function applyFact(shape: GridShape, marks: Marks, entity: string, row: string, value: MarkValue): Marks {
  const next = { ...marks };
  if (value === "yes") {
    let conflict = conflictingYes(shape, next, entity, row);
    while (conflict) {
      delete next[conflict];
      conflict = conflictingYes(shape, next, entity, row);
    }
  }
  next[cellKey(entity, row)] = { value, source: "hint" };
  return next;
}

export interface Progress {
  placed: number;
  total: number;
}

export function progress(shape: GridShape, marks: Marks): Progress {
  const total = shape.others.reduce((n, c) => n + c.entities.length, 0);
  const placed = new Set(
    Object.entries(marks)
      .filter(([, m]) => m.value === "yes")
      .map(([key]) => splitKey(key)[0]),
  ).size;
  return { placed, total };
}

/** entity -> row for every placed item, or null unless every item is placed. */
export function assignmentFrom(shape: GridShape, marks: Marks): Record<string, string> | null {
  const assignment: Record<string, string> = {};
  for (const [key, mark] of Object.entries(marks)) {
    if (mark.value !== "yes") continue;
    const [entity, row] = splitKey(key);
    assignment[entity] = row;
  }
  const { total } = progress(shape, marks);
  return Object.keys(assignment).length === total ? assignment : null;
}

/** The player's marks in the form the hint endpoint expects. */
export function knownFacts(marks: Marks): { placed: Record<string, string>; ruledOut: [string, string][] } {
  const placed: Record<string, string> = {};
  const ruledOut: [string, string][] = [];
  for (const [key, mark] of Object.entries(marks)) {
    const [entity, row] = splitKey(key);
    if (mark.value === "yes") placed[entity] = row;
    else ruledOut.push([entity, row]);
  }
  return { placed, ruledOut };
}

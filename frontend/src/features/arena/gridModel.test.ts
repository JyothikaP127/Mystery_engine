import { describe, expect, it } from "vitest";

import type { PuzzleDetail } from "../../api/arena";
import gardenParty from "../../test/fixtures/arena/garden-party.json";
import {
  applyFact,
  assignmentFrom,
  cellKey,
  gridShape,
  knownFacts,
  nextValue,
  progress,
  setMark,
  type Marks,
} from "./gridModel";

const puzzle = gardenParty as PuzzleDetail;
const shape = gridShape(puzzle)!;

function place(marks: Marks, pairs: [string, string][]): Marks {
  return pairs.reduce((m, [e, r]) => {
    const result = setMark(shape, m, e, r, "yes");
    if (!result.ok) throw new Error("unexpected conflict");
    return result.marks;
  }, marks);
}

describe("gridShape", () => {
  it("uses the anchor category as rows and the others as blocks", () => {
    expect(shape.anchor.id).toBe("person");
    expect(shape.others.map((c) => c.id)).toEqual(["pet", "drink"]);
  });

  it("rejects layouts the grid cannot draw", () => {
    expect(gridShape({ ...puzzle, grid: { ...puzzle.grid, anchor: "missing" } })).toBeNull();
    const uneven = {
      ...puzzle,
      grid: {
        ...puzzle.grid,
        categories: [puzzle.grid.categories[0]!, { ...puzzle.grid.categories[1]!, entities: [{ id: "cat", name: "Cat" }] }],
      },
    };
    expect(gridShape(uneven)).toBeNull();
  });
});

describe("marks", () => {
  it("cycles unknown -> no -> yes -> unknown", () => {
    expect(nextValue(undefined)).toBe("no");
    expect(nextValue("no")).toBe("yes");
    expect(nextValue("yes")).toBeNull();
  });

  it("sets, revises and clears marks as player marks", () => {
    let result = setMark(shape, {}, "cat", "alice", "no");
    expect(result.ok && result.marks[cellKey("cat", "alice")]).toEqual({ value: "no", source: "player" });
    result = setMark(shape, result.marks, "cat", "alice", "yes");
    expect(result.marks[cellKey("cat", "alice")]?.value).toBe("yes");
    result = setMark(shape, result.marks, "cat", "alice", null);
    expect(result.marks).toEqual({});
  });

  it("refuses two items of one category in a row, or one item in two rows", () => {
    const marks = place({}, [["cat", "alice"]]);
    const sameRow = setMark(shape, marks, "dog", "alice", "yes");
    expect(sameRow.ok).toBe(false);
    expect(!sameRow.ok && sameRow.conflict).toBe(cellKey("cat", "alice"));
    expect(setMark(shape, marks, "cat", "bob", "yes").ok).toBe(false);
    // Different categories may share a row; crossing out is always allowed.
    expect(setMark(shape, marks, "tea", "alice", "yes").ok).toBe(true);
    expect(setMark(shape, marks, "dog", "alice", "no").ok).toBe(true);
  });

  it("applies hint facts as proven marks and removes contradicting player marks", () => {
    const marks = place({}, [["cat", "alice"]]);
    const fixed = applyFact(shape, marks, "dog", "alice", "yes");
    expect(fixed[cellKey("cat", "alice")]).toBeUndefined();
    expect(fixed[cellKey("dog", "alice")]).toEqual({ value: "yes", source: "hint" });
    const ruledOut = applyFact(shape, marks, "cat", "alice", "no");
    expect(ruledOut[cellKey("cat", "alice")]).toEqual({ value: "no", source: "hint" });
  });
});

describe("answers and facts", () => {
  const full: [string, string][] = [
    ["dog", "alice"], ["fish", "bob"], ["cat", "cara"], ["coffee", "alice"], ["juice", "bob"], ["tea", "cara"],
  ];

  it("builds an assignment only when every item is placed", () => {
    const partial = place({}, full.slice(0, 5));
    expect(progress(shape, partial)).toEqual({ placed: 5, total: 6 });
    expect(assignmentFrom(shape, partial)).toBeNull();
    const complete = place({}, full);
    expect(assignmentFrom(shape, complete)).toEqual(Object.fromEntries(full));
  });

  it("reports placements and crossings for the hint endpoint", () => {
    const marks = setMark(shape, place({}, [["dog", "alice"]]), "cat", "bob", "no").marks;
    expect(knownFacts(marks)).toEqual({ placed: { dog: "alice" }, ruledOut: [["cat", "bob"]] });
  });
});

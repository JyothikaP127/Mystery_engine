import { describe, expect, it } from "vitest";

import type { LabContent } from "../../api/lab";
import draft from "../../test/fixtures/lab/draft.json";
import { brokenReferences, cluesReferencing, incompleteFields, newConstraint, nextConstraintId, sizesEqual, uniqueId } from "./draftModel";

const content = () => JSON.parse(JSON.stringify(draft.content)) as LabContent;

describe("draft model", () => {
  it("creates ids that survive renames and never collide", () => {
    expect(uniqueId("Red Hat", new Set())).toBe("red-hat");
    expect(uniqueId("Red Hat", new Set(["red-hat", "red-hat-2"]))).toBe("red-hat-3");
    expect(nextConstraintId(content())).toMatch(/^k\d+$/);
  });

  it("finds clues that would break when an item is removed", () => {
    const c = content();
    expect(cluesReferencing(c, ["cat"]).map((x) => x.id)).toEqual(["clue-c1", "clue-c3"]);
    c.categories[1]!.entities = c.categories[1]!.entities.filter((e) => e.id !== "cat");
    expect(brokenReferences(c)).toEqual({ "clue-c1": ["cat"], "clue-c3": ["cat"] });
    expect(sizesEqual(c)).toBe(false);
  });

  it("reports empty fields that would make the draft unsaveable", () => {
    const c = content();
    expect(incompleteFields(c)).toEqual([]);
    c.clues.push({ id: "clue-x", text: "", constraints: [newConstraint("before", "k99")] });
    c.slug = "Bad Slug";
    expect(incompleteFields(c)).toEqual([
      "The slug may only use a-z, 0-9 and single hyphens.",
      "Clue 5: a before constraint has empty fields.",
    ]);
  });

  it("provides defaults for every supported constraint type", () => {
    expect(newConstraint("truth_count", "k1")).toEqual({
      id: "k1", type: "truth_count", statements: [{ id: "s1", text: "", claim: { type: "same" } }], min_true: 1, max_true: 1,
    });
    expect(newConstraint("offset", "k2")).toEqual({ id: "k2", type: "offset", offset: 1 });
  });
});

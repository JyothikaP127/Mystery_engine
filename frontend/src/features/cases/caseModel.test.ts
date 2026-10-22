import { describe, expect, it } from "vitest";

import type { CaseDetail, CaseHint } from "../../api/cases";
import wexcombe from "../../test/fixtures/cases/wexcombe-sapphire.json";
import {
  accused,
  addHypothesis,
  answerFor,
  applyProvenFact,
  entitiesToPlace,
  hintInput,
  isComplete,
  removeHypothesis,
  setAnswer,
} from "./caseModel";

const detail = wexcombe as CaseDetail;

const hint = (over: Partial<CaseHint>): CaseHint => ({
  kind: "assignment", entity: "kitchen", entity_name: "Kitchen", category: "room", suspect: "tobias",
  suspect_name: "Tobias Wren", explanation: "proven", evidence_ids: ["cook"], rule: null, ...over,
});

describe("working theory", () => {
  it("keeps each category one-to-one when answers change", () => {
    let draft = setAnswer(detail, {}, "room", "priya", "library");
    expect(answerFor(detail, draft, "room", "priya")).toBe("library");
    draft = setAnswer(detail, draft, "room", "tobias", "library"); // moves the library to Tobias
    expect(answerFor(detail, draft, "room", "priya")).toBeUndefined();
    expect(draft.library).toBe("tobias");
    draft = setAnswer(detail, draft, "room", "tobias", "kitchen"); // replaces Tobias's answer
    expect(draft).toEqual({ kitchen: "tobias" });
    draft = setAnswer(detail, draft, "room", "tobias", null);
    expect(draft).toEqual({});
  });

  it("knows when the account is complete and whom it accuses", () => {
    expect(entitiesToPlace(detail)).toHaveLength(8);
    const full = {
      library: "priya", conservatory: "delphine", kitchen: "tobias", terrace: "rufus",
      first: "tobias", second: "rufus", third: "priya", fourth: "delphine",
    };
    expect(isComplete(detail, full)).toBe(true);
    expect(isComplete(detail, { ...full, fourth: undefined } as never)).toBe(false);
    expect(accused(detail, full)).toBe("priya");
  });
});

describe("hypotheses", () => {
  it("adds, ignores duplicates, and removes", () => {
    const h = { evidenceId: "shoes", targetType: "suspect" as const, targetId: "priya", stance: "clears" as const };
    let list = addHypothesis([], h);
    list = addHypothesis(list, h);
    expect(list).toHaveLength(1);
    list = removeHypothesis(list, list[0]!.id);
    expect(list).toEqual([]);
  });
});

describe("proven facts", () => {
  it("records a placement and makes the theory agree", () => {
    const { draft, facts } = applyProvenFact(detail, { kitchen: "priya" }, [], hint({}));
    expect(facts).toHaveLength(1);
    expect(draft).toEqual({ kitchen: "tobias" });
  });

  it("an elimination removes a contradicting theory entry", () => {
    const { draft } = applyProvenFact(detail, { terrace: "priya" }, [], hint({ kind: "elimination", entity: "terrace", suspect: "priya" }));
    expect(draft).toEqual({});
  });

  it("sends theory and proven facts to the hint endpoint", () => {
    const facts = [
      { kind: "elimination" as const, entity: "terrace", suspect: "priya", explanation: "", evidenceIds: [] },
      { kind: "assignment" as const, entity: "kitchen", suspect: "tobias", explanation: "", evidenceIds: [] },
    ];
    expect(hintInput({ library: "priya" }, facts)).toEqual({
      placed: { library: "priya", kitchen: "tobias" },
      ruledOut: [["terrace", "priya"]],
    });
  });
});

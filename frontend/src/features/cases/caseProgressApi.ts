/**
 * Converts the case notebook between the page's shape and the API's.
 *
 * Only the player's own work is sent (notes, working theory, evidence links,
 * accepted hint facts). The culprit and epilogue are never sent; the server
 * returns them only after its own check of a correct accusation.
 */
import type { CaseProgressOut, CaseStateApi } from "../../api/progress";
import type { CaseProgress } from "./useCaseProgress";

// Server limits (backend/app/schemas/progress.py).
const MAX_FACTS = 150;
const MAX_EXPLANATION = 400;

export function toServerState(p: CaseProgress): CaseStateApi {
  return {
    notes: p.notes,
    draft: p.draft,
    hypotheses: p.hypotheses.map((h) => ({
      id: h.id,
      evidence_id: h.evidenceId,
      target_type: h.targetType,
      target_id: h.targetId,
      stance: h.stance,
    })),
    facts: p.facts.slice(0, MAX_FACTS).map((f) => ({
      kind: f.kind,
      entity: f.entity,
      suspect: f.suspect,
      explanation: f.explanation.slice(0, MAX_EXPLANATION),
      evidence_ids: f.evidenceIds.slice(0, 50),
    })),
  };
}

export function fromServerState(r: CaseProgressOut): CaseProgress {
  return {
    notes: r.state.notes,
    draft: r.state.draft,
    hypotheses: r.state.hypotheses.map((h) => ({
      id: h.id,
      evidenceId: h.evidence_id,
      targetType: h.target_type,
      targetId: h.target_id,
      stance: h.stance,
    })),
    facts: r.state.facts.map((f) => ({
      kind: f.kind,
      entity: f.entity,
      suspect: f.suspect,
      explanation: f.explanation,
      evidenceIds: f.evidence_ids,
    })),
    attempts: r.attempts,
    hintsUsed: r.hints_used,
    solved: r.status === "solved",
    culpritName: r.culprit_name,
    epilogue: r.epilogue,
  };
}

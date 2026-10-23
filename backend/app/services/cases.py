"""Detective Mysteries: loading cases, accusations, and hints.

A case's answer is decided only by its linked, proven-UNIQUE puzzle. This
module reuses the Arena machinery for that puzzle: structural validation,
the solver's independent checker, anonymous attempt records, and the shared
hint logic. Queries never select ``PuzzleVersion.solution``; the private
epilogue is read from the dossier only to return it after a correct
accusation.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass

import pydantic
from sqlalchemy import case as sql_case
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.case import Case, CaseVersion
from app.models.puzzle import PuzzleAttempt, PuzzleVersion
from app.schemas.arena import CheckRequest, HintRequest
from app.schemas.case_dossier import CaseDossier
from app.schemas.cases import (
    AccuseResponse,
    AttributeOut,
    CaseDetail,
    CaseHintDetail,
    CaseHintResponse,
    CaseList,
    CaseSummary,
    CulpritOut,
    EventOut,
    EvidenceOut,
    LocationOut,
    OptionOut,
    QuestionOut,
    RelationshipOut,
    SuspectOut,
)
from app.services.arena import LoadedPuzzle, _validate_ids, compute_hint, validate_assignment
from solver import Status, TraceEntry, parse_puzzle
from solver.verify import check_assignment

logger = logging.getLogger(__name__)

_DIFFICULTY_ORDER = sql_case({"easy": 0, "medium": 1, "hard": 2}, value=Case.difficulty, else_=3)


@dataclass(frozen=True)
class LoadedCase:
    slug: str
    title: str
    summary: str
    setting: str
    difficulty: str
    version: int
    dossier: CaseDossier
    puzzle: LoadedPuzzle  # formal logic (no solution)
    case_id: int = 0
    case_version_id: int = 0

    def evidence_for(self, constraint_id: str) -> list[str]:
        return [e.id for e in self.dossier.evidence if constraint_id in e.constraint_ids]


def _published_cases():
    """Published cases with their published version and linked puzzle version.
    Only selects public columns plus the formal definition (never the solution)."""
    return (
        select(
            Case.id.label("case_id"), Case.slug, Case.title, Case.summary, Case.setting, Case.difficulty,
            CaseVersion.id.label("case_version_id"), CaseVersion.version, CaseVersion.dossier,
            PuzzleVersion.id.label("puzzle_version_id"), PuzzleVersion.puzzle_id, PuzzleVersion.version.label("pv"),
            PuzzleVersion.content_hash, PuzzleVersion.definition, PuzzleVersion.clues,
        )
        .join(CaseVersion, (CaseVersion.case_id == Case.id) & (CaseVersion.version == Case.published_version))
        .join(PuzzleVersion, PuzzleVersion.id == CaseVersion.puzzle_version_id)
        .where(Case.status == "published", PuzzleVersion.validation_status == Status.UNIQUE.value)
    )


def _to_loaded(row) -> LoadedCase:
    try:
        dossier = CaseDossier.model_validate(row.dossier)
        definition = parse_puzzle(row.definition)
    except (pydantic.ValidationError, ValueError):
        logger.error("Stored data for case %s v%s is invalid", row.slug, row.version)
        raise AppError(503, "case_unavailable", "This case is temporarily unavailable.") from None
    puzzle = LoadedPuzzle(
        puzzle_id=row.puzzle_id, version_id=row.puzzle_version_id, version=row.pv, content_hash=row.content_hash,
        slug=row.slug, title=row.title, summary=row.summary, instructions="", difficulty=row.difficulty,
        puzzle_type="grid", definition=definition, clues=list(row.clues),
    )
    return LoadedCase(slug=row.slug, title=row.title, summary=row.summary, setting=row.setting,
                      difficulty=row.difficulty, version=row.version, dossier=dossier, puzzle=puzzle,
                      case_id=row.case_id, case_version_id=row.case_version_id)


def list_cases(session: Session, limit: int, offset: int) -> CaseList:
    total = session.scalar(select(func.count()).select_from(_published_cases().subquery())) or 0
    rows = session.execute(
        _published_cases().order_by(_DIFFICULTY_ORDER, Case.title, Case.id).limit(limit).offset(offset)
    ).all()
    items = []
    for row in rows:
        d = row.dossier  # counts only; nothing private is copied out
        evidence = d.get("evidence", [])
        items.append(CaseSummary(
            slug=row.slug, title=row.title, summary=row.summary, setting=row.setting, difficulty=row.difficulty,
            version=row.version, suspect_count=len(d.get("suspects", [])), evidence_count=len(evidence),
            key_evidence_count=sum(1 for e in evidence if e.get("constraint_ids")),
            event_count=len(d.get("timeline", [])), question_count=len(d.get("questions", [])), verified="UNIQUE",
        ))
    return CaseList(items=items, total=total, limit=limit, offset=offset)


def load_case(session: Session, slug: str) -> LoadedCase:
    row = session.execute(_published_cases().where(Case.slug == slug)).one_or_none()
    if row is None:
        raise AppError(404, "case_not_found", "No published case has that name.")
    return _to_loaded(row)


def public_detail(c: LoadedCase) -> CaseDetail:
    d = c.dossier
    formal = c.puzzle.definition
    names = c.puzzle.entity_names
    categories = {cat.id: cat for cat in formal.categories}

    # Known sequence first (in order), then events whose order is unknown.
    timeline = sorted(d.timeline, key=lambda e: (e.sequence is None, e.sequence or 0))
    questions = [
        QuestionOut(category=q.category, category_name=categories[q.category].name, prompt=q.prompt,
                    ordered=categories[q.category].ordered,
                    options=[OptionOut(id=e.id, name=e.name) for e in categories[q.category].entities])
        for q in d.questions
    ]
    return CaseDetail(
        slug=c.slug, title=c.title, summary=c.summary, setting_label=c.setting, difficulty=c.difficulty,
        version=c.version, verified="UNIQUE", premise=d.premise, objectives=list(d.objectives), setting=d.setting,
        suspect_category=formal.anchor_category.id,
        locations=[LocationOut(id=x.id, name=x.name, description=x.description) for x in d.locations],
        suspects=[
            SuspectOut(id=s.id, name=names[s.id], occupation=s.occupation, description=s.description,
                       attributes=[AttributeOut(label=a.label, value=a.value) for a in s.attributes],
                       alibi=s.alibi, statement=s.statement)
            for s in d.suspects
        ],
        evidence=[
            EvidenceOut(id=e.id, title=e.title, kind=e.kind, description=e.description, location_id=e.location_id,
                        suspect_ids=list(e.suspect_ids), event_ids=list(e.event_ids),
                        constraint_ids=list(e.constraint_ids), affects_solution=bool(e.constraint_ids))
            for e in d.evidence
        ],
        timeline=[
            EventOut(id=e.id, time=e.time, sequence=e.sequence, title=e.title, description=e.description,
                     location_id=e.location_id, suspect_ids=list(e.suspect_ids), certainty=e.certainty)
            for e in timeline
        ],
        relationships=[RelationshipOut(a=r.a, b=r.b, kind=r.kind, description=r.description) for r in d.relationships],
        questions=questions,
        culprit=CulpritOut(category=d.culprit.category, entity=d.culprit.entity, entity_name=names[d.culprit.entity],
                           question=d.culprit.question, rule=d.culprit.rule),
    )


def _require_version(c: LoadedCase, version: int) -> None:
    if version != c.version:
        raise AppError(409, "version_mismatch",
                       "This case has been updated since you opened it. Reload it to continue.",
                       {"current_version": c.version})


# ---------------------------------------------------------------- accusation


# Record callbacks for signed-in players (see app.services.progress).
CaseAccuseRecorder = Callable[["LoadedCase", bool, int], None]
CaseHintRecorder = Callable[["LoadedCase"], None]


def accuse(session: Session, slug: str, request: CheckRequest,
           record: CaseAccuseRecorder | None = None) -> AccuseResponse:
    c = load_case(session, slug)
    _require_version(c, request.version)
    full = validate_assignment(c.puzzle, request.assignment)
    verdict = check_assignment(c.puzzle.definition, full)
    failed = set(verdict.failed_constraint_ids)
    contradicted = 0 if verdict.valid else sum(1 for e in c.dossier.evidence if failed & set(e.constraint_ids))
    session.add(PuzzleAttempt(puzzle_version_id=c.puzzle.version_id, is_correct=verdict.valid))
    if record is not None:
        record(c, verdict.valid, contradicted)
    session.commit()

    if verdict.valid:
        # Proven unique, so this assignment is the solution: the culprit is
        # whoever the player paired with the culprit entity.
        culprit_row = full[c.dossier.culprit.entity]
        return AccuseResponse(
            correct=True, message="Case closed. Your account fits every piece of evidence.",
            contradicted_evidence_count=0, culprit_name=c.puzzle.entity_names[culprit_row],
            epilogue=c.dossier.epilogue,
        )
    noun = "piece of evidence contradicts" if contradicted == 1 else "pieces of evidence contradict"
    return AccuseResponse(
        correct=False,
        message=f"Your account doesn't hold up: {contradicted} {noun} it. Keep investigating.",
        contradicted_evidence_count=contradicted, culprit_name=None, epilogue=None,
    )


# --------------------------------------------------------------------- hints


def _hint_detail(c: LoadedCase, entry: TraceEntry) -> CaseHintDetail:
    names = c.puzzle.entity_names
    evidence_titles = {e.id: e.title for e in c.dossier.evidence}
    evidence_ids: list[str] = []
    rule = None
    explanation = entry.explanation
    for cid in entry.constraint_ids:
        if cid.startswith("category:"):
            category = next(x for x in c.puzzle.definition.categories if x.id == cid.split(":", 1)[1])
            anchor = c.puzzle.anchor
            rule = f"Each {anchor.name.lower()} has exactly one {category.name.lower()}, and no two share one."
            continue
        ids = c.evidence_for(cid)
        evidence_ids.extend(i for i in ids if i not in evidence_ids)
        if ids:
            label = " / ".join(f"“{evidence_titles[i]}”" for i in ids)
            explanation = re.sub(rf"\bclue {re.escape(cid)}\b", f"evidence {label}", explanation)
    return CaseHintDetail(
        kind=entry.kind, entity=entry.entity, entity_name=names[entry.entity],
        category=c.puzzle.entity_category[entry.entity], suspect=entry.row, suspect_name=names[entry.row],
        explanation=explanation, evidence_ids=evidence_ids, rule=rule,
    )


def get_hint(session: Session, slug: str, request: HintRequest,
             record: CaseHintRecorder | None = None) -> CaseHintResponse:
    c = load_case(session, slug)
    _require_version(c, request.version)
    _validate_ids(c.puzzle, list(request.placed.items()), "working theory")
    _validate_ids(c.puzzle, [tuple(x) for x in request.ruled_out], "ruled-out pairs")
    outcome = compute_hint(c.puzzle, dict(request.placed), {tuple(x) for x in request.ruled_out})
    if record is not None and outcome.status == "hint":
        record(c)
        session.commit()
    if outcome.status == "conflict":
        return CaseHintResponse(
            status="conflict",
            message="Part of your working theory contradicts what the evidence proves:",
            hint=_hint_detail(c, outcome.entry),
        )
    if outcome.status == "none":
        message = (
            "You already have everything the evidence proves directly. Complete your account and make your accusation."
            if outcome.fully_forced else
            "No further fact follows directly from the evidence and what you have established. "
            "The rest needs reasoning by cases: assume something and look for a contradiction."
        )
        return CaseHintResponse(status="none", message=message, hint=None)
    return CaseHintResponse(status="hint", message="The evidence proves this:", hint=_hint_detail(c, outcome.entry))

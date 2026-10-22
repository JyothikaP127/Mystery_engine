"""Validate and publish detective cases.

A case is published in two steps, inside the caller's transaction:

1. Its formal definition is published as a ``kind="case"`` puzzle through
   ``upsert_and_publish``: the same solver validation and UNIQUE-only gate
   as the Arena.
2. Its dossier is checked against that definition (every reference must
   resolve; every formal constraint must be backed by evidence) and stored as
   an immutable case version linked to the verified puzzle version.

Re-running is idempotent (content hashes), never deletes versions, and never
touches attempt records.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Literal

import pydantic
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.case import Case, CaseVersion
from app.models.puzzle import DIFFICULTIES, Puzzle, PuzzleVersion
from app.schemas.case_dossier import CaseDossier
from app.services.publishing import PUBLISH_LIMITS, PublishError, PuzzleContent, prepare, upsert_and_publish
from solver import SolverLimits, Status, parse_puzzle
from solver.model import Puzzle as SolverPuzzle


@dataclass(frozen=True)
class CaseContent:
    slug: str
    title: str
    summary: str
    setting: str           # short label for listings, e.g. "Country house"
    difficulty: str
    puzzle_type: str       # grid | ordering | truth (for the linked puzzle)
    definition: dict[str, Any] = field(repr=False)  # formal logic, with display text per constraint
    dossier: dict[str, Any] = field(repr=False)

    @property
    def puzzle_slug(self) -> str:
        return f"case-{self.slug}"


def _check_unique_ids(label: str, ids: list[str]) -> None:
    seen: set[str] = set()
    for item in ids:
        if item in seen:
            raise PublishError(f"duplicate {label} id {item!r}")
        seen.add(item)


def validate_case(content: CaseContent, formal: SolverPuzzle) -> CaseDossier:
    """Check the dossier's structure and every cross-reference."""
    if content.difficulty not in DIFFICULTIES:
        raise PublishError(f"unknown difficulty {content.difficulty!r}")
    try:
        dossier = CaseDossier.model_validate(content.dossier)
    except pydantic.ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        raise PublishError(f"{content.slug}: invalid dossier at {where}: {first['msg']}") from None

    anchor = formal.anchor_category
    suspect_ids = [s.id for s in dossier.suspects]
    _check_unique_ids("suspect", suspect_ids)
    if set(suspect_ids) != {e.id for e in anchor.entities} or len(suspect_ids) != len(anchor.entities):
        raise PublishError(f"{content.slug}: suspects must be exactly the {anchor.id!r} entities")

    location_ids = {loc.id for loc in dossier.locations}
    _check_unique_ids("location", [loc.id for loc in dossier.locations])
    event_ids = {e.id for e in dossier.timeline}
    _check_unique_ids("event", [e.id for e in dossier.timeline])
    _check_unique_ids("evidence", [e.id for e in dossier.evidence])
    constraint_ids = {c.id for c in formal.constraints}

    def refs(where: str, kind: str, values, allowed) -> None:
        for v in values:
            if v not in allowed:
                raise PublishError(f"{content.slug}: {where} refers to unknown {kind} {v!r}")

    covered: set[str] = set()
    for ev in dossier.evidence:
        refs(f"evidence {ev.id}", "suspect", ev.suspect_ids, set(suspect_ids))
        refs(f"evidence {ev.id}", "event", ev.event_ids, event_ids)
        refs(f"evidence {ev.id}", "location", [ev.location_id] if ev.location_id else [], location_ids)
        refs(f"evidence {ev.id}", "constraint", ev.constraint_ids, constraint_ids)
        covered |= set(ev.constraint_ids)
    missing = constraint_ids - covered
    if missing:
        raise PublishError(f"{content.slug}: constraints without supporting evidence: {sorted(missing)}")
    for event in dossier.timeline:
        refs(f"event {event.id}", "suspect", event.suspect_ids, set(suspect_ids))
        refs(f"event {event.id}", "location", [event.location_id] if event.location_id else [], location_ids)
    for rel in dossier.relationships:
        refs("relationship", "suspect", [rel.a, rel.b], set(suspect_ids))
        if rel.a == rel.b:
            raise PublishError(f"{content.slug}: a relationship needs two different suspects")

    others = {c.id: c for c in formal.categories if c.id != anchor.id}
    asked = [q.category for q in dossier.questions]
    if sorted(asked) != sorted(others):
        raise PublishError(f"{content.slug}: questions must cover each non-suspect category exactly once")
    culprit_cat = others.get(dossier.culprit.category)
    if culprit_cat is None or dossier.culprit.entity not in {e.id for e in culprit_cat.entities}:
        raise PublishError(f"{content.slug}: culprit must name an entity of a non-suspect category")
    return dossier


Outcome = Literal["created", "new_version", "unchanged", "republished"]


def upsert_and_publish_case(session: Session, content: CaseContent,
                            limits: SolverLimits = PUBLISH_LIMITS) -> Outcome:
    puzzle_content = PuzzleContent(
        slug=content.puzzle_slug, title=content.title, summary=content.summary,
        instructions="Formal logic for a detective case.", difficulty=content.difficulty,
        puzzle_type=content.puzzle_type, definition=content.definition, kind="case",
    )
    formal = parse_puzzle(prepare(puzzle_content).formal)
    dossier = validate_case(content, formal)

    # Step 1: the formal puzzle (raises unless proven UNIQUE). Flush so the
    # query below sees the published version even without autoflush.
    upsert_and_publish(session, puzzle_content, limits)
    session.flush()
    puzzle_version = session.execute(
        select(PuzzleVersion)
        .join(Puzzle, (Puzzle.id == PuzzleVersion.puzzle_id) & (Puzzle.published_version == PuzzleVersion.version))
        .where(Puzzle.slug == content.puzzle_slug)
    ).scalar_one()

    # Step 2: the dossier version.
    stored = dossier.model_dump(mode="json")
    canonical = json.dumps({"dossier": stored, "puzzle_version_id": puzzle_version.id},
                           sort_keys=True, separators=(",", ":"))
    content_hash = hashlib.sha256(canonical.encode()).hexdigest()

    case = session.scalars(select(Case).where(Case.slug == content.slug).with_for_update()).one_or_none()
    created = case is None
    if case is None:
        case = Case(slug=content.slug, status="draft")
        session.add(case)
    case.title = content.title
    case.summary = content.summary
    case.setting = content.setting
    case.difficulty = content.difficulty
    session.flush()

    existing = session.scalars(
        select(CaseVersion).where(CaseVersion.case_id == case.id, CaseVersion.content_hash == content_hash)
    ).one_or_none()
    if existing is not None:
        if case.status == "published" and case.published_version == existing.version:
            return "unchanged"
        publish_case_version(session, case, existing)
        session.flush()
        return "republished"

    latest = session.scalar(select(func.max(CaseVersion.version)).where(CaseVersion.case_id == case.id))
    version = CaseVersion(case_id=case.id, version=(latest or 0) + 1, puzzle_version_id=puzzle_version.id,
                          dossier=stored, content_hash=content_hash)
    session.add(version)
    session.flush()
    publish_case_version(session, case, version)
    session.flush()
    return "created" if created else "new_version"


def publish_case_version(session: Session, case: Case, version: CaseVersion) -> None:
    """The case publishing gate: the linked formal puzzle must be a proven-UNIQUE case puzzle."""
    if version.case_id != case.id:
        raise PublishError("version belongs to a different case")
    row = session.execute(
        select(PuzzleVersion.validation_status, PuzzleVersion.solution, Puzzle.kind)
        .join(Puzzle, Puzzle.id == PuzzleVersion.puzzle_id)
        .where(PuzzleVersion.id == version.puzzle_version_id)
    ).one_or_none()
    if row is None or row.kind != "case":
        raise PublishError(f"{case.slug}: linked puzzle is missing or not a case puzzle")
    if row.validation_status != Status.UNIQUE.value or not row.solution:
        raise PublishError(f"{case.slug}: linked puzzle is {row.validation_status}; only UNIQUE cases can be published")
    case.published_version = version.version
    case.status = "published"

"""Saved progress for signed-in players (Arena puzzles and detective cases).

* Every row belongs to one user and one published version. All queries filter
  by the user id from the verified session; no endpoint accepts an owner id.
* Saves use optimistic locking: the client sends the revision its state was
  based on; a different stored revision means another device saved first, so
  the save is refused with 409 instead of overwriting newer work.
* State is validated against the exact version: every entity, row, suspect,
  evidence, and event id must exist there. Validation never consults the
  solution, so a refused save cannot leak it.
* Completion is recorded only by the server's own answer checks
  (``record_*``), inside the same transaction as the anonymous attempt row.
"""

from __future__ import annotations

from datetime import datetime
from functools import partial
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import now
from app.models.case import Case, CaseVersion
from app.models.progress import ArenaProgress, CaseProgress
from app.models.puzzle import Puzzle, PuzzleVersion
from app.models.user import User
from app.schemas.progress import (
    HISTORY_LIMIT,
    ArenaProgressOut,
    ArenaState,
    CaseProgressOut,
    CaseState,
    Dashboard,
    HistoryEntry,
    ProgressItem,
    RestartProgress,
    SaveArenaProgress,
    SaveCaseProgress,
)
from app.services import arena, cases
from app.services.arena import LoadedPuzzle
from app.services.cases import LoadedCase

DASHBOARD_LIMIT = 100


def _invalid(problems: list[str]) -> AppError:
    return AppError(422, "invalid_progress", "The saved progress does not match this version.",
                    {"problems": problems[:10]})


def _stale(row) -> AppError:
    return AppError(409, "stale_revision",
                    "Your progress was saved from another device or tab since this one loaded it. "
                    "Load the saved version, or keep this one to replace it.",
                    {"current_revision": row.revision})


# ----------------------------------------------------------------- validation


def validate_arena_state(p: LoadedPuzzle, state: ArenaState) -> None:
    rows = {e.id for e in p.anchor.entities}
    entities = {e.id for c in p.definition.categories if c.id != p.anchor.id for e in c.entities}
    problems = []
    for key in state.marks:
        entity, row = key.split("|", 1)
        if entity not in entities:
            problems.append(f"unknown item {entity!r}")
        if row not in rows:
            problems.append(f"unknown row {row!r}")
    if problems:
        raise _invalid(problems)


def validate_case_state(c: LoadedCase, state: CaseState) -> None:
    suspects = {e.id for e in c.puzzle.anchor.entities}
    asked = {q.category for q in c.dossier.questions}
    answerable = {e.id for cat in c.puzzle.definition.categories if cat.id in asked for e in cat.entities}
    entities = {e.id for cat in c.puzzle.definition.categories if cat.id != c.puzzle.anchor.id for e in cat.entities}
    evidence = {e.id for e in c.dossier.evidence}
    events = {e.id for e in c.dossier.timeline}
    problems = []
    for entity, suspect in state.draft.items():
        if entity not in answerable:
            problems.append(f"unknown answer {entity!r}")
        if suspect not in suspects:
            problems.append(f"unknown suspect {suspect!r}")
    for h in state.hypotheses:
        if h.evidence_id not in evidence:
            problems.append(f"unknown evidence {h.evidence_id!r}")
        if h.target_id not in (suspects if h.target_type == "suspect" else events):
            problems.append(f"unknown {h.target_type} {h.target_id!r}")
    for f in state.facts:
        if f.entity not in entities:
            problems.append(f"unknown item {f.entity!r}")
        if f.suspect not in suspects:
            problems.append(f"unknown suspect {f.suspect!r}")
        problems += [f"unknown evidence {e!r}" for e in f.evidence_ids if e not in evidence]
    if problems:
        raise _invalid(problems)


# --------------------------------------------------------------------- rows


def _arena_row(db: Session, user_id: str, p: LoadedPuzzle, *, lock: bool = False,
               create: bool = False) -> ArenaProgress | None:
    if create:
        db.execute(insert(ArenaProgress).values(
            user_id=user_id, puzzle_id=p.puzzle_id, puzzle_version_id=p.version_id,
            state=ArenaState().model_dump(mode="json"),
        ).on_conflict_do_nothing(index_elements=["user_id", "puzzle_version_id"]))
    q = select(ArenaProgress).where(ArenaProgress.user_id == user_id, ArenaProgress.puzzle_version_id == p.version_id)
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    return db.scalars(q).one_or_none()


def _case_row(db: Session, user_id: str, c: LoadedCase, *, lock: bool = False,
              create: bool = False) -> CaseProgress | None:
    if create:
        db.execute(insert(CaseProgress).values(
            user_id=user_id, case_id=c.case_id, case_version_id=c.case_version_id,
            state=CaseState().model_dump(mode="json"),
        ).on_conflict_do_nothing(index_elements=["user_id", "case_version_id"]))
    q = select(CaseProgress).where(CaseProgress.user_id == user_id, CaseProgress.case_version_id == c.case_version_id)
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    return db.scalars(q).one_or_none()


def _meta(row, slug: str, version: int) -> dict[str, Any]:
    if row is None:
        return dict(slug=slug, version=version, revision=0, status="in_progress", completed=False, solved_at=None,
                    attempts=0, hints_used=0, history=[], updated_at=None)
    return dict(slug=slug, version=version, revision=row.revision, status=row.status,
                completed=row.solved_at is not None, solved_at=row.solved_at, attempts=row.attempts,
                hints_used=row.hints_used, history=[HistoryEntry.model_validate(h) for h in row.history],
                updated_at=row.updated_at)


def _record_check(row, correct: bool, count: int) -> None:
    t = now()
    row.attempts += 1
    row.history = [*row.history, {"at": t.isoformat(), "correct": correct, "count": count}][-HISTORY_LIMIT:]
    if correct:
        row.status = "solved"
        row.solved_at = row.solved_at or t
    row.updated_at = t


def _restart(row, notes: str, empty_state) -> None:
    row.state = empty_state.model_copy(update={"notes": notes}).model_dump(mode="json")
    row.status = "in_progress"
    row.attempts = 0
    row.hints_used = 0
    row.revision += 1  # solved_at and history are kept: the player did complete it once


# -------------------------------------------------------------------- Arena


def arena_out(p: LoadedPuzzle, row: ArenaProgress | None) -> ArenaProgressOut:
    state = ArenaState.model_validate(row.state) if row else ArenaState()
    return ArenaProgressOut(**_meta(row, p.slug, p.version), state=state)


def get_arena(db: Session, user: User, slug: str, version: int) -> ArenaProgressOut:
    p = arena.load_published(db, slug)
    arena._require_version(p, version)
    return arena_out(p, _arena_row(db, user.id, p))


def save_arena(db: Session, user: User, slug: str, body: SaveArenaProgress) -> ArenaProgressOut:
    p = arena.load_published(db, slug)
    arena._require_version(p, body.version)
    validate_arena_state(p, body.state)
    row = _arena_row(db, user.id, p, lock=True, create=True)
    if body.revision != row.revision:
        db.rollback()
        raise _stale(row)
    row.state = body.state.model_dump(mode="json")
    row.revision += 1
    db.commit()
    db.refresh(row)
    return arena_out(p, row)


def restart_arena(db: Session, user: User, slug: str, body: RestartProgress) -> ArenaProgressOut:
    p = arena.load_published(db, slug)
    arena._require_version(p, body.version)
    row = _arena_row(db, user.id, p, lock=True, create=True)
    if body.revision != row.revision:
        db.rollback()
        raise _stale(row)
    _restart(row, row.state.get("notes", ""), ArenaState())
    db.commit()
    db.refresh(row)
    return arena_out(p, row)


def _record_arena_check(db: Session, user_id: str, p: LoadedPuzzle, correct: bool, broken: int) -> None:
    _record_check(_arena_row(db, user_id, p, lock=True, create=True), correct, broken)


def _record_arena_hint(db: Session, user_id: str, p: LoadedPuzzle) -> None:
    row = _arena_row(db, user_id, p, lock=True, create=True)
    row.hints_used += 1
    row.updated_at = now()


def arena_recorders(db: Session, user: User | None):
    """(check recorder, hint recorder) for a signed-in player, or (None, None)."""
    if user is None:
        return None, None
    return partial(_record_arena_check, db, user.id), partial(_record_arena_hint, db, user.id)


# -------------------------------------------------------------------- cases


def _culprit_name(db: Session, c: LoadedCase) -> str:
    """The culprit, for a player whose own correct accusation the server already verified.
    Reads one key of the stored solution; nothing else of it leaves this function."""
    row_id = db.scalar(select(PuzzleVersion.solution[c.dossier.culprit.entity].astext)
                       .where(PuzzleVersion.id == c.puzzle.version_id))
    return c.puzzle.entity_names.get(row_id or "", "")


def case_out(db: Session, c: LoadedCase, row: CaseProgress | None) -> CaseProgressOut:
    state = CaseState.model_validate(row.state) if row else CaseState()
    solved = row is not None and row.status == "solved"
    return CaseProgressOut(**_meta(row, c.slug, c.version), state=state,
                           culprit_name=_culprit_name(db, c) if solved else None,
                           epilogue=c.dossier.epilogue if solved else None)


def _require_case_version(c: LoadedCase, version: int) -> None:
    cases._require_version(c, version)


def get_case(db: Session, user: User, slug: str, version: int) -> CaseProgressOut:
    c = cases.load_case(db, slug)
    _require_case_version(c, version)
    return case_out(db, c, _case_row(db, user.id, c))


def save_case(db: Session, user: User, slug: str, body: SaveCaseProgress) -> CaseProgressOut:
    c = cases.load_case(db, slug)
    _require_case_version(c, body.version)
    validate_case_state(c, body.state)
    row = _case_row(db, user.id, c, lock=True, create=True)
    if body.revision != row.revision:
        db.rollback()
        raise _stale(row)
    row.state = body.state.model_dump(mode="json")
    row.revision += 1
    db.commit()
    db.refresh(row)
    return case_out(db, c, row)


def restart_case(db: Session, user: User, slug: str, body: RestartProgress) -> CaseProgressOut:
    c = cases.load_case(db, slug)
    _require_case_version(c, body.version)
    row = _case_row(db, user.id, c, lock=True, create=True)
    if body.revision != row.revision:
        db.rollback()
        raise _stale(row)
    _restart(row, row.state.get("notes", ""), CaseState())
    db.commit()
    db.refresh(row)
    return case_out(db, c, row)


def _record_case_accusation(db: Session, user_id: str, c: LoadedCase, correct: bool, contradicted: int) -> None:
    _record_check(_case_row(db, user_id, c, lock=True, create=True), correct, contradicted)


def _record_case_hint(db: Session, user_id: str, c: LoadedCase) -> None:
    row = _case_row(db, user_id, c, lock=True, create=True)
    row.hints_used += 1
    row.updated_at = now()


def case_recorders(db: Session, user: User | None):
    if user is None:
        return None, None
    return partial(_record_case_accusation, db, user.id), partial(_record_case_hint, db, user.id)


# ---------------------------------------------------------------- dashboard


def _anchor_id(definition: dict[str, Any]) -> str:
    return definition.get("anchor") or definition["categories"][0]["id"]


def dashboard(db: Session, user: User) -> Dashboard:
    arena_rows = db.execute(
        select(ArenaProgress, Puzzle.slug, Puzzle.title, Puzzle.status, Puzzle.kind,
               Puzzle.published_version, PuzzleVersion.version, PuzzleVersion.definition)
        .join(Puzzle, Puzzle.id == ArenaProgress.puzzle_id)
        .join(PuzzleVersion, PuzzleVersion.id == ArenaProgress.puzzle_version_id)
        .where(ArenaProgress.user_id == user.id)
        .order_by(ArenaProgress.updated_at.desc(), ArenaProgress.id.desc())
        .limit(DASHBOARD_LIMIT)
    ).all()
    arena_items = []
    for row, slug, title, status, kind, published, version, definition in arena_rows:
        anchor = _anchor_id(definition)
        total = sum(len(c["entities"]) for c in definition["categories"] if c["id"] != anchor)
        placed = len({k.split("|", 1)[0] for k, m in row.state.get("marks", {}).items() if m.get("value") == "yes"})
        current = published if status == "published" and kind == "arena" else None
        arena_items.append(_item("arena", row, slug, title, version, current, placed, total))

    case_rows = db.execute(
        select(CaseProgress, Case.slug, Case.title, Case.status, Case.published_version, CaseVersion.version,
               CaseVersion.dossier, PuzzleVersion.definition)
        .join(Case, Case.id == CaseProgress.case_id)
        .join(CaseVersion, CaseVersion.id == CaseProgress.case_version_id)
        .join(PuzzleVersion, PuzzleVersion.id == CaseVersion.puzzle_version_id)
        .where(CaseProgress.user_id == user.id)
        .order_by(CaseProgress.updated_at.desc(), CaseProgress.id.desc())
        .limit(DASHBOARD_LIMIT)
    ).all()
    case_items = []
    for row, slug, title, status, published, version, dossier, definition in case_rows:
        asked = {q["category"] for q in dossier.get("questions", [])}
        total = sum(len(c["entities"]) for c in definition["categories"] if c["id"] in asked)
        placed = len(row.state.get("draft", {}))
        current = published if status == "published" else None
        case_items.append(_item("case", row, slug, title, version, current, placed, total))
    return Dashboard(arena=arena_items, cases=case_items)


def _item(kind: str, row, slug: str, title: str, version: int, current: int | None, placed: int,
          total: int) -> ProgressItem:
    updated: datetime = row.updated_at
    return ProgressItem(kind=kind, slug=slug, title=title, version=version, current_version=current,
                        is_current=current == version, status=row.status, completed=row.solved_at is not None,
                        solved_at=row.solved_at, attempts=row.attempts, hints_used=row.hints_used,
                        placed=min(placed, total), total=total, updated_at=updated)

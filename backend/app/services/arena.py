"""Arena logic: loading published puzzles, checking answers, and hints.

Private data stays here. Queries select only the columns they need and
never load ``PuzzleVersion.solution``; answers are checked by evaluating
every constraint with the solver's independent checker. Because a published
puzzle is proven UNIQUE, any assignment that satisfies every constraint is
the solution.
"""

from __future__ import annotations

import logging
import re
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.puzzle import Puzzle, PuzzleAttempt, PuzzleVersion
from app.schemas.arena import (
    CheckRequest,
    CheckResponse,
    Clue,
    ClueStatement,
    Grid,
    GridCategory,
    GridEntity,
    HintDetail,
    HintRequest,
    HintResponse,
    PuzzleDetail,
    PuzzleList,
    PuzzleSummary,
)
from solver import KnownFacts, SolverLimits, SolveResult, Status, TraceEntry, find_hint, parse_puzzle, solve
from solver.model import Puzzle as SolverPuzzle
from solver.verify import check_assignment

logger = logging.getLogger(__name__)

# Hints re-use one exhaustive solve per puzzle version (see _solve_cached).
HINT_LIMITS = SolverLimits(max_nodes=500_000, max_time_ms=20_000, max_trace_entries=50_000)

_DIFFICULTY_ORDER = case(
    {"easy": 0, "medium": 1, "hard": 2}, value=Puzzle.difficulty, else_=3
)


@dataclass(frozen=True)
class LoadedPuzzle:
    """A published puzzle as the server sees it (solution not included)."""

    puzzle_id: int
    version_id: int
    version: int
    content_hash: str
    slug: str
    title: str
    summary: str
    instructions: str
    difficulty: str
    puzzle_type: str
    definition: SolverPuzzle
    clues: list[dict[str, Any]]

    @property
    def anchor(self):
        return self.definition.anchor_category

    @property
    def entity_names(self) -> dict[str, str]:
        return {e.id: e.name for c in self.definition.categories for e in c.entities}

    @property
    def entity_category(self) -> dict[str, str]:
        return {e.id: c.id for c in self.definition.categories for e in c.entities}


# ------------------------------------------------------------------ loading


def _published_versions():
    """Published Arena puzzles joined to their published version (no solution column).

    Case puzzles (kind="case") are excluded: they are reached only through
    their detective case.
    """
    return (
        select(
            Puzzle.id, Puzzle.slug, Puzzle.title, Puzzle.summary, Puzzle.instructions,
            Puzzle.difficulty, Puzzle.puzzle_type,
            PuzzleVersion.id.label("version_id"), PuzzleVersion.version, PuzzleVersion.content_hash,
            PuzzleVersion.definition, PuzzleVersion.clues,
        )
        .join(PuzzleVersion, (PuzzleVersion.puzzle_id == Puzzle.id)
              & (PuzzleVersion.version == Puzzle.published_version))
        .where(Puzzle.status == "published", Puzzle.kind == "arena",
               PuzzleVersion.validation_status == Status.UNIQUE.value)
    )


def _to_loaded(row) -> LoadedPuzzle:
    try:
        definition = parse_puzzle(row.definition)
    except ValueError:
        # Stored data should always be valid (it was validated on publish).
        logger.error("Stored definition for puzzle %s v%s is invalid", row.slug, row.version)
        raise AppError(503, "puzzle_unavailable", "This puzzle is temporarily unavailable.") from None
    return LoadedPuzzle(
        puzzle_id=row.id, version_id=row.version_id, version=row.version, content_hash=row.content_hash,
        slug=row.slug, title=row.title,
        summary=row.summary, instructions=row.instructions, difficulty=row.difficulty,
        puzzle_type=row.puzzle_type, definition=definition, clues=list(row.clues),
    )


def list_puzzles(session: Session, limit: int, offset: int, only_ids: set[int] | None = None) -> PuzzleList:
    query = _published_versions()
    if only_ids is not None:
        query = query.where(Puzzle.id.in_(only_ids))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.execute(
        query.order_by(_DIFFICULTY_ORDER, Puzzle.title, Puzzle.id).limit(limit).offset(offset)
    ).all()
    items = []
    for row in rows:
        categories = row.definition.get("categories", [])
        size = len(categories[0]["entities"]) if categories else 0
        items.append(PuzzleSummary(
            slug=row.slug, title=row.title, summary=row.summary, difficulty=row.difficulty,
            puzzle_type=row.puzzle_type, version=row.version,
            size_label=f"{size} x {len(categories)}", clue_count=len(row.clues), verified="UNIQUE",
        ))
    return PuzzleList(items=items, total=total, limit=limit, offset=offset)


def load_published(session: Session, slug: str) -> LoadedPuzzle:
    row = session.execute(_published_versions().where(Puzzle.slug == slug)).one_or_none()
    if row is None:
        raise AppError(404, "puzzle_not_found", "No published puzzle has that name.")
    return _to_loaded(row)


def public_detail(p: LoadedPuzzle) -> PuzzleDetail:
    names = p.entity_names
    clues = []
    for number, clue in enumerate(p.clues, start=1):
        statements = [
            ClueStatement(id=s["id"], speaker=s.get("speaker"), speaker_name=names.get(s.get("speaker") or ""),
                          text=s["text"])
            for s in clue.get("statements", [])
        ]
        clues.append(Clue(id=clue["id"], number=number, text=clue["text"], statements=statements))
    grid = Grid(
        anchor=p.anchor.id,
        categories=[
            GridCategory(id=c.id, name=c.name, ordered=c.ordered,
                         entities=[GridEntity(id=e.id, name=e.name) for e in c.entities])
            for c in p.definition.categories
        ],
    )
    return PuzzleDetail(
        slug=p.slug, title=p.title, summary=p.summary, instructions=p.instructions, difficulty=p.difficulty,
        puzzle_type=p.puzzle_type, version=p.version, verified="UNIQUE", grid=grid, clues=clues,
    )


def _require_version(p: LoadedPuzzle, version: int) -> None:
    if version != p.version:
        raise AppError(409, "version_mismatch",
                       "This puzzle has been updated since you opened it. Reload it to continue.",
                       {"current_version": p.version})


# ------------------------------------------------------------- answer check


def _validate_ids(p: LoadedPuzzle, pairs: list[tuple[str, str]], field: str) -> None:
    """Every entity must be a non-anchor entity and every row an anchor entity."""
    categories = p.entity_category
    rows = {e.id for e in p.anchor.entities}
    problems = []
    for entity, row in pairs:
        if entity not in categories:
            problems.append(f"unknown entity {entity!r}")
        elif categories[entity] == p.anchor.id:
            problems.append(f"{entity!r} names a row; rows are fixed")
        if row not in rows:
            problems.append(f"unknown row {row!r}")
    if problems:
        raise AppError(422, "invalid_reference", f"The {field} refers to things that are not in this puzzle.",
                       {"problems": problems[:10]})


def validate_assignment(p: LoadedPuzzle, assignment: dict[str, str]) -> dict[str, str]:
    """Check structure; return the full assignment (anchors included).

    Raises 422 for malformed or incomplete submissions, so "invalid" is
    never confused with "valid but wrong".
    """
    _validate_ids(p, list(assignment.items()), "assignment")
    names = p.entity_names
    missing = [e.id for c in p.definition.categories if c.id != p.anchor.id for e in c.entities
               if e.id not in assignment]
    if missing:
        raise AppError(422, "incomplete_assignment",
                       f"Every item must be placed before checking; {len(missing)} still missing.",
                       {"missing_count": len(missing)})
    for category in p.definition.categories:
        if category.id == p.anchor.id:
            continue
        seen: dict[str, str] = {}
        for entity in category.entities:
            row = assignment[entity.id]
            if row in seen:
                raise AppError(422, "duplicate_row",
                               f"{names[seen[row]]} and {names[entity.id]} are both placed with {names[row]}, "
                               f"but each {p.anchor.name.lower()} has exactly one {category.name.lower()}.")
            seen[row] = entity.id
    full = dict(assignment)
    full.update({e.id: e.id for e in p.anchor.entities})
    return full


# Called inside the answer-check transaction to record the result on a
# signed-in player's saved progress: (puzzle, correct, broken/contradicted count).
CheckRecorder = Callable[[LoadedPuzzle, bool, int], None]
HintRecorder = Callable[[LoadedPuzzle], None]


def check_answer(session: Session, slug: str, request: CheckRequest,
                 record: CheckRecorder | None = None) -> CheckResponse:
    p = load_published(session, slug)
    _require_version(p, request.version)
    full = validate_assignment(p, request.assignment)
    verdict = check_assignment(p.definition, full)
    failed = set(verdict.failed_constraint_ids)
    broken = 0 if verdict.valid else sum(1 for clue in p.clues if failed & set(clue["constraint_ids"]))
    session.add(PuzzleAttempt(puzzle_version_id=p.version_id, is_correct=verdict.valid))
    if record is not None:
        record(p, verdict.valid, broken)
    session.commit()
    if verdict.valid:
        return CheckResponse(correct=True, message="Solved! Every clue is satisfied.", broken_clue_count=0)
    noun = "clue is" if broken == 1 else "clues are"
    return CheckResponse(
        correct=False,
        message=f"Not quite: {broken} {noun} not satisfied by your grid. Review your marks and try again.",
        broken_clue_count=broken,
    )


# -------------------------------------------------------------------- hints

_cache: OrderedDict[tuple[int, str], SolveResult] = OrderedDict()
_cache_lock = threading.Lock()
_CACHE_SIZE = 64


def _solve_cached(p: LoadedPuzzle) -> SolveResult:
    """One solve per published version. Versions are immutable; the content hash
    in the key also guards against a reused id (e.g. after a database reset)."""
    key = (p.version_id, p.content_hash)
    with _cache_lock:
        cached = _cache.get(key)
        if cached is not None:
            _cache.move_to_end(key)
            return cached
    result = solve(p.definition, HINT_LIMITS)
    with _cache_lock:
        _cache[key] = result
        while len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)
    return result


def clear_hint_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _clue_numbers(p: LoadedPuzzle) -> dict[str, tuple[str, int]]:
    """constraint id -> (clue id, displayed number)."""
    out = {}
    for number, clue in enumerate(p.clues, start=1):
        for cid in clue["constraint_ids"]:
            out[cid] = (clue["id"], number)
    return out


def _detail(p: LoadedPuzzle, entry) -> HintDetail:
    names = p.entity_names
    numbers = _clue_numbers(p)
    clue_ids: list[str] = []
    rule = None
    explanation = entry.explanation
    for cid in entry.constraint_ids:
        if cid.startswith("category:"):
            category = next(c for c in p.definition.categories if c.id == cid.split(":", 1)[1])
            rule = f"Each {p.anchor.name.lower()} has exactly one {category.name.lower()}."
        elif cid in numbers:
            clue_id, number = numbers[cid]
            clue_ids.append(clue_id)
            # The solver names constraints by id; show the clue number players see.
            explanation = re.sub(rf"\bclue {re.escape(cid)}\b", f"clue {number}", explanation)
    return HintDetail(
        kind=entry.kind, entity=entry.entity, entity_name=names[entry.entity],
        category=p.entity_category[entry.entity], row=entry.row, row_name=names[entry.row],
        explanation=explanation, clue_ids=clue_ids, rule=rule,
    )


@dataclass(frozen=True)
class HintOutcome:
    """Result of the shared hint logic (used by the Arena and detective cases)."""

    status: str                 # "hint" | "conflict" | "none"
    entry: TraceEntry | None    # the forced solver deduction behind the hint
    fully_forced: bool          # True if forced deductions alone solve the puzzle


def compute_hint(p: LoadedPuzzle, placed: dict[str, str], ruled_out: set[tuple[str, str]]) -> HintOutcome:
    """Pick the next justified deduction for a player's current marks.

    Only forced (level-0) solver deductions are ever used. A mark that
    contradicts one of them is reported first (``conflict``).
    """
    result = _solve_cached(p)
    if result.status is not Status.UNIQUE:  # should not happen for a published puzzle
        logger.error("Hint solve for %s v%s ended %s", p.slug, p.version, result.status.value)
        raise AppError(503, "hints_unavailable", "Hints are temporarily unavailable for this puzzle.")

    for entry in result.trace:
        if not entry.is_forced:
            continue
        mark = placed.get(entry.entity)
        contradicts = (
            (entry.kind == "elimination" and mark == entry.row)
            or (entry.kind == "assignment" and mark is not None and mark != entry.row)
            or (entry.kind == "assignment" and (entry.entity, entry.row) in ruled_out)
        )
        if contradicts:
            return HintOutcome("conflict", entry, False)

    hint = find_hint(result, KnownFacts(placed=placed, ruled_out=ruled_out))
    if hint is None:
        to_place = sum(len(c.entities) for c in p.definition.categories if c.id != p.anchor.id)
        forced_places = {t.entity for t in result.trace if t.is_forced and t.kind == "assignment"}
        return HintOutcome("none", None, len(forced_places) == to_place)
    return HintOutcome("hint", next(t for t in result.trace if t.step == hint.step), False)


def get_hint(session: Session, slug: str, request: HintRequest, record: HintRecorder | None = None) -> HintResponse:
    p = load_published(session, slug)
    _require_version(p, request.version)
    _validate_ids(p, list(request.placed.items()), "placed marks")
    _validate_ids(p, [tuple(x) for x in request.ruled_out], "crossed-out marks")
    outcome = compute_hint(p, dict(request.placed), {tuple(x) for x in request.ruled_out})
    if record is not None and outcome.status == "hint":
        record(p)
        session.commit()

    if outcome.status == "conflict":
        return HintResponse(
            status="conflict",
            message="One of your marks contradicts something the clues prove. Here is the deduction:",
            hint=_detail(p, outcome.entry),
        )
    if outcome.status == "none":
        if outcome.fully_forced:
            message = ("Your marks already include everything the clues prove. "
                       "Fill in any remaining cells and check your answer.")
        else:
            message = ("No further step follows directly from the clues and your marks. "
                       "The rest needs reasoning by cases (try an assumption and look for a contradiction).")
        return HintResponse(status="none", message=message, hint=None)
    verb = "rules out" if outcome.entry.kind == "elimination" else "places"
    return HintResponse(status="hint", message=f"Here is a step the clues prove ({verb} one cell).",
                        hint=_detail(p, outcome.entry))

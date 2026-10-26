"""Turn authored puzzle content into validated, published versions.

Authors write a solver definition whose constraints carry display ``text``.
Publishing:

1. splits it into a *formal* definition (no display text) and *clues*;
2. validates the formal definition with the solver;
3. solves it exhaustively and stores the result;
4. publishes only if the solver proved the solution ``UNIQUE``.

Everything is idempotent: content is identified by a hash, so re-running the
seed never duplicates versions, and nothing here touches attempt records.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.puzzle import DIFFICULTIES, PUZZLE_KINDS, PUZZLE_TYPES, Puzzle, PuzzleVersion
from solver import SolverLimits, Status, parse_puzzle, solve
from solver.model import SCHEMA_VERSION

logger = logging.getLogger(__name__)

# Publishing runs offline (seed/CLI), so it can afford a thorough search.
PUBLISH_LIMITS = SolverLimits(max_nodes=2_000_000, max_time_ms=60_000, max_trace_entries=0)


class PublishError(ValueError):
    """The content cannot be published (invalid, or not proven unique)."""


@dataclass(frozen=True)
class PuzzleContent:
    """Authored content for one Arena puzzle."""

    slug: str
    title: str
    summary: str
    instructions: str
    difficulty: str
    puzzle_type: str
    # solver.model.Puzzle JSON; every constraint needs display "text".
    definition: dict[str, Any] = field(repr=False)
    # "arena" (listed in the Arena) or "case" (formal logic of a detective case).
    kind: str = "arena"
    # Optional explicit clues: [{"id", "text", "constraint_ids"}]. When given,
    # one clue may stand for several constraints (used by the Mystery Lab) and
    # constraints need no "text" of their own.
    clue_groups: tuple[dict[str, Any], ...] | None = field(default=None, repr=False)


@dataclass(frozen=True)
class PreparedVersion:
    formal: dict[str, Any]
    clues: list[dict[str, Any]]
    content_hash: str


def _pop_statements(constraint: dict[str, Any], required: bool) -> list[dict[str, Any]]:
    statements = []
    for st in constraint.get("statements", []):
        st_text = st.pop("text", None)
        if required and not st_text:
            raise PublishError(f"statement {st.get('id')!r} in {constraint['id']!r} has no text")
        statements.append({"id": st["id"], "speaker": st.get("speaker"), "text": st_text or ""})
    return statements


def split_definition(
    definition: dict[str, Any], groups: tuple[dict[str, Any], ...] | list[dict[str, Any]] | None = None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Separate display clues from the formal constraints.

    Without ``groups``, each constraint becomes one clue with the same id and
    must carry its own ``text``. With ``groups``, each group is one clue that
    stands for the listed constraints; every constraint must belong to exactly
    one group. For ``truth_count`` constraints, statement texts and speakers
    are kept for display.
    """
    formal = json.loads(json.dumps(definition))  # deep copy; never mutate the input
    constraints = formal.get("constraints", [])
    clues: list[dict[str, Any]] = []
    if groups is None:
        for constraint in constraints:
            text = constraint.pop("text", None)
            if not text or not str(text).strip():
                raise PublishError(f"constraint {constraint.get('id')!r} has no clue text for players")
            clue: dict[str, Any] = {"id": constraint["id"], "text": text, "constraint_ids": [constraint["id"]]}
            if constraint.get("type") == "truth_count":
                clue["statements"] = _pop_statements(constraint, required=True)
            clues.append(clue)
        return formal, clues

    by_id = {c["id"]: c for c in constraints}
    used: set[str] = set()
    for group in groups:
        text = str(group.get("text") or "").strip()
        if not text:
            raise PublishError(f"clue {group.get('id')!r} has no text for players")
        ids = list(group.get("constraint_ids") or [])
        if not ids:
            raise PublishError(f"clue {group.get('id')!r} has no formal constraints")
        statements: list[dict[str, Any]] = []
        for cid in ids:
            if cid not in by_id or cid in used:
                raise PublishError(f"clue {group.get('id')!r} refers to unknown or reused constraint {cid!r}")
            used.add(cid)
            if by_id[cid].get("type") == "truth_count":
                statements += _pop_statements(by_id[cid], required=True)
        clue = {"id": group["id"], "text": text, "constraint_ids": ids}
        if statements:
            clue["statements"] = statements
        clues.append(clue)
    missing = set(by_id) - used
    if missing:
        raise PublishError(f"constraints not attached to any clue: {sorted(missing)}")
    for constraint in constraints:
        constraint.pop("text", None)
    return formal, clues


def prepare(content: PuzzleContent) -> PreparedVersion:
    if content.difficulty not in DIFFICULTIES:
        raise PublishError(f"unknown difficulty {content.difficulty!r}")
    if content.puzzle_type not in PUZZLE_TYPES:
        raise PublishError(f"unknown puzzle type {content.puzzle_type!r}")
    if content.kind not in PUZZLE_KINDS:
        raise PublishError(f"unknown puzzle kind {content.kind!r}")
    formal, clues = split_definition(content.definition, content.clue_groups)
    try:
        parsed = parse_puzzle(formal)
    except ValueError as exc:
        raise PublishError(f"{content.slug}: invalid definition: {exc}") from exc
    # Store the normalised form so it parses back to exactly the same puzzle.
    formal = parsed.model_dump(mode="json", exclude_none=True)
    canonical = json.dumps({"definition": formal, "clues": clues}, sort_keys=True, separators=(",", ":"))
    return PreparedVersion(formal, clues, hashlib.sha256(canonical.encode()).hexdigest())


def publish_version(puzzle: Puzzle, version: PuzzleVersion) -> None:
    """The single gate for publishing: only proven-unique versions pass."""
    if version.puzzle_id != puzzle.id:
        raise PublishError("version belongs to a different puzzle")
    if version.validation_status != Status.UNIQUE.value or not version.solution:
        raise PublishError(
            f"{puzzle.slug} v{version.version} is {version.validation_status}; only UNIQUE puzzles can be published"
        )
    puzzle.published_version = version.version
    puzzle.status = "published"


Outcome = Literal["created", "new_version", "unchanged", "republished", "kept_unpublished"]


def upsert_and_publish(session: Session, content: PuzzleContent, limits: SolverLimits = PUBLISH_LIMITS, *,
                       keep_unpublished: bool = False) -> Outcome:
    """Create or update a puzzle from ``content`` and publish it.

    Raises PublishError (leaving the caller to roll back) if the content is
    invalid or not proven unique. Never deletes versions or attempts.

    ``keep_unpublished`` (used by seeding): a puzzle that was deliberately
    unpublished is left exactly as it is, so a restart or deploy never puts
    it back. The Lab's owner-initiated publish does republish it.
    """
    prepared = prepare(content)
    puzzle = session.scalars(select(Puzzle).where(Puzzle.slug == content.slug).with_for_update()).one_or_none()
    created = puzzle is None
    if puzzle is None:
        puzzle = Puzzle(slug=content.slug, status="draft", kind=content.kind)
        session.add(puzzle)
    elif puzzle.kind != content.kind:
        raise PublishError(f"{content.slug} already exists as a {puzzle.kind} puzzle")
    elif keep_unpublished and puzzle.status == "unpublished":
        logger.info("Kept %s unpublished", puzzle.slug)
        return "kept_unpublished"
    puzzle.title = content.title
    puzzle.summary = content.summary
    puzzle.instructions = content.instructions
    puzzle.difficulty = content.difficulty
    puzzle.puzzle_type = content.puzzle_type
    session.flush()

    existing = session.scalars(
        select(PuzzleVersion).where(
            PuzzleVersion.puzzle_id == puzzle.id, PuzzleVersion.content_hash == prepared.content_hash
        )
    ).one_or_none()
    if existing is not None:
        if puzzle.status == "published" and puzzle.published_version == existing.version:
            return "unchanged"
        publish_version(puzzle, existing)
        session.flush()
        return "republished"

    result = solve(prepared.formal, limits)
    latest = session.scalar(select(func.max(PuzzleVersion.version)).where(PuzzleVersion.puzzle_id == puzzle.id))
    version = PuzzleVersion(
        puzzle_id=puzzle.id,
        version=(latest or 0) + 1,
        schema_version=SCHEMA_VERSION,
        definition=prepared.formal,
        clues=prepared.clues,
        solution=dict(result.solution.assignment) if result.solution else None,
        content_hash=prepared.content_hash,
        validation_status=result.status.value,
        validation_stats=result.stats.to_dict(),
        validated_at=datetime.now(UTC),
    )
    session.add(version)
    session.flush()
    publish_version(puzzle, version)  # raises unless UNIQUE
    session.flush()
    logger.info("Published %s v%s (%s)", puzzle.slug, version.version, result.status.value)
    return "created" if created else "new_version"

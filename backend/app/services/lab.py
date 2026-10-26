"""Mystery Lab: drafts, validation, preview, and publishing.

* Drafts live in ``lab_drafts`` and are never visible to the public APIs.
* Validation runs the real solver on the server. Its report is author-only.
* Publishing reuses ``upsert_and_publish`` (solver validation + the UNIQUE-only
  gate), verifies the stored solution independently, and records the result
  on the draft, all in one transaction. A refused publish rolls back fully.
* A published version is never edited: publishing again creates a new one.

Access: a draft with an owner is reachable only through the owner's session
(any edit key is ignored). A draft without an owner is reachable only with
its edit key. Both failures look exactly like an unknown draft (404).

Public (production) rules, ``public=True``: publishing needs an account, and
an existing puzzle can be copied into a draft or given a new version only by
the account that owns it (``puzzles.owner_id``: the account whose draft first
published it). Copying exposes the formal constraints (and validation then
the solution), which the public Arena API never reveals.

Ownership lives on the puzzle, so deleting the draft that published it keeps
it; deleting the account leaves the puzzle ownerless (only an operator can
then unpublish it: app/moderation.py). Owners can unpublish (``unpublish``)
and publish again from a draft.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

import pydantic
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.lab import LabDraft
from app.models.puzzle import Puzzle, PuzzleVersion
from app.schemas.arena import PuzzleDetail
from app.schemas.lab import (
    Ambiguity,
    DraftOut,
    DraftSummary,
    Issue,
    LabDraftContent,
    PublishResponse,
    SolverReport,
    UnpublishResponse,
    ValidationReport,
    ValidationSummary,
)
from app.services import arena
from app.services.publishing import PublishError, PuzzleContent, upsert_and_publish
from solver import SolverLimits, Status, parse_puzzle, solve, validate_puzzle, verify_solution

# Every Lab validation is bounded. Two solutions are enough to tell UNIQUE
# from MULTIPLE; a search that hits a limit is reported as UNVERIFIED.
LAB_LIMITS = SolverLimits(max_solutions=2, max_nodes=200_000, max_time_ms=5_000, max_trace_entries=20_000)

logger = logging.getLogger(__name__)


# -------------------------------------------------------------------- tokens


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _not_found() -> AppError:
    return AppError(404, "draft_not_found", "No draft with that id is available to you.")


def _key_matches(draft: LabDraft, token: str | None) -> bool:
    return bool(token) and draft.token_hash is not None and hmac.compare_digest(draft.token_hash, _hash(token))


def _load(session: Session, draft_id: str, token: str | None, user_id: str | None = None, *,
          lock: bool = False) -> LabDraft:
    """Load a draft the caller may use: its owner, or (for unowned drafts) the edit-key holder.
    Unknown id, wrong owner, and wrong key all look the same."""
    query = select(LabDraft).where(LabDraft.id == draft_id)
    if lock:
        query = query.with_for_update()
    draft = session.scalars(query).one_or_none() if len(draft_id) <= 36 else None
    if draft is None:
        raise _not_found()
    if draft.owner_id is not None:
        if user_id is None or not hmac.compare_digest(draft.owner_id, user_id):
            raise _not_found()
    elif not _key_matches(draft, token):
        raise _not_found()
    return draft


def own_published_ids(session: Session, user_id: str | None) -> set[int]:
    """Arena puzzles this account owns (first published from one of its drafts)."""
    if user_id is None:
        return set()
    return set(session.scalars(select(Puzzle.id).where(Puzzle.owner_id == user_id, Puzzle.kind == "arena")).all())


def sign_in_to_publish() -> AppError:
    return AppError(401, "not_authenticated",
                    "Sign in to publish. A draft kept with an edit key can be claimed into your account first.")


# ------------------------------------------------------------------- content


def template() -> LabDraftContent:
    """A small, valid starting point (3 people x 3 pets, no clues yet)."""
    return LabDraftContent.model_validate({
        "title": "Untitled puzzle",
        "slug": f"lab-{secrets.token_hex(3)}",
        "summary": "",
        "instructions": "",
        "difficulty": "easy",
        "puzzle_type": "grid",
        "categories": [
            {"id": "person", "name": "Person", "entities": [
                {"id": "person-1", "name": "Person 1"}, {"id": "person-2", "name": "Person 2"},
                {"id": "person-3", "name": "Person 3"}]},
            {"id": "pet", "name": "Pet", "entities": [
                {"id": "pet-1", "name": "Pet 1"}, {"id": "pet-2", "name": "Pet 2"}, {"id": "pet-3", "name": "Pet 3"}]},
        ],
        "clues": [],
    })


def formal_definition(content: LabDraftContent) -> dict[str, Any]:
    """The solver definition: categories plus every clue's constraints (no display text)."""
    constraints = []
    for clue in content.clues:
        for c in clue.constraints:
            data = c.model_dump(mode="json", exclude_none=True)
            data.pop("text", None)
            constraints.append(data)
    definition: dict[str, Any] = {
        "id": content.slug,
        "title": content.title,
        "categories": [c.model_dump(mode="json", exclude_none=True) for c in content.categories],
        "constraints": constraints,
    }
    if content.anchor:
        definition["anchor"] = content.anchor
    return definition


def clue_groups(content: LabDraftContent) -> list[dict[str, Any]]:
    return [{"id": clue.id, "text": clue.text.strip(), "constraint_ids": [c.id for c in clue.constraints]}
            for clue in content.clues]


def _constraint_index(content: LabDraftContent) -> list[tuple[int, int, str]]:
    """Flattened constraint position -> (clue index, constraint index, clue id)."""
    return [(ci, ki, clue.id) for ci, clue in enumerate(content.clues) for ki, _ in enumerate(clue.constraints)]


def definition_issues(content: LabDraftContent) -> list[Issue]:
    """Logical/reference problems, with paths mapped back to the clue editor."""
    issues: list[Issue] = []
    seen: set[str] = set()
    for i, clue in enumerate(content.clues):
        if clue.id in seen:
            issues.append(Issue(path=f"clues[{i}].id", code="duplicate_id", message=f"Duplicate clue id {clue.id!r}.",
                                clue_id=clue.id))
        seen.add(clue.id)
        if not clue.constraints:
            issues.append(Issue(path=f"clues[{i}].constraints", code="no_constraints",
                                message="This clue has no formal constraint, so it cannot affect the solution.",
                                clue_id=clue.id))
    index = _constraint_index(content)
    for issue in validate_puzzle(formal_definition(content)):
        path, clue_id = issue.path, None
        if path.startswith("constraints["):
            k = int(path[len("constraints["):path.index("]")])
            if k < len(index):
                ci, ki, clue_id = index[k]
                path = f"clues[{ci}].constraints[{ki}]" + path[path.index("]") + 1:]
        issues.append(Issue(path=path, code=issue.code, message=issue.message, clue_id=clue_id))
    return issues


def _dump(content: LabDraftContent) -> dict[str, Any]:
    """Stored form: no empty optional fields, and no per-constraint display text
    (in the Lab, display text belongs to the clue)."""
    data = content.model_dump(mode="json", exclude_none=True)
    for clue in data["clues"]:
        for c in clue["constraints"]:
            c.pop("text", None)
    return data


# ---------------------------------------------------------------- serialising


def _slug_of(session: Session, puzzle_id: int | None) -> str | None:
    if puzzle_id is None:
        return None
    return session.scalar(select(Puzzle.slug).where(Puzzle.id == puzzle_id))


def _is_live(session: Session, puzzle_id: int | None) -> bool:
    if puzzle_id is None:
        return False
    return session.scalar(select(Puzzle.status).where(Puzzle.id == puzzle_id)) == "published"


def to_out(session: Session, draft: LabDraft) -> DraftOut:
    return DraftOut(
        id=draft.id, revision=draft.revision, origin=draft.origin,
        content=_dump(LabDraftContent.model_validate(draft.content)),
        validation=ValidationSummary.model_validate(draft.validation) if draft.validation else None,
        published_slug=_slug_of(session, draft.published_puzzle_id), published_version=draft.published_version,
        based_on_slug=_slug_of(session, draft.base_puzzle_id), updated_at=draft.updated_at,
        access="account" if draft.owner_id else "edit_key",
        published_live=_is_live(session, draft.published_puzzle_id),
    )


def _status_label(draft: LabDraft) -> str:
    v = draft.validation
    if not v or v.get("revision") != draft.revision:
        return "VALIDATION_NEEDED"
    return v["status"]


# -------------------------------------------------------------------- CRUD


def create_draft(session: Session, content: LabDraftContent | None, *, origin: str = "blank",
                 base_puzzle_id: int | None = None, owner_id: str | None = None) -> tuple[LabDraft, str | None]:
    """A signed-in author's draft belongs to their account and has no edit key;
    an anonymous draft gets an edit key (returned once, stored hashed)."""
    content = content or template()
    token = None if owner_id else secrets.token_urlsafe(32)
    draft = LabDraft(id=str(uuid.uuid4()), token_hash=_hash(token) if token else None, owner_id=owner_id,
                     revision=1, title=content.title, origin=origin, content=_dump(content),
                     base_puzzle_id=base_puzzle_id)
    session.add(draft)
    session.commit()
    session.refresh(draft)
    return draft, token


def _summary(session: Session, draft: LabDraft) -> DraftSummary:
    return DraftSummary(
        id=draft.id, title=draft.title, slug=draft.content.get("slug", ""), revision=draft.revision,
        origin=draft.origin, status=_status_label(draft),
        published_slug=_slug_of(session, draft.published_puzzle_id),
        published_version=draft.published_version, updated_at=draft.updated_at,
        access="account" if draft.owner_id else "edit_key",
    )


def lookup(session: Session, keys) -> list[DraftSummary]:
    """Unowned drafts by edit key. Owned (or claimed) drafts never match a key."""
    items = []
    for key in keys:
        try:
            draft = _load(session, key.id, key.token)
        except AppError:
            continue  # unknown or wrong key: silently skipped
        items.append(_summary(session, draft))
    items.sort(key=lambda d: d.updated_at, reverse=True)
    return items


def list_owned(session: Session, user_id: str) -> list[DraftSummary]:
    drafts = session.scalars(select(LabDraft).where(LabDraft.owner_id == user_id)
                             .order_by(LabDraft.updated_at.desc(), LabDraft.id).limit(200)).all()
    return [_summary(session, d) for d in drafts]


def claim(session: Session, draft_id: str, token: str | None, user_id: str) -> DraftOut:
    """Move an unowned draft into the account, atomically, if the edit key is right.

    The row is locked, the key checked against the stored hash, and then the
    key is erased: after a claim the key opens nothing, so nobody holding a
    copy of it can reach the draft again.
    """
    draft = None
    if len(draft_id) <= 36:
        draft = session.scalars(select(LabDraft).where(LabDraft.id == draft_id).with_for_update()).one_or_none()
    if draft is None or draft.owner_id is not None or not _key_matches(draft, token):
        session.rollback()
        raise _not_found()
    draft.owner_id = user_id
    draft.token_hash = None
    draft.claimed_at = datetime.now(UTC)
    session.commit()
    session.refresh(draft)
    return to_out(session, draft)


def get_draft(session: Session, draft_id: str, token: str | None, user_id: str | None = None) -> DraftOut:
    return to_out(session, _load(session, draft_id, token, user_id))


def update_draft(session: Session, draft_id: str, token: str | None, revision: int,
                 content: LabDraftContent, user_id: str | None = None) -> DraftOut:
    draft = _load(session, draft_id, token, user_id, lock=True)
    if revision != draft.revision:
        raise AppError(409, "stale_revision",
                       "This draft was saved elsewhere since you opened it. Reload it before saving again.",
                       {"current_revision": draft.revision})
    draft.content = _dump(content)
    draft.title = content.title
    draft.revision += 1
    session.commit()
    session.refresh(draft)
    return to_out(session, draft)


def delete_draft(session: Session, draft_id: str, token: str | None, user_id: str | None = None) -> None:
    draft = _load(session, draft_id, token, user_id, lock=True)
    session.delete(draft)  # published versions are separate and stay untouched
    session.commit()


def editable_puzzles(session: Session, user_id: str | None, public: bool = False) -> list:
    """Arena puzzles the caller may open as a draft: all of them in trusted mode,
    only the caller's own in public mode."""
    if not public:
        return arena.list_puzzles(session, 50, 0).items
    ids = own_published_ids(session, user_id)
    return arena.list_puzzles(session, 50, 0, only_ids=ids).items if ids else []


def from_published(session: Session, slug: str, owner_id: str | None = None,
                   public: bool = False) -> tuple[LabDraft, str | None]:
    """Start a new draft from a published Arena puzzle (never a case puzzle)."""
    p = arena.load_published(session, slug)  # Arena only: kind == "arena"
    if public and p.puzzle_id not in own_published_ids(session, owner_id):
        raise AppError(404, "puzzle_not_found", "No published puzzle has that name.")  # as if unknown
    definition = p.definition.model_dump(mode="json", exclude_none=True)
    by_id = {c["id"]: c for c in definition.get("constraints", [])}
    clues = []
    for clue in p.clues:
        constraints = []
        statement_text = {s["id"]: s["text"] for s in clue.get("statements", [])}
        for cid in clue["constraint_ids"]:
            c = dict(by_id[cid])
            if c.get("type") == "truth_count":
                c["statements"] = [dict(s, text=statement_text.get(s["id"], "")) for s in c["statements"]]
            constraints.append(c)
        clues.append({"id": clue["id"], "text": clue["text"], "constraints": constraints})
    content = LabDraftContent.model_validate({
        "title": p.title, "slug": p.slug, "summary": p.summary, "instructions": p.instructions,
        "difficulty": p.difficulty, "puzzle_type": p.puzzle_type, "anchor": definition.get("anchor"),
        "categories": definition["categories"], "clues": clues,
    })
    return create_draft(session, content, origin="published", base_puzzle_id=p.puzzle_id, owner_id=owner_id)


# ---------------------------------------------------------------- validation


def _slug_conflict(session: Session, draft: LabDraft, slug: str, public: bool = False) -> str | None:
    existing = session.execute(select(Puzzle.id, Puzzle.kind).where(Puzzle.slug == slug)).one_or_none()
    if existing is None:
        return None
    if existing.kind != "arena":
        return f"The slug {slug!r} is used by a detective case. Choose another slug."
    if public:
        if existing.id in own_published_ids(session, draft.owner_id):
            return None  # a new version of a puzzle this account published
        return (f"The slug {slug!r} already belongs to a published puzzle that your account did not publish. "
                "Choose another slug to publish this as a new puzzle.")
    if existing.id in (draft.base_puzzle_id, draft.published_puzzle_id):
        return None  # publishing a new version of this draft's own puzzle
    return (f"The slug {slug!r} already belongs to another published puzzle. Choose another slug, "
            "or open that puzzle with 'Edit a published puzzle'.")


def _text_blockers(content: LabDraftContent) -> list[str]:
    blockers = []
    if not content.clues:
        blockers.append("Add at least one clue.")
    if not content.summary.strip():
        blockers.append("Write a short summary for the puzzle list.")
    if not content.instructions.strip():
        blockers.append("Write instructions for players.")
    for i, clue in enumerate(content.clues, start=1):
        if not clue.text.strip():
            blockers.append(f"Clue {i} has no text for players.")
        for c in clue.constraints:
            if c.type == "truth_count" and any(not (s.text or "").strip() for s in c.statements):
                blockers.append(f"Clue {i} has a statement without text.")
    return blockers


_STATUS_BLOCKER = {
    Status.INCONSISTENT: "The solver proved the clues contradict each other: no arrangement satisfies them all.",
    Status.MULTIPLE: "The solver found more than one valid arrangement. Add or tighten clues until only one remains.",
    Status.UNVERIFIED: "The solver could not finish checking within its limits, so uniqueness is not proven. "
                       "Simplify the puzzle or add clues that narrow it down.",
}


def _solver_report(content: LabDraftContent, limits: SolverLimits) -> SolverReport:
    definition = formal_definition(content)
    parsed = parse_puzzle(definition)
    result = solve(parsed, limits)
    names = {e.id: e.name for c in parsed.categories for e in c.entities}
    owner = {c.id: clue.id for clue in content.clues for c in clue.constraints}

    contradiction, contradiction_clues = None, []
    if result.status is Status.INCONSISTENT:
        entry = next((t for t in result.trace if t.kind == "contradiction" and t.level == 0), None)
        if entry is not None:
            contradiction = entry.explanation
            # The clues behind the contradiction: the one that raised it, plus
            # those whose eliminations emptied that entity's possibilities.
            involved = set(entry.constraint_ids)
            if entry.entity is not None:
                for t in result.trace:
                    if t.step > entry.step:
                        break
                    if t.kind == "elimination" and t.level == 0 and t.entity == entry.entity:
                        involved |= set(t.constraint_ids)
            contradiction_clues = sorted({owner[c] for c in involved if c in owner})
        else:
            contradiction = "No arrangement satisfies every clue; this was found by exhaustive search."

    ambiguities: list[Ambiguity] = []
    if result.status is Status.MULTIPLE and len(result.solutions) >= 2:
        a, b = result.solutions[0].assignment, result.solutions[1].assignment
        anchor_ids = {e.id for e in parsed.anchor_category.entities}
        for entity in a:
            if entity not in anchor_ids and a[entity] != b[entity]:
                ambiguities.append(Ambiguity(entity=entity, entity_name=names[entity],
                                             rows=[names[a[entity]], names[b[entity]]]))

    solution = verified = None
    if result.status is Status.UNIQUE:
        solution = {names[row]: {cat: names[e] for cat, e in cells.items()}
                    for row, cells in result.solution.rows.items()}
        verified = verify_solution(parsed, result.solution.assignment).valid

    return SolverReport(
        status=result.status.value, exhaustive=result.stats.exhaustive,
        proven=result.status is not Status.UNVERIFIED and (result.stats.exhaustive or result.status is Status.MULTIPLE),
        solutions_found=result.stats.solutions_found, proven_solution_count=result.proven_solution_count,
        stop_reason=result.stats.stop_reason, nodes=result.stats.nodes, elapsed_ms=result.stats.elapsed_ms,
        forced_deductions=sum(1 for t in result.trace if t.is_forced),
        limits={"max_nodes": limits.max_nodes, "max_time_ms": limits.max_time_ms, "max_solutions": limits.max_solutions},
        contradiction=contradiction, contradiction_clue_ids=contradiction_clues, ambiguities=ambiguities,
        solution=solution, solution_verified=verified,
    )


def build_report(session: Session, draft: LabDraft, limits: SolverLimits | None = None,
                 public: bool = False) -> ValidationReport:
    limits = limits or LAB_LIMITS
    content = LabDraftContent.model_validate(draft.content)
    issues = definition_issues(content)
    blockers: list[str] = []
    solver_report = None
    if issues:
        blockers.append(f"Fix the {len(issues)} problem(s) in the definition first.")
    else:
        solver_report = _solver_report(content, limits)
        status = Status(solver_report.status)
        if status is not Status.UNIQUE:
            blockers.append(_STATUS_BLOCKER[status])
        elif not solver_report.solution_verified:
            blockers.append("The solution failed independent verification.")  # would indicate a solver bug
    blockers += _text_blockers(content)
    conflict = _slug_conflict(session, draft, content.slug, public)
    if conflict:
        blockers.append(conflict)
    return ValidationReport(
        draft_id=draft.id, revision=draft.revision, checked_at=datetime.now(UTC), definition_valid=not issues,
        issues=issues, solver=solver_report, publish_blockers=blockers, eligible_to_publish=not blockers,
    )


def validate_draft(session: Session, draft_id: str, token: str | None,
                   limits: SolverLimits | None = None, user_id: str | None = None,
                   public: bool = False) -> ValidationReport:
    draft = _load(session, draft_id, token, user_id, lock=True)
    report = build_report(session, draft, limits, public)
    draft.validation = ValidationSummary(
        revision=report.revision,
        status="INVALID" if report.solver is None else report.solver.status,
        eligible_to_publish=report.eligible_to_publish, checked_at=report.checked_at,
    ).model_dump(mode="json")
    session.commit()
    return report


# ------------------------------------------------------------------- preview


def preview(session: Session, draft_id: str, token: str | None, user_id: str | None = None) -> PuzzleDetail:
    """The draft exactly as the Arena would show it (public model; no solution)."""
    draft = _load(session, draft_id, token, user_id)
    content = LabDraftContent.model_validate(draft.content)
    issues = definition_issues(content)
    if issues:
        raise AppError(422, "draft_invalid", "Fix the problems in the definition before previewing.",
                       {"issues": [i.model_dump() for i in issues[:20]]})
    definition = parse_puzzle(formal_definition(content))
    clues = []
    for clue in content.clues:
        statements = [{"id": s.id, "speaker": s.speaker, "text": s.text or ""}
                      for c in clue.constraints if c.type == "truth_count" for s in c.statements]
        clues.append({"id": clue.id, "text": clue.text or "(no clue text yet)",
                      "constraint_ids": [c.id for c in clue.constraints], "statements": statements})
    loaded = arena.LoadedPuzzle(
        puzzle_id=0, version_id=0, version=draft.revision, content_hash="", slug=content.slug,
        title=content.title, summary=content.summary, instructions=content.instructions,
        difficulty=content.difficulty, puzzle_type=content.puzzle_type, definition=definition, clues=clues,
    )
    return arena.public_detail(loaded)


# ------------------------------------------------------------------- publish


def publish(session: Session, draft_id: str, token: str | None, revision: int,
            user_id: str | None = None, public: bool = False) -> PublishResponse:
    """Re-validate everything on the server and publish atomically."""
    if public and user_id is None:
        raise sign_in_to_publish()
    draft = _load(session, draft_id, token, user_id, lock=True)
    if revision != draft.revision:
        raise AppError(409, "stale_revision", "The draft changed since you validated it. Validate again.",
                       {"current_revision": draft.revision})
    report = build_report(session, draft, public=public)  # fresh server-side validation; client results are not trusted
    if not report.eligible_to_publish:
        session.rollback()
        raise AppError(422, "publish_refused", "This draft cannot be published yet.",
                       {"blockers": report.publish_blockers})

    content = LabDraftContent.model_validate(draft.content)
    puzzle_content = PuzzleContent(
        slug=content.slug, title=content.title, summary=content.summary.strip(),
        instructions=content.instructions.strip(), difficulty=content.difficulty,
        puzzle_type=content.puzzle_type, definition=formal_definition(content), kind="arena",
        clue_groups=tuple(clue_groups(content)),
    )
    try:
        outcome = upsert_and_publish(session, puzzle_content)  # the existing UNIQUE-only gate
        session.flush()
        puzzle = session.scalars(select(Puzzle).where(Puzzle.slug == content.slug)).one()
        version = session.scalars(select(PuzzleVersion).where(
            PuzzleVersion.puzzle_id == puzzle.id, PuzzleVersion.version == puzzle.published_version)).one()
        check = verify_solution(version.definition, version.solution or {})
        if not check.valid:
            raise PublishError("the stored solution failed independent verification")
    except (PublishError, pydantic.ValidationError) as exc:
        session.rollback()  # nothing from this attempt is kept; the draft is unchanged
        raise AppError(422, "publish_refused", "Publishing was refused.", {"blockers": [str(exc)]}) from None

    if outcome == "created":
        puzzle.owner_id = draft.owner_id  # the first publisher owns it (None for keyed drafts outside production)
    draft.published_puzzle_id = puzzle.id
    draft.published_version = version.version
    draft.base_puzzle_id = draft.base_puzzle_id or puzzle.id
    draft.validation = ValidationSummary(revision=draft.revision, status="UNIQUE", eligible_to_publish=True,
                                         checked_at=report.checked_at).model_dump(mode="json")
    session.commit()
    messages = {
        "created": "Published as a new Arena puzzle.",
        "new_version": f"Published as version {version.version}. Earlier versions are kept unchanged.",
        "unchanged": "Nothing changed since the last publication.",
        "republished": f"Version {version.version} is live again.",
    }
    return PublishResponse(slug=content.slug, version=version.version, outcome=outcome, message=messages[outcome])



# ----------------------------------------------------------------- unpublish


def unpublish(session: Session, slug: str, user_id: str) -> UnpublishResponse:
    """Take one of the caller's own Arena puzzles out of every public API.

    Only the owner may do this; any other puzzle (someone else's, a built-in
    one, a case puzzle, or an unknown slug) looks like an unknown slug (404).
    Nothing is deleted: versions, attempts, and saved progress stay, and the
    latest unpublish is recorded on the puzzle. Repeating it changes nothing.
    Publishing again from a draft restores it.
    """
    puzzle = session.scalars(select(Puzzle).where(Puzzle.slug == slug, Puzzle.kind == "arena")
                             .with_for_update()).one_or_none()
    if (puzzle is None or puzzle.owner_id is None or not hmac.compare_digest(puzzle.owner_id, user_id)
            or puzzle.status not in ("published", "unpublished")):
        session.rollback()
        raise AppError(404, "puzzle_not_found", "No published puzzle of yours has that name.")
    if puzzle.status == "unpublished":
        session.rollback()
        return UnpublishResponse(slug=slug, outcome="already_unpublished",
                                 message="This puzzle was already unpublished.")
    puzzle.status = "unpublished"
    puzzle.unpublished_at = datetime.now(UTC)
    puzzle.unpublished_by_id = user_id
    puzzle.unpublished_reason = "Unpublished by its owner."
    session.commit()
    logger.info("Puzzle %s unpublished by its owner (user %s)", slug, user_id)
    return UnpublishResponse(slug=slug, outcome="unpublished",
                             message="Unpublished. It no longer appears in the Arena; publish the draft again to "
                                     "restore it.")

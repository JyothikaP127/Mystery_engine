"""Operator moderation for Arena puzzles: no ad hoc SQL needed.

Run from backend/ with the target database configured (DATABASE_URL, or the
DB_* settings in backend/.env):

    python -m app.moderation show <slug>
    python -m app.moderation list-unpublished
    python -m app.moderation unpublish <slug> --reason "Offensive title" [--yes]
    python -m app.moderation restore <slug> [--yes]

``unpublish`` and ``restore`` only describe what they would do unless
``--yes`` is given. Nothing is ever deleted: versions, attempts, drafts, and
saved progress are kept, and the puzzle records who unpublished it (no
account for an operator), when, and why. Seeding never republishes an
unpublished puzzle, so an operator's decision survives restarts and deploys.
``restore`` republishes the same version through the normal publishing gate
(it must still be proven UNIQUE). Detective case puzzles are managed in code
(app/content/detective_cases.py) and cannot be changed here.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import create_db_engine, create_session_factory
from app.models.puzzle import Puzzle, PuzzleVersion
from app.services.publishing import PublishError, publish_version


def _describe(p: Puzzle) -> str:
    owner = p.owner_id or "none (built-in or ownerless)"
    lines = [f"{p.slug}: {p.title!r}", f"  status: {p.status}, published version: {p.published_version}",
             f"  owner account: {owner}"]
    if p.unpublished_at:
        by = p.unpublished_by_id or "an operator"
        lines.append(f"  last unpublished: {p.unpublished_at:%Y-%m-%d %H:%M} UTC by {by}: {p.unpublished_reason}")
    return "\n".join(lines)


def _load(session: Session, slug: str) -> Puzzle:
    puzzle = session.scalars(select(Puzzle).where(Puzzle.slug == slug, Puzzle.kind == "arena")
                             .with_for_update()).one_or_none()
    if puzzle is None:
        raise SystemExit(f"No Arena puzzle has the slug {slug!r}.")
    return puzzle


def run(session: Session, argv: list[str], out=print) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.moderation")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show").add_argument("slug")
    sub.add_parser("list-unpublished")
    un = sub.add_parser("unpublish")
    un.add_argument("slug")
    un.add_argument("--reason", required=True, help="Why (stored on the puzzle, at most 300 characters).")
    un.add_argument("--yes", action="store_true", help="Apply the change (otherwise only describe it).")
    re = sub.add_parser("restore")
    re.add_argument("slug")
    re.add_argument("--yes", action="store_true", help="Apply the change (otherwise only describe it).")
    args = parser.parse_args(argv)

    if args.command == "list-unpublished":
        rows = session.scalars(select(Puzzle).where(Puzzle.status == "unpublished").order_by(Puzzle.slug)).all()
        out("\n".join(_describe(p) for p in rows) or "No unpublished puzzles.")
        return 0

    puzzle = _load(session, args.slug)
    out(_describe(puzzle))
    if args.command == "show":
        return 0

    if args.command == "unpublish":
        reason = " ".join(args.reason.split())[:300]
        if not reason:
            raise SystemExit("Give a reason with --reason.")
        if puzzle.status != "published":
            out(f"Nothing to do: the puzzle is {puzzle.status}.")
            return 0
        if not args.yes:
            out("Would unpublish it. Run again with --yes to apply.")
            return 0
        puzzle.status = "unpublished"
        puzzle.unpublished_at = datetime.now(UTC)
        puzzle.unpublished_by_id = None
        puzzle.unpublished_reason = f"Operator: {reason}"[:300]
        session.commit()
        out("Unpublished. It no longer appears in any public API.")
        return 0

    # restore
    if puzzle.status != "unpublished":
        out(f"Nothing to do: the puzzle is {puzzle.status}.")
        return 0
    version = session.scalars(select(PuzzleVersion).where(
        PuzzleVersion.puzzle_id == puzzle.id, PuzzleVersion.version == puzzle.published_version)).one()
    if not args.yes:
        out(f"Would republish version {version.version}. Run again with --yes to apply.")
        return 0
    try:
        publish_version(puzzle, version)  # the UNIQUE-only publishing gate
    except PublishError as exc:
        session.rollback()
        raise SystemExit(f"Not restored: {exc}") from None
    session.commit()
    out(f"Restored: version {version.version} is live again.")
    return 0


def main(argv: list[str] | None = None) -> int:
    engine = create_db_engine(get_settings())
    try:
        with create_session_factory(engine)() as session:
            return run(session, sys.argv[1:] if argv is None else argv)
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())

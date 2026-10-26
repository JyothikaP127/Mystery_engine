"""Arena puzzle storage.

* ``Puzzle``: stable identity, slug, and player-facing metadata.
* ``PuzzleVersion``: an immutable, validated snapshot of the formal
  definition (solver JSON), the display clues, and the private solution.
* ``PuzzleAttempt``: an anonymous record of each answer check.

A puzzle is playable only when ``status == "published"`` and
``published_version`` points at one of its versions whose validation status
is ``UNIQUE`` (enforced by ``app.services.publishing``). An ``unpublished``
Arena puzzle keeps its versions and attempts but is served by no public API;
``owner_id`` is the account that first published it from a Lab draft (none
for built-in puzzles), and the ``unpublished_*`` columns audit the latest
unpublish (see app/services/lab.py and app/moderation.py).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

DIFFICULTIES = ("easy", "medium", "hard")
PUZZLE_TYPES = ("grid", "ordering", "truth")
PUZZLE_STATUSES = ("draft", "published", "unpublished")
# "arena" puzzles appear in the Arena; "case" puzzles hold the formal logic
# of a detective case and are reached only through their case.
PUZZLE_KINDS = ("arena", "case")
VALIDATION_STATUSES = ("UNIQUE", "MULTIPLE", "INCONSISTENT", "UNVERIFIED")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Puzzle(Base):
    __tablename__ = "puzzles"
    __table_args__ = (
        CheckConstraint(_in("difficulty", DIFFICULTIES), name="difficulty"),
        CheckConstraint(_in("puzzle_type", PUZZLE_TYPES), name="puzzle_type"),
        CheckConstraint(_in("status", PUZZLE_STATUSES), name="status"),
        CheckConstraint(_in("kind", PUZZLE_KINDS), name="kind"),
        CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug_format"),
        CheckConstraint("status <> 'published' OR published_version IS NOT NULL", name="published_has_version"),
        CheckConstraint(
            "status <> 'unpublished' OR "
            "(kind = 'arena' AND published_version IS NOT NULL AND unpublished_at IS NOT NULL)",
            name="unpublished_is_arena_with_history",
        ),
        # The published version must be one of this puzzle's own versions.
        ForeignKeyConstraint(
            ["id", "published_version"],
            ["puzzle_versions.puzzle_id", "puzzle_versions.version"],
            name="fk_puzzles_published_version",
            use_alter=True,
        ),
    )

    # autoincrement must be explicit: id is also part of the composite FK above.
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    title: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(String(300))
    instructions: Mapped[str] = mapped_column(Text)
    difficulty: Mapped[str] = mapped_column(String(16))
    puzzle_type: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), server_default="draft")
    kind: Mapped[str] = mapped_column(String(16), server_default="arena")
    published_version: Mapped[int | None] = mapped_column(Integer)
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    unpublished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unpublished_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    unpublished_reason: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PuzzleVersion(Base):
    __tablename__ = "puzzle_versions"
    __table_args__ = (
        UniqueConstraint("puzzle_id", "version", name="uq_puzzle_versions_puzzle_id_version"),
        UniqueConstraint("puzzle_id", "content_hash", name="uq_puzzle_versions_puzzle_id_content_hash"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(_in("validation_status", VALIDATION_STATUSES), name="validation_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    puzzle_id: Mapped[int] = mapped_column(ForeignKey("puzzles.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    schema_version: Mapped[int] = mapped_column(Integer)
    # Formal solver definition (solver.model.Puzzle JSON, without display text).
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Display clues: [{"id", "text", "constraint_ids", "statements"?}].
    clues: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # PRIVATE: entity id -> row id. Never serialized into public responses.
    solution: Mapped[dict[str, str] | None] = mapped_column(JSONB)
    # sha256 of the canonical definition + clues; makes seeding idempotent.
    content_hash: Mapped[str] = mapped_column(String(64))
    validation_status: Mapped[str] = mapped_column(String(16))
    validation_stats: Mapped[dict[str, Any]] = mapped_column(JSONB)
    validated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PuzzleAttempt(Base):
    """One answer check. Deliberately anonymous: no user, session, or IP."""

    __tablename__ = "puzzle_attempts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    puzzle_version_id: Mapped[int] = mapped_column(
        ForeignKey("puzzle_versions.id", ondelete="CASCADE"), index=True
    )
    is_correct: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

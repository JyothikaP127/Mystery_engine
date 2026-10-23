"""Saved player progress for signed-in players.

One row per (user, published version). Progress is never reinterpreted
against another version: when a puzzle or case is updated, the player starts
the new version fresh and the old row stays as history.

* ``state`` is the player's own work (grid marks, notes, working theory),
  validated against the exact version before it is stored. ``revision`` is
  bumped on every save and must match on the next one (optimistic locking).
* ``status``, ``attempts``, ``hints_used``, ``solved_at`` and ``history`` are
  written only by the server, from its own answer checks and hints. A client
  can never mark something solved.
* Nothing here stores a solution, culprit, or epilogue.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.puzzle import _in

PROGRESS_STATUSES = ("in_progress", "solved")


class _ProgressColumns:
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, server_default="0")
    state: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), server_default="in_progress")
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    hints_used: Mapped[int] = mapped_column(Integer, server_default="0")
    # First time this version was solved; kept when the player restarts.
    solved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Server-written log of answer checks: [{"at", "correct", "count"}], newest last, capped.
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ArenaProgress(_ProgressColumns, Base):
    __tablename__ = "arena_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "puzzle_version_id", name="uq_arena_progress_user_id_puzzle_version_id"),
        CheckConstraint(_in("status", PROGRESS_STATUSES), name="status"),
        CheckConstraint("revision >= 0 AND attempts >= 0 AND hints_used >= 0", name="counts_non_negative"),
    )

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    puzzle_id: Mapped[int] = mapped_column(ForeignKey("puzzles.id", ondelete="CASCADE"), index=True)
    puzzle_version_id: Mapped[int] = mapped_column(ForeignKey("puzzle_versions.id", ondelete="CASCADE"))


class CaseProgress(_ProgressColumns, Base):
    __tablename__ = "case_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "case_version_id", name="uq_case_progress_user_id_case_version_id"),
        CheckConstraint(_in("status", PROGRESS_STATUSES), name="status"),
        CheckConstraint("revision >= 0 AND attempts >= 0 AND hints_used >= 0", name="counts_non_negative"),
    )

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    case_version_id: Mapped[int] = mapped_column(ForeignKey("case_versions.id", ondelete="CASCADE"))

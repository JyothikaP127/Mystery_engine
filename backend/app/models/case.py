"""Detective case storage.

A case pairs an investigative *dossier* (narrative, suspects, evidence,
timeline, relationships) with a verified puzzle version that holds the
case's formal logic. The puzzle side reuses the Arena tables, publishing
gate (UNIQUE only), checker, hints, and anonymous attempt records.

* ``Case``: stable identity, slug, and listing metadata.
* ``CaseVersion``: an immutable dossier snapshot linked to exactly one
  ``PuzzleVersion`` (the formal definition and private solution).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.puzzle import DIFFICULTIES, PUZZLE_STATUSES, _in


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint(_in("difficulty", DIFFICULTIES), name="difficulty"),
        CheckConstraint(_in("status", PUZZLE_STATUSES), name="status"),
        CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug_format"),
        CheckConstraint("status <> 'published' OR published_version IS NOT NULL", name="published_has_version"),
        ForeignKeyConstraint(
            ["id", "published_version"],
            ["case_versions.case_id", "case_versions.version"],
            name="fk_cases_published_version",
            use_alter=True,
        ),
    )

    # autoincrement must be explicit: id is also part of the composite FK above.
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    title: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(String(300))
    setting: Mapped[str] = mapped_column(String(80))
    difficulty: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), server_default="draft")
    published_version: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CaseVersion(Base):
    __tablename__ = "case_versions"
    __table_args__ = (
        UniqueConstraint("case_id", "version", name="uq_case_versions_case_id_version"),
        UniqueConstraint("case_id", "content_hash", name="uq_case_versions_case_id_content_hash"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    # The verified formal logic. RESTRICT: a version in use cannot vanish.
    puzzle_version_id: Mapped[int] = mapped_column(
        ForeignKey("puzzle_versions.id", ondelete="RESTRICT"), index=True
    )
    # Validated dossier (app.schemas.case_dossier.CaseDossier). Contains the
    # private epilogue, so it is never serialized directly.
    dossier: Mapped[dict[str, Any]] = mapped_column(JSONB)
    content_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

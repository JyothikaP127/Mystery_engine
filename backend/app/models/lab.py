"""Mystery Lab drafts.

A draft is editable work in progress, kept apart from the immutable
``puzzle_versions``. Publishing a draft goes through the normal publishing
gate and creates a *new* puzzle version; a draft never edits a published
version.

Access model:

* Drafts made while signed in belong to that account (``owner_id``) and are
  reachable only through the owner's session. They have no edit key.
* Drafts made without an account (and drafts from Phase 5) have a random edit
  key, shown once and stored here only as a SHA-256 hash.
* An owner can *claim* a keyed draft by presenting its key; the key is then
  erased, so it can never be used again (no takeover of a claimed draft).

The whole Lab can be switched off with LAB_ENABLED.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.puzzle import _in

DRAFT_ORIGINS = ("blank", "generated", "published")


class LabDraft(Base):
    __tablename__ = "lab_drafts"
    __table_args__ = (
        CheckConstraint(_in("origin", DRAFT_ORIGINS), name="origin"),
        CheckConstraint("revision >= 1", name="revision_positive"),
        # Every draft is reachable somehow: by its owner or by its edit key.
        CheckConstraint("owner_id IS NOT NULL OR token_hash IS NOT NULL", name="has_access_path"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # random UUID
    # Null for account-owned drafts (and for claimed drafts: the key is erased).
    token_hash: Mapped[str | None] = mapped_column(String(64))
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Incremented on every save; clients must send the revision they edited.
    revision: Mapped[int] = mapped_column(Integer, server_default="1")
    title: Mapped[str] = mapped_column(String(120))
    origin: Mapped[str] = mapped_column(String(16), server_default="blank")
    # Validated LabDraftContent (app.schemas.lab). May still contain logical
    # problems; those are reported by validation and block publishing.
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Author-only summary of the latest validation, tied to a revision.
    validation: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # The published puzzle this draft edits (when opened from a puzzle).
    base_puzzle_id: Mapped[int | None] = mapped_column(ForeignKey("puzzles.id", ondelete="SET NULL"))
    # Where this draft was last published to.
    published_puzzle_id: Mapped[int | None] = mapped_column(ForeignKey("puzzles.id", ondelete="SET NULL"))
    published_version: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

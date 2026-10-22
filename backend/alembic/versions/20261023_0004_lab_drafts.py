"""Mystery Lab: lab_drafts

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lab_drafts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("origin", sa.String(length=16), server_default="blank", nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("validation", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("base_puzzle_id", sa.Integer(), nullable=True),
        sa.Column("published_puzzle_id", sa.Integer(), nullable=True),
        sa.Column("published_version", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("origin IN ('blank', 'generated', 'published')", name=op.f("ck_lab_drafts_origin")),
        sa.CheckConstraint("revision >= 1", name=op.f("ck_lab_drafts_revision_positive")),
        sa.ForeignKeyConstraint(["base_puzzle_id"], ["puzzles.id"],
                                name=op.f("fk_lab_drafts_base_puzzle_id_puzzles"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["published_puzzle_id"], ["puzzles.id"],
                                name=op.f("fk_lab_drafts_published_puzzle_id_puzzles"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_drafts")),
    )


def downgrade() -> None:
    op.drop_table("lab_drafts")

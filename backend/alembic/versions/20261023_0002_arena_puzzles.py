"""Arena: puzzles, puzzle_versions, puzzle_attempts

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "puzzles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("summary", sa.String(length=300), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(length=16), nullable=False),
        sa.Column("puzzle_type", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="draft", nullable=False),
        sa.Column("published_version", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("difficulty IN ('easy', 'medium', 'hard')", name=op.f("ck_puzzles_difficulty")),
        sa.CheckConstraint("puzzle_type IN ('grid', 'ordering', 'truth')", name=op.f("ck_puzzles_puzzle_type")),
        sa.CheckConstraint("status IN ('draft', 'published')", name=op.f("ck_puzzles_status")),
        sa.CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_puzzles_slug_format")),
        sa.CheckConstraint(
            "status <> 'published' OR published_version IS NOT NULL", name=op.f("ck_puzzles_published_has_version")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_puzzles")),
        sa.UniqueConstraint("slug", name=op.f("uq_puzzles_slug")),
    )
    op.create_table(
        "puzzle_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("puzzle_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("definition", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("clues", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("solution", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("validation_status", sa.String(length=16), nullable=False),
        sa.Column("validation_stats", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_puzzle_versions_version_positive")),
        sa.CheckConstraint(
            "validation_status IN ('UNIQUE', 'MULTIPLE', 'INCONSISTENT', 'UNVERIFIED')",
            name=op.f("ck_puzzle_versions_validation_status"),
        ),
        sa.ForeignKeyConstraint(
            ["puzzle_id"], ["puzzles.id"], name=op.f("fk_puzzle_versions_puzzle_id_puzzles"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_puzzle_versions")),
        sa.UniqueConstraint("puzzle_id", "version", name="uq_puzzle_versions_puzzle_id_version"),
        sa.UniqueConstraint("puzzle_id", "content_hash", name="uq_puzzle_versions_puzzle_id_content_hash"),
    )
    op.create_index(op.f("ix_puzzle_versions_puzzle_id"), "puzzle_versions", ["puzzle_id"], unique=False)
    # Added after both tables exist: puzzles -> its own published version.
    op.create_foreign_key(
        "fk_puzzles_published_version",
        "puzzles",
        "puzzle_versions",
        ["id", "published_version"],
        ["puzzle_id", "version"],
    )
    op.create_table(
        "puzzle_attempts",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("puzzle_version_id", sa.Integer(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["puzzle_version_id"],
            ["puzzle_versions.id"],
            name=op.f("fk_puzzle_attempts_puzzle_version_id_puzzle_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_puzzle_attempts")),
    )
    op.create_index(op.f("ix_puzzle_attempts_puzzle_version_id"), "puzzle_attempts", ["puzzle_version_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_puzzle_attempts_puzzle_version_id"), table_name="puzzle_attempts")
    op.drop_table("puzzle_attempts")
    op.drop_constraint("fk_puzzles_published_version", "puzzles", type_="foreignkey")
    op.drop_index(op.f("ix_puzzle_versions_puzzle_id"), table_name="puzzle_versions")
    op.drop_table("puzzle_versions")
    op.drop_table("puzzles")

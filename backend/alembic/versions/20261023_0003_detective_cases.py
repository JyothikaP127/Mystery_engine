"""Detective cases: puzzles.kind, cases, case_versions

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Existing puzzles are Arena puzzles; the default keeps them that way.
    op.add_column("puzzles", sa.Column("kind", sa.String(length=16), server_default="arena", nullable=False))
    op.create_check_constraint(op.f("ck_puzzles_kind"), "puzzles", "kind IN ('arena', 'case')")

    op.create_table(
        "cases",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("summary", sa.String(length=300), nullable=False),
        sa.Column("setting", sa.String(length=80), nullable=False),
        sa.Column("difficulty", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="draft", nullable=False),
        sa.Column("published_version", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("difficulty IN ('easy', 'medium', 'hard')", name=op.f("ck_cases_difficulty")),
        sa.CheckConstraint("status IN ('draft', 'published')", name=op.f("ck_cases_status")),
        sa.CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_cases_slug_format")),
        sa.CheckConstraint(
            "status <> 'published' OR published_version IS NOT NULL", name=op.f("ck_cases_published_has_version")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cases")),
        sa.UniqueConstraint("slug", name=op.f("uq_cases_slug")),
    )
    op.create_table(
        "case_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("puzzle_version_id", sa.Integer(), nullable=False),
        sa.Column("dossier", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_case_versions_version_positive")),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], name=op.f("fk_case_versions_case_id_cases"),
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["puzzle_version_id"], ["puzzle_versions.id"],
                                name=op.f("fk_case_versions_puzzle_version_id_puzzle_versions"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_versions")),
        sa.UniqueConstraint("case_id", "version", name="uq_case_versions_case_id_version"),
        sa.UniqueConstraint("case_id", "content_hash", name="uq_case_versions_case_id_content_hash"),
    )
    op.create_index(op.f("ix_case_versions_case_id"), "case_versions", ["case_id"], unique=False)
    op.create_index(op.f("ix_case_versions_puzzle_version_id"), "case_versions", ["puzzle_version_id"], unique=False)
    op.create_foreign_key(
        "fk_cases_published_version", "cases", "case_versions", ["id", "published_version"], ["case_id", "version"]
    )


def downgrade() -> None:
    op.drop_constraint("fk_cases_published_version", "cases", type_="foreignkey")
    op.drop_index(op.f("ix_case_versions_puzzle_version_id"), table_name="case_versions")
    op.drop_index(op.f("ix_case_versions_case_id"), table_name="case_versions")
    op.drop_table("case_versions")
    op.drop_table("cases")
    op.drop_constraint(op.f("ck_puzzles_kind"), "puzzles", type_="check")
    op.drop_column("puzzles", "kind")

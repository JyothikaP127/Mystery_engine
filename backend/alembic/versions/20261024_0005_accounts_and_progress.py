"""Accounts, sessions, saved progress, and Lab draft ownership

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-24

Adds users, user_sessions, auth_rate_limits, arena_progress, and
case_progress. Existing Lab drafts keep their edit keys: owner_id is added
as a nullable column, so no draft is changed, transferred, or deleted.
token_hash becomes nullable because account-owned (and claimed) drafts have
no edit key.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    ]


def _progress_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("revision", sa.Integer(), server_default="0", nullable=False),
        sa.Column("state", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="in_progress", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("hints_used", sa.Integer(), server_default="0", nullable=False),
        sa.Column("solved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("history", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        *_timestamps(),
        sa.Column("user_id", sa.String(length=36), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("display_name", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("password_changed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("status IN ('active', 'disabled')", name=op.f("ck_users_status")),
        sa.CheckConstraint("email = lower(btrim(email))", name=op.f("ck_users_email_normalized")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_user_sessions_user_id_users"),
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_user_sessions_token_hash")),
    )
    op.create_index(op.f("ix_user_sessions_user_id"), "user_sessions", ["user_id"])
    op.create_index(op.f("ix_user_sessions_expires_at"), "user_sessions", ["expires_at"])

    op.create_table(
        "auth_rate_limits",
        sa.Column("bucket", sa.String(length=64), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("bucket", name=op.f("pk_auth_rate_limits")),
    )
    op.create_index(op.f("ix_auth_rate_limits_window_start"), "auth_rate_limits", ["window_start"])

    op.create_table(
        "arena_progress",
        *_progress_columns(),
        sa.Column("puzzle_id", sa.Integer(), nullable=False),
        sa.Column("puzzle_version_id", sa.Integer(), nullable=False),
        sa.CheckConstraint("status IN ('in_progress', 'solved')", name=op.f("ck_arena_progress_status")),
        sa.CheckConstraint("revision >= 0 AND attempts >= 0 AND hints_used >= 0",
                           name=op.f("ck_arena_progress_counts_non_negative")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_arena_progress_user_id_users"),
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["puzzle_id"], ["puzzles.id"], name=op.f("fk_arena_progress_puzzle_id_puzzles"),
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["puzzle_version_id"], ["puzzle_versions.id"],
                                name=op.f("fk_arena_progress_puzzle_version_id_puzzle_versions"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_arena_progress")),
        sa.UniqueConstraint("user_id", "puzzle_version_id", name="uq_arena_progress_user_id_puzzle_version_id"),
    )
    op.create_index(op.f("ix_arena_progress_user_id"), "arena_progress", ["user_id"])
    op.create_index(op.f("ix_arena_progress_puzzle_id"), "arena_progress", ["puzzle_id"])

    op.create_table(
        "case_progress",
        *_progress_columns(),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("case_version_id", sa.Integer(), nullable=False),
        sa.CheckConstraint("status IN ('in_progress', 'solved')", name=op.f("ck_case_progress_status")),
        sa.CheckConstraint("revision >= 0 AND attempts >= 0 AND hints_used >= 0",
                           name=op.f("ck_case_progress_counts_non_negative")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_case_progress_user_id_users"),
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], name=op.f("fk_case_progress_case_id_cases"),
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["case_version_id"], ["case_versions.id"],
                                name=op.f("fk_case_progress_case_version_id_case_versions"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_progress")),
        sa.UniqueConstraint("user_id", "case_version_id", name="uq_case_progress_user_id_case_version_id"),
    )
    op.create_index(op.f("ix_case_progress_user_id"), "case_progress", ["user_id"])
    op.create_index(op.f("ix_case_progress_case_id"), "case_progress", ["case_id"])

    # Lab drafts: optional owner. Existing drafts keep their edit keys.
    op.add_column("lab_drafts", sa.Column("owner_id", sa.String(length=36), nullable=True))
    op.add_column("lab_drafts", sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(op.f("fk_lab_drafts_owner_id_users"), "lab_drafts", "users", ["owner_id"], ["id"],
                          ondelete="CASCADE")
    op.create_index(op.f("ix_lab_drafts_owner_id"), "lab_drafts", ["owner_id"])
    op.alter_column("lab_drafts", "token_hash", existing_type=sa.String(length=64), nullable=True)
    op.create_check_constraint(op.f("ck_lab_drafts_has_access_path"), "lab_drafts",
                               "owner_id IS NOT NULL OR token_hash IS NOT NULL")


def downgrade() -> None:
    # Owned drafts have no edit key, so they cannot survive without accounts.
    # Downgrading removes them rather than leaving drafts nobody can open.
    op.drop_constraint(op.f("ck_lab_drafts_has_access_path"), "lab_drafts", type_="check")
    op.execute("DELETE FROM lab_drafts WHERE token_hash IS NULL")
    op.alter_column("lab_drafts", "token_hash", existing_type=sa.String(length=64), nullable=False)
    op.drop_index(op.f("ix_lab_drafts_owner_id"), table_name="lab_drafts")
    op.drop_constraint(op.f("fk_lab_drafts_owner_id_users"), "lab_drafts", type_="foreignkey")
    op.drop_column("lab_drafts", "claimed_at")
    op.drop_column("lab_drafts", "owner_id")
    op.drop_table("case_progress")
    op.drop_table("arena_progress")
    op.drop_table("auth_rate_limits")
    op.drop_table("user_sessions")
    op.drop_table("users")

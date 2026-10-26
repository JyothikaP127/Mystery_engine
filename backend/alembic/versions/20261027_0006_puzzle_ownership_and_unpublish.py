"""Durable puzzle ownership and unpublishing

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-27

Adds to ``puzzles``:

* ``owner_id``: the account that first published the puzzle from a Lab draft.
  Ownership used to be inferred from drafts, so deleting the draft lost it.
  Built-in (seeded) puzzles have no owner. ``ON DELETE SET NULL``: deleting
  the account leaves the puzzle ownerless, never deletes it.
* ``unpublished_at``, ``unpublished_by_id``, ``unpublished_reason``: audit of
  the latest unpublish (by the owner, or by an operator with
  ``python -m app.moderation``).
* the ``unpublished`` status. An unpublished puzzle keeps its versions,
  attempts, and ``published_version``; public APIs no longer serve it.

Backfill: a puzzle gets the owner of the Lab drafts that published it, only
when exactly one account did. No row is deleted.

Downgrade turns ``unpublished`` puzzles into ``draft`` (still hidden, never
republished) and drops the new columns.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("puzzles", sa.Column("owner_id", sa.String(length=36), nullable=True))
    op.add_column("puzzles", sa.Column("unpublished_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("puzzles", sa.Column("unpublished_by_id", sa.String(length=36), nullable=True))
    op.add_column("puzzles", sa.Column("unpublished_reason", sa.String(length=300), nullable=True))
    op.create_foreign_key(op.f("fk_puzzles_owner_id_users"), "puzzles", "users", ["owner_id"], ["id"],
                          ondelete="SET NULL")
    op.create_foreign_key(op.f("fk_puzzles_unpublished_by_id_users"), "puzzles", "users", ["unpublished_by_id"],
                          ["id"], ondelete="SET NULL")
    op.create_index(op.f("ix_puzzles_owner_id"), "puzzles", ["owner_id"])

    op.drop_constraint(op.f("ck_puzzles_status"), "puzzles", type_="check")
    op.create_check_constraint(op.f("ck_puzzles_status"), "puzzles", "status IN ('draft', 'published', 'unpublished')")
    op.create_check_constraint(
        op.f("ck_puzzles_unpublished_is_arena_with_history"), "puzzles",
        "status <> 'unpublished' OR (kind = 'arena' AND published_version IS NOT NULL AND unpublished_at IS NOT NULL)",
    )

    op.execute("""
        UPDATE puzzles p SET owner_id = d.owner_id
        FROM (
            SELECT published_puzzle_id, min(owner_id) AS owner_id
            FROM lab_drafts
            WHERE published_puzzle_id IS NOT NULL AND owner_id IS NOT NULL
            GROUP BY published_puzzle_id
            HAVING count(DISTINCT owner_id) = 1
        ) d
        WHERE p.id = d.published_puzzle_id AND p.kind = 'arena'
    """)


def downgrade() -> None:
    op.drop_constraint(op.f("ck_puzzles_unpublished_is_arena_with_history"), "puzzles", type_="check")
    op.execute("UPDATE puzzles SET status = 'draft' WHERE status = 'unpublished'")
    op.drop_constraint(op.f("ck_puzzles_status"), "puzzles", type_="check")
    op.create_check_constraint(op.f("ck_puzzles_status"), "puzzles", "status IN ('draft', 'published')")
    op.drop_index(op.f("ix_puzzles_owner_id"), table_name="puzzles")
    op.drop_constraint(op.f("fk_puzzles_unpublished_by_id_users"), "puzzles", type_="foreignkey")
    op.drop_constraint(op.f("fk_puzzles_owner_id_users"), "puzzles", type_="foreignkey")
    op.drop_column("puzzles", "unpublished_reason")
    op.drop_column("puzzles", "unpublished_by_id")
    op.drop_column("puzzles", "unpublished_at")
    op.drop_column("puzzles", "owner_id")

"""add description column to eval_jobs (BTGAI-3419)

The Create Experiment UI has had an optional Description field for a while,
but ``POST /api/eval/run-routing`` never accepted or persisted it — there was
nowhere for it to go. Adds a single nullable ``description`` column to
``eval_jobs``, following the exact same pattern as this table's existing
``name``/``created_by`` columns (202609240000): purely additive, nullable
because no row before this migration ever had one, and per-run (not
per-dataset — that's ``studio_datasets``, a different table and a different
concept) since the ticket's own AC requires each run to carry its own
description independent of any other run against the same dataset.

Revision ID: 202609270000
Revises: 202609260000
Create Date: 2026-09-27
"""
from alembic import op


revision: str = "202609270000"
down_revision: str = "202609260000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS description TEXT")


def downgrade() -> None:
    op.execute("ALTER TABLE eval_jobs DROP COLUMN IF EXISTS description")

"""add source_docs to feedback

Persists the URIs of the source documents the agent cited to produce the
message being rated, so feedback can be correlated with the docs that backed
the answer.

Revision ID: 202607240000
Revises: 202607230000
Create Date: 2026-07-24
"""
from alembic import op


revision = "202607240000"
down_revision = "202607230000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE feedback "
        "ADD COLUMN IF NOT EXISTS source_docs TEXT[] NOT NULL DEFAULT '{}'"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE feedback DROP COLUMN IF EXISTS source_docs")

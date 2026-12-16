"""add priority to skill_category (drives LangSmith trace routing)

Adds ``skill_category.priority`` (sensitivity rank) and surfaces it as
``category_priority`` in the ``v_skill_router`` view so the agent's
TracingProjectRouter can pick a per-turn LangSmith project from the
max-priority admitted skill.

Revision ID: 202607010000
Revises: 202606190000
Create Date: 2026-07-01
"""
from alembic import op


revision = "202607010000"
down_revision = "202606190000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # priority: sensitivity rank. NULL = non-sensitive.
    op.execute(
        "ALTER TABLE skill_category ADD COLUMN IF NOT EXISTS priority INTEGER"
    )

    # Rebuild v_skill_router with category_priority appended.
    op.execute("DROP VIEW IF EXISTS v_skill_router")
    op.execute(
        """
        CREATE OR REPLACE VIEW v_skill_router AS
        SELECT
            s.skill_id,
            s.skill_name,
            s.skill_description,
            s.version,
            CASE
                WHEN s.collection_id IS NOT NULL AND EXISTS (
                    SELECT 1 FROM skill_tool_config stc
                    WHERE stc.skill_id = s.skill_id AND stc.deleted_at IS NULL
                ) THEN 'hybrid'
                WHEN s.collection_id IS NOT NULL THEN 'rag'
                ELSE 'action'
            END AS skill_type,
            sc.category_name,
            s.min_confidence,
            s.embedding,
            (SELECT COUNT(*) FROM skill_utterance su WHERE su.skill_id = s.skill_id) AS utterance_count,
            sc.priority AS category_priority
        FROM skill s
        LEFT JOIN skill_category sc ON sc.category_id = s.category_id AND sc.deleted_at IS NULL
        WHERE s.status = 'active'
          AND s.deleted_at IS NULL
        ORDER BY s.skill_name
        """
    )


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS v_skill_router")
    op.execute(
        """
        CREATE OR REPLACE VIEW v_skill_router AS
        SELECT
            s.skill_id,
            s.skill_name,
            s.skill_description,
            s.version,
            CASE
                WHEN s.collection_id IS NOT NULL AND EXISTS (
                    SELECT 1 FROM skill_tool_config stc
                    WHERE stc.skill_id = s.skill_id AND stc.deleted_at IS NULL
                ) THEN 'hybrid'
                WHEN s.collection_id IS NOT NULL THEN 'rag'
                ELSE 'action'
            END AS skill_type,
            sc.category_name,
            s.min_confidence,
            s.embedding,
            (SELECT COUNT(*) FROM skill_utterance su WHERE su.skill_id = s.skill_id) AS utterance_count
        FROM skill s
        LEFT JOIN skill_category sc ON sc.category_id = s.category_id AND sc.deleted_at IS NULL
        WHERE s.status = 'active'
          AND s.deleted_at IS NULL
        ORDER BY s.skill_name
        """
    )
    op.execute("ALTER TABLE skill_category DROP COLUMN IF EXISTS priority")

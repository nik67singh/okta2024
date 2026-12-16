"""add utterance_type to skill_utterance (topic-to-topic routing)

Adds ``skill_utterance.utterance_type`` — an enum distinguishing manually
authored / synthetic phrasings (``'utterance'``) from LLM-extracted high-level
topics (``'topic'``). Both live in the same table and share the single HNSW
embedding index; the router filters by type so topic-to-topic matching stays
symmetric. A ``(utterance_type, skill_id)`` btree lets the search CTE prune by
type before the vector scan.

Purely additive: existing rows default to ``'utterance'``. No embedding or
dimension change — vectors stay ``vector(384)`` (all-MiniLM-L6-v2).

Revision ID: 202607100000
Revises: 202607010000
Create Date: 2026-07-10
"""
from alembic import op


revision = "202607100000"
down_revision = "202607010000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enum guarded with DO block — CREATE TYPE has no IF NOT EXISTS.
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'utterance_type_enum') THEN
                CREATE TYPE utterance_type_enum AS ENUM ('utterance', 'topic');
            END IF;
        END$$;
        """
    )
    op.execute(
        "ALTER TABLE skill_utterance "
        "ADD COLUMN IF NOT EXISTS utterance_type utterance_type_enum "
        "NOT NULL DEFAULT 'utterance'"
    )
    # Prunes by type before the vector scan (topic vs utterance searches).
    op.execute(
        "CREATE INDEX IF NOT EXISTS utterance_type_skill_idx "
        "ON skill_utterance (utterance_type, skill_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS utterance_type_skill_idx")
    op.execute("ALTER TABLE skill_utterance DROP COLUMN IF EXISTS utterance_type")
    op.execute("DROP TYPE IF EXISTS utterance_type_enum")

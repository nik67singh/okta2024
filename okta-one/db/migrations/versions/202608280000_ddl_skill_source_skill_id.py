"""add source_skill_id to skill (Clone feature for Expert Agents)

Adds ``skill.source_skill_id`` — a nullable self-referential FK recording which
skill a clone was created from. Set once, at clone time, by
``POST /api/skills/{skill_id}/clone``; NULL for every skill that was authored
directly rather than cloned.

Named ``source_skill_id`` rather than ``parent_id`` deliberately: this is a
"cloned from" provenance pointer, not a version chain. There is no
``internal_id``/``version`` grouping the way ``data_collection_configs`` has —
a clone is an independent skill with its own lifecycle from creation onward,
and editing either side does not fork a new row.

Beyond provenance display, the column is load bearing for collision detection:
``check_skill_collisions`` resolves a skill's clone family (its source, and any
clones pointing at it) and excludes the whole family from utterance/description
similarity matches. Without that, a fresh clone — whose utterances are
byte-identical to its source's by construction — would trip a save-blocking
self-collision against its own source in both directions.

No ``ON DELETE`` action: dropping a source must not cascade into its clones,
which are independently owned drafts by then. Deletion in this schema is soft
(``deleted_at``) regardless, so the hard-delete path this would govern is not
one the application takes.

Partial index (``WHERE source_skill_id IS NOT NULL``) because the substantial
majority of rows are expected to stay NULL — only clones populate it. It serves
the reverse lookup ("which skills were cloned from this one") that the
collision-exclusion set and any future "view clones" affordance both need.

Purely additive and nullable: existing rows and any API build that predates
this column are unaffected.

Revision ID: 202608280000
Revises: 202608070002
Create Date: 2026-08-28
"""
from alembic import op


revision = "202608280000"
down_revision = "202608070002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE skill ADD COLUMN IF NOT EXISTS source_skill_id UUID "
        "REFERENCES skill(skill_id)"
    )
    # Reverse lookup: clones of a given source. Partial — only clones are
    # non-NULL, so the index stays proportional to clone count, not table size.
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_skill_source_skill_id "
        "ON skill (source_skill_id) WHERE source_skill_id IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_skill_source_skill_id")
    op.execute("ALTER TABLE skill DROP COLUMN IF EXISTS source_skill_id")

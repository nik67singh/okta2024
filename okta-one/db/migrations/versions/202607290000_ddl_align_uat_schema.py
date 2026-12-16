"""align agent_tools + skill with the live UAT schema (pre-seed reconciliation)

The Alembic DDL chain (202606020000 …) drifted from the live UAT schema: a few
columns that exist in UAT were never added to the migration chain, so a fresh
PROD DB built from Alembic is missing them. This revision closes that gap so the
UAT → PROD data seed (202607290001) can load every source column without loss.

Added to match UAT (confirm exact types against the source schema before applying):
  agent_tools.status        TEXT  (values observed: 'active')
  agent_tools.hitl_rules    JSONB (per-tool HITL gating rules; drives hitl_gate)
  agent_tools.auth_method   CHECK widened to allow 'okta_workload'
  skill.allow_ask_user      BOOLEAN
  skill.collection_source   TEXT  (values observed: 'UDP' / NULL)

Purely additive + idempotent (ADD COLUMN IF NOT EXISTS, guarded CHECK swap), so it
is safe to replay in local/CI. Runs after table creation, before the data seed.

Revision ID: 202607290000
Revises: 202607100000
Create Date: 2026-07-29
"""
from alembic import op


revision = "202607290000"
down_revision = "202607100000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── agent_tools ───────────────────────────────────────────────
    # status: mirrors the TEXT status columns elsewhere (documentcollections,
    # kendradatasources). NOT NULL DEFAULT 'active' — existing rows (none on a
    # fresh PROD) and any row the seed omits status for fall back to 'active'.
    op.execute(
        "ALTER TABLE agent_tools "
        "ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active'"
    )
    # hitl_rules: per-tool human-in-the-loop rules consumed by hitl_gate.
    op.execute(
        "ALTER TABLE agent_tools "
        "ADD COLUMN IF NOT EXISTS hitl_rules JSONB NOT NULL DEFAULT '[]'::jsonb"
    )
    # Widen the auth_method CHECK to include 'okta_workload' (UAT allows it).
    op.execute(
        "ALTER TABLE agent_tools DROP CONSTRAINT IF EXISTS agent_tools_auth_method_check"
    )
    op.execute(
        """
        ALTER TABLE agent_tools ADD CONSTRAINT agent_tools_auth_method_check
            CHECK (auth_method = ANY (ARRAY['none', 'm2m_auth0', 'okta_bearer', 'okta_workload', 'api_key']))
        """
    )

    # ── skill ─────────────────────────────────────────────────────
    op.execute(
        "ALTER TABLE skill ADD COLUMN IF NOT EXISTS allow_ask_user BOOLEAN NOT NULL DEFAULT TRUE"
    )
    op.execute(
        "ALTER TABLE skill ADD COLUMN IF NOT EXISTS collection_source TEXT"
    )


def downgrade() -> None:
    # skill first, then agent_tools; restore the narrower auth_method CHECK.
    op.execute("ALTER TABLE skill DROP COLUMN IF EXISTS collection_source")
    op.execute("ALTER TABLE skill DROP COLUMN IF EXISTS allow_ask_user")

    op.execute(
        "ALTER TABLE agent_tools DROP CONSTRAINT IF EXISTS agent_tools_auth_method_check"
    )
    op.execute(
        """
        ALTER TABLE agent_tools ADD CONSTRAINT agent_tools_auth_method_check
            CHECK (auth_method = ANY (ARRAY['none', 'm2m_auth0', 'okta_bearer', 'api_key']))
        """
    )
    op.execute("ALTER TABLE agent_tools DROP COLUMN IF EXISTS hitl_rules")
    op.execute("ALTER TABLE agent_tools DROP COLUMN IF EXISTS status")

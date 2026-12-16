"""add the append-only skill_audit_log table (BTGAI-3870)

One row per change the Studio API makes to a skill. ``changes`` holds only what changed, as
``{"<field>": {"from": <old>, "to": <new>}}``; the shape varies by action, hence JSONB. A
prompt edit is recorded as ``{"system_prompt": {"changed": true}}`` with no prompt text,
because LangSmith owns the prompt content and its history.

``request_id`` ties a row to the matching structlog ``audit`` event already shipped to Splunk.
That log line is unchanged; this table is the queryable copy behind the admin Audit log tab.

Append-only: a BEFORE UPDATE OR DELETE row trigger raises, so a row cannot be edited or removed
by the app's DB user. A retention purge must drop the trigger in its own deliberate migration.

Revision ID: 202610290000
Revises: 202610280000
Create Date: 2026-10-29
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202610290000"
down_revision: Union[str, None] = "202610280000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS skill_audit_log (
            audit_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            skill_id UUID NOT NULL REFERENCES skill(skill_id),
            action VARCHAR(50) NOT NULL,
            changed_by TEXT NOT NULL,
            changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            changes JSONB NOT NULL DEFAULT '{}'::jsonb,
            request_id TEXT
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_skill_audit_log_skill_changed_at "
        "ON skill_audit_log (skill_id, changed_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_skill_audit_log_changed_by_changed_at "
        "ON skill_audit_log (lower(changed_by), changed_at DESC)"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION skill_audit_log_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'skill_audit_log is append-only';
        END
        $$ LANGUAGE plpgsql
        """
    )
    op.execute("DROP TRIGGER IF EXISTS skill_audit_log_no_modify ON skill_audit_log")
    op.execute(
        """
        CREATE TRIGGER skill_audit_log_no_modify
        BEFORE UPDATE OR DELETE ON skill_audit_log
        FOR EACH ROW EXECUTE FUNCTION skill_audit_log_append_only()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS skill_audit_log_no_modify ON skill_audit_log")
    op.execute("DROP FUNCTION IF EXISTS skill_audit_log_append_only()")
    op.execute("DROP INDEX IF EXISTS idx_skill_audit_log_changed_by_changed_at")
    op.execute("DROP INDEX IF EXISTS idx_skill_audit_log_skill_changed_at")
    op.execute("DROP TABLE IF EXISTS skill_audit_log")

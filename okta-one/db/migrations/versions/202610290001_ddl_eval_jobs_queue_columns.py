"""Add the lease, progress and S3 columns the queue-based eval pipeline needs (BTGAI-3366).

An eval run used to live only in one pod's memory: when that pod was replaced the ``eval_jobs`` row
stayed ``running`` for good. These columns let a run say who is working on it and until when
(``claimed_by``, ``lease_expires_at``), how far it got (``progress_done``, ``last_progress_at``), and
where its answers and compacted results are in S3 (``answers_prefix``, ``results_key``). A sweeper
uses the lease to find runs whose pod is gone. ``bff_session_enc`` holds the caller's session cookie
encrypted, for runs that wait in a queue; it is wiped when the answer phase ends.

``status`` is a plain TEXT column with no CHECK constraint, so ``queued`` and ``cancelling`` need no
DDL. Purely additive: every statement is ``IF NOT EXISTS`` and no existing column changes.

Revision ID: 202610290001
Revises: 202610290000
Create Date: 2026-10-27
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202610290001"
down_revision: Union[str, None] = "202610290000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS claimed_by TEXT")
    op.execute("ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS lease_expires_at TIMESTAMPTZ")
    op.execute("ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS attempt INTEGER NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS answers_prefix TEXT")
    op.execute("ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS results_key TEXT")
    op.execute("ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS bff_session_enc BYTEA")
    op.execute("ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS progress_done INTEGER NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS last_progress_at TIMESTAMPTZ")

    # The sweeper looks only at live runs; the per-user "one active run per dataset" check filters
    # on the same statuses. Partial, so finished runs (the vast majority) are not indexed.
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_eval_jobs_active "
        "ON eval_jobs (created_by, dataset_id) "
        "WHERE status IN ('queued', 'running', 'cancelling')"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_eval_jobs_active")
    for column in (
        "last_progress_at",
        "progress_done",
        "bff_session_enc",
        "results_key",
        "answers_prefix",
        "attempt",
        "lease_expires_at",
        "claimed_by",
    ):
        op.execute(f"ALTER TABLE eval_jobs DROP COLUMN IF EXISTS {column}")

"""add studio_datasets table and eval_jobs rerun/lock columns (BTGAI-3313)

Adds a first-party ``studio_datasets`` table — until now, Golden Datasets have
lived entirely in LangSmith with no local row at all, so Studio has had no
way to answer "who uploaded this" or "is a run active on it" without either
an N-call LangSmith fan-out or nothing (``eval_list_datasets`` hardcodes
``session_count: None`` today for exactly this reason). ``dataset_id`` is
``TEXT``, unconstrained, matching ``eval_jobs.dataset_id``'s existing type —
there is no real FK to reach for, since the dataset itself lives outside this
Postgres instance in LangSmith.

Named ``studio_datasets`` rather than the plainer ``datasets`` deliberately:
a same-named table already exists in this cluster's ``agent`` database
(created outside this migration chain, in a different logical DB Studio
cannot reach across due to an SRE-enforced cross-DB access boundary) —
picking a distinct, Studio-prefixed name avoids ever colliding with it or
being mistaken for it, matching the ``studio_user``/``studio_role_assignment``
naming precedent already established for Studio-owned tables in this schema.

``locked_by_eval_id`` is the per-dataset run lock (BTGAI-3313's resolved
"block new experiments while one is active" requirement, scoped per-dataset
rather than globally): NULL means idle, a live ``eval_jobs.eval_id`` means a
run currently owns this dataset. It is an FK into ``eval_jobs`` rather than a
plain UUID so an app-level accident (locking with a made-up ID) is caught by
Postgres, not silently stored.

Also adds three columns to the existing ``eval_jobs`` table:

* ``name`` — the human-readable experiment name. Today it is generated
  (``routing-eval-{skills}-{timestamp}``) and pushed only to LangSmith as the
  session name; there is no way to read it back from the local row without a
  LangSmith round trip. Nullable: existing rows never had one.
* ``created_by`` — who started the run. Today this exists only in the audit
  log (``eval_job.run``'s ``actor`` field), not as a queryable column on the
  row itself. Nullable for the same reason as ``name``.
* ``rerun_of`` — explicit rerun lineage, self-referential FK into
  ``eval_jobs``. BTGAI-3313 resolved "what defines the same experiment across
  a rerun" as an explicit chain (rerun_of), not an implicit match on
  dataset+agents+eval_type — two independently-created runs with identical
  config must stay distinguishable from a real rerun. NULL for every
  originally-run experiment; only reruns populate it.

Deliberately NOT included in this migration: converting ``eval_jobs.status``
from ``TEXT`` to a real Postgres ENUM. That is a live-table column-type
change, a materially bigger-blast-radius operation than the purely additive
columns/table here, and is being deferred as its own follow-up rather than
bundled into this one.

Purely additive except for the two new FKs' constraint checks: existing
``eval_jobs`` rows and any API build that predates these columns are
unaffected. No existing column is renamed, retyped, or dropped.

**Bootstraps ``eval_jobs`` itself, idempotently, before referencing it.**
``eval_jobs`` has never been created by this migration chain — it has only
ever existed because the Studio API's own startup hook
(``Studio/apps/api/main.py``) runs ``Base.metadata.create_all`` for it on
process boot. The platform's migration job runs ``alembic upgrade head``
*before* that API process ever starts (see ``cicd/ci.yaml``'s ``migrations``
step), so on a genuinely fresh database this revision's own
``REFERENCES eval_jobs(eval_id)`` FKs would fail — the table the FK points at
doesn't exist yet. ``CREATE TABLE IF NOT EXISTS eval_jobs (...)`` below is a
no-op everywhere ``eval_jobs`` already exists (every environment today) and
closes the gap for a fresh one going forward, using exactly the column set
``Studio/apps/api/database.py``'s ``EvalJob`` model already declares
(including ``eval_type``/``avg_relevance``/``avg_specificity``/
``avg_format_compliance``, which historically landed via the ad-hoc,
non-pipeline ``Studio/scripts/run_migration.py`` rather than a real
migration — folded in here so this revision is the one place a fresh
database gets the complete, current shape).

Revision ID: 202609240000
Revises: 202609110002
Create Date: 2026-09-24
"""
from alembic import op


revision: str = "202609240000"
down_revision: str = "202609110002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Bootstrap eval_jobs itself — see the module docstring. No-op wherever it already
    # exists (every environment today, via the API's startup create_all).
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS eval_jobs (
            eval_id UUID PRIMARY KEY,
            status TEXT NOT NULL DEFAULT 'running',
            skill_ids JSONB NOT NULL DEFAULT '[]',
            skill_names JSONB NOT NULL DEFAULT '[]',
            dataset_id TEXT NOT NULL DEFAULT '',
            total INTEGER NOT NULL DEFAULT 0,
            completed INTEGER NOT NULL DEFAULT 0,
            correct INTEGER NOT NULL DEFAULT 0,
            accuracy_pct DOUBLE PRECISION NOT NULL DEFAULT 0.0,
            eval_type TEXT NOT NULL DEFAULT 'routing_quality',
            avg_correctness DOUBLE PRECISION,
            avg_hallucination DOUBLE PRECISION,
            avg_relevance DOUBLE PRECISION,
            avg_specificity DOUBLE PRECISION,
            avg_format_compliance DOUBLE PRECISION,
            results JSONB NOT NULL DEFAULT '[]',
            experiment_id TEXT,
            error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS studio_datasets (
            dataset_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            uploaded_by TEXT NOT NULL,
            uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            locked_by_eval_id UUID REFERENCES eval_jobs(eval_id)
        )
        """
    )
    # The list page's per-dataset "is a run active" check (and the lock's own
    # acquire/release statements) filter on this column directly.
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_studio_datasets_locked_by_eval_id "
        "ON studio_datasets (locked_by_eval_id) WHERE locked_by_eval_id IS NOT NULL"
    )

    op.execute("ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS name TEXT")
    op.execute("ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS created_by TEXT")
    op.execute(
        "ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS rerun_of UUID "
        "REFERENCES eval_jobs(eval_id)"
    )
    # Reverse lookup (a job's reruns) and the delta computation's ancestor walk
    # both filter on this — partial because most rows stay NULL (only reruns
    # populate it), same reasoning as idx_skill_source_skill_id.
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_eval_jobs_rerun_of "
        "ON eval_jobs (rerun_of) WHERE rerun_of IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_eval_jobs_rerun_of")
    op.execute("ALTER TABLE eval_jobs DROP COLUMN IF EXISTS rerun_of")
    op.execute("ALTER TABLE eval_jobs DROP COLUMN IF EXISTS created_by")
    op.execute("ALTER TABLE eval_jobs DROP COLUMN IF EXISTS name")
    op.execute("DROP INDEX IF EXISTS idx_studio_datasets_locked_by_eval_id")
    op.execute("DROP TABLE IF EXISTS studio_datasets")

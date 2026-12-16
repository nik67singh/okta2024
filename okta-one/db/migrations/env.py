"""Alembic env — reads DATABASE_URL from environment variable.

In K8s the migration Job pod gets DATABASE_URL via the platform's
migration-job chart (bt-devprod-ai-platform-internal/k8s/charts/migration-job/):

  1. An IAM init container (`rds-auth-token`, runs first) calls
     `rds:GenerateDbAuthToken` for the user/host/db resolved by the
     appset-plugin from products.yaml + this product's cicd/ci.yaml
     `database:` field. It writes a complete postgresql:// URI (with the
     fresh IAM token as the password) to a shared emptyDir volume at
     /migration-env/database-uri.
  2. The alembic container (this script's runtime) reads that file and
     exports its contents as DATABASE_URL before invoking
     `alembic [--name <section>] upgrade head`.

No static SM credentials. The `okta-one-agent-sa` ServiceAccount the Job
runs under has a Pod Identity Association that grants `rds-db:connect`
on the RDS user names this Job can target (currently `agent` and
`middleware` — see SRE ask
bt-devprod-ai-platform-internal/docs/sre-asks/okta-one-middleware-db-iam-auth.md).

Multi-section alembic.ini means a single env.py serves both the agent DB
and the middleware DB — `config.config_ini_section` (set by `--name`)
selects which section's `version_locations` we read; DATABASE_URL is
already pinned to the right user/host/db by the chart's init container.
"""
import os
from alembic import context
from sqlalchemy import engine_from_config, pool

config = context.config
target_metadata = None  # no SQLAlchemy models — all migrations use raw SQL


def _normalize_db_url(url: str) -> str:
    """Force the psycopg 3 dialect on URLs that omit a driver.

    The platform migration chart writes ``postgresql://``. SQLAlchemy 2.1
    maps that form to psycopg 3, but the mapping is a default, not a
    contract. Naming the dialect keeps the image on the driver it installs
    (``psycopg[binary]``) if a later SQLAlchemy changes the default again.
    URLs that already name a driver (local ``postgresql+psycopg://``) pass
    through unchanged.
    """
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    return url


def _db_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL env var is not set. "
            "In K8s the migration-job ExternalSecret injects it from SM."
        )
    return _normalize_db_url(url)


def run_migrations_offline() -> None:
    context.configure(
        url=_db_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    cfg = config.get_section(config.config_ini_section) or {}
    cfg["sqlalchemy.url"] = _db_url()
    connectable = engine_from_config(cfg, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

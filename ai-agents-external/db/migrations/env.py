import os
import boto3
from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Import application models here once they exist, e.g.:
#   from api.src.models import Base
#   target_metadata = Base.metadata
#
# Do NOT define migrations for LangGraph's internal tables (threads, checkpoints,
# runs, etc.) — those are managed by the LangGraph SDK.
target_metadata = None


def get_url() -> str:
    """
    Build the SQLAlchemy connection URL.

    Local dev:  set DATABASE_URL=postgresql+psycopg://user:pass@host/dbname
    Cloud (CI): set DB_HOST, DB_USER, DB_NAME (and optionally DB_PORT, AWS_REGION)
                and let boto3 generate an RDS IAM auth token.
    """
    url = os.environ.get("DATABASE_URL")
    if url:
        return url

    host = os.environ["DB_HOST"]
    port = os.environ.get("DB_PORT", "5432")
    user = os.environ["DB_USER"]
    dbname = os.environ["DB_NAME"]
    region = os.environ.get("AWS_REGION", "us-west-2")

    token = boto3.client("rds", region_name=region).generate_db_auth_token(
        DBHostname=host, Port=int(port), DBUsername=user
    )
    # URL-encode the token (it contains characters that must be escaped)
    from urllib.parse import quote_plus
    return (
        f"postgresql+psycopg://{user}:{quote_plus(token)}"
        f"@{host}:{port}/{dbname}?sslmode=require"
    )


def run_migrations_offline() -> None:
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    cfg = config.get_section(config.config_ini_section, {})
    cfg["sqlalchemy.url"] = get_url()
    connectable = engine_from_config(
        cfg,
        prefix="sqlalchemy.",
        # NullPool: no connection reuse — important for RDS IAM tokens (15 min TTL)
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

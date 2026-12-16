# Database Migrations

Managed with [Alembic](https://alembic.sqlalchemy.org/) against the `langgraph_config` PostgreSQL database.

## Scope

These migrations manage **application-level tables only**.

LangGraph manages its own schema (`threads`, `checkpoints`, `runs`, etc.) via the LangGraph SDK — do not create Alembic migrations for those tables.

## Naming Convention

Files are named `YYYYMMDDNNNN_type_description.py`:
- `YYYYMMDDNNNN` — revision ID: date + 4-digit daily sequence (`0000`, `0001`, …), set by `--rev-id` in the Makefile
- `type` — `ddl` (schema change) or `dml` (data change)
- `description` — short snake_case description

Example: `202602230000_ddl_add_users_table.py`

## Creating Migrations

```bash
cd db/
make new-ddl msg="add_users_table"     # schema change
make new-dml msg="seed_feature_flags"  # data change
```

## Running Locally

```bash
cd db/
make local-upgrade   # connects to postgresql://localhost:5432/langgraph_config
```

## Running in Cloud (RDS IAM auth)

```bash
export DB_HOST=<rds-endpoint>
export DB_USER=langgraph_config
export DB_NAME=langgraph_config
export AWS_REGION=us-west-2
cd db/ && make upgrade
```

## CI/CD

Migrations run automatically in the Argo Workflows pipeline (`db-migrate` step) after `tofu apply` on every push to `main`, `v*.*.*-rc*`, or `v*.*.*` tags. Migrations are idempotent — `alembic upgrade head` is a no-op if already at head.

## Upgrade / Downgrade Strategy

Every migration file has an `upgrade()` and a `downgrade()` function — this is Alembic's built-in strategy for reversible migrations.

The generated template enforces the distinction automatically based on the `ddl_` / `dml_` prefix:

| Type | `upgrade()` | `downgrade()` |
|------|-------------|---------------|
| **DDL** (`make new-ddl`) | implement schema change | **required** — template raises `NotImplementedError` until implemented |
| **DML** (`make new-dml`) | implement data change | `pass` by default — implement if reversal is meaningful |

```bash
make downgrade        # alembic downgrade -1  (one step back)
make local-downgrade  # same, against local DB
```

To downgrade to a specific revision:
```bash
alembic downgrade <revision-id>
alembic downgrade base   # all the way back
```

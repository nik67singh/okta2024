.PHONY: upgrade downgrade history current heads new-ddl new-dml local-upgrade local-downgrade \
        upgrade-middleware downgrade-middleware history-middleware current-middleware \
        heads-middleware new-ddl-middleware new-dml-middleware local-upgrade-middleware \
        local-downgrade-middleware

DATE    := $(shell date +%Y%m%d)
# Auto-increment per chain: count existing migrations for today in the
# corresponding versions folder → zero-padded 4-digit sequence.
SEQ     := $(shell ls migrations/versions/$(DATE)*.py 2>/dev/null | wc -l | tr -d ' ' | xargs printf '%04d')
SEQ_MW  := $(shell ls migrations/middleware/$(DATE)*.py 2>/dev/null | wc -l | tr -d ' ' | xargs printf '%04d')

# Local-dev URLs — match api/docker-compose.yml (one postgres container,
# two logical DBs for parity with prod's single Aurora cluster).
LOCAL_AGENT_DB_URL      := postgresql+psycopg://agent:localpass@localhost:5433/agent
LOCAL_MIDDLEWARE_DB_URL := postgresql+psycopg://middleware:localpass@localhost:5433/middleware

# ─── agent chain (agent: skills, agent_tools, …) ────────────────────────────
# Peer of the middleware chain — explicit `--name agent` (there is no
# unnamed default [alembic] section; agent and middleware are symmetric).

# Run all pending agent migrations (uses RDS IAM auth via DATABASE_URL injected by platform)
upgrade:
	alembic --name agent upgrade head

# Rollback one agent migration
downgrade:
	alembic --name agent downgrade -1

# Show agent migration history
history:
	alembic --name agent history --verbose

# Show current agent revision (requires DB connection)
current:
	alembic --name agent current

# Validate agent migration chain — no DB connection needed
heads:
	alembic --name agent heads --verbose

# Create a new DDL migration (schema change): make new-ddl msg="add_users_table"
# Generated downgrade() raises NotImplementedError — you must implement it.
new-ddl:
	@if [ -z "$(msg)" ]; then echo "Usage: make new-ddl msg=<description>"; exit 1; fi
	alembic --name agent revision --rev-id="$(DATE)$(SEQ)" -m "ddl_$(msg)"

# Create a new DML migration (data change): make new-dml msg="seed_feature_flags"
# Generated downgrade() is a no-op pass — implement it if reversal is meaningful.
new-dml:
	@if [ -z "$(msg)" ]; then echo "Usage: make new-dml msg=<description>"; exit 1; fi
	alembic --name agent revision --rev-id="$(DATE)$(SEQ)" -m "dml_$(msg)"

# Local development: plain postgres URL (requires local DB or docker-compose)
local-upgrade:
	DATABASE_URL=$(LOCAL_AGENT_DB_URL) alembic --name agent upgrade head

local-downgrade:
	DATABASE_URL=$(LOCAL_AGENT_DB_URL) alembic --name agent downgrade -1

# ─── Middleware chain (api/middleware-owned tables: feedback, …) ────────────

upgrade-middleware:
	alembic --name middleware upgrade head

downgrade-middleware:
	alembic --name middleware downgrade -1

history-middleware:
	alembic --name middleware history --verbose

current-middleware:
	alembic --name middleware current

heads-middleware:
	alembic --name middleware heads --verbose

new-ddl-middleware:
	@if [ -z "$(msg)" ]; then echo "Usage: make new-ddl-middleware msg=<description>"; exit 1; fi
	alembic --name middleware revision --rev-id="$(DATE)$(SEQ_MW)" -m "ddl_$(msg)"

new-dml-middleware:
	@if [ -z "$(msg)" ]; then echo "Usage: make new-dml-middleware msg=<description>"; exit 1; fi
	alembic --name middleware revision --rev-id="$(DATE)$(SEQ_MW)" -m "dml_$(msg)"

local-upgrade-middleware:
	DATABASE_URL=$(LOCAL_MIDDLEWARE_DB_URL) alembic --name middleware upgrade head

local-downgrade-middleware:
	DATABASE_URL=$(LOCAL_MIDDLEWARE_DB_URL) alembic --name middleware downgrade -1

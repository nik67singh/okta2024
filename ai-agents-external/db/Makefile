.PHONY: upgrade downgrade history current heads new-ddl new-dml local-upgrade local-downgrade

DATE    := $(shell date +%Y%m%d)
# Auto-increment: count existing migrations for today → zero-padded 4-digit sequence
SEQ     := $(shell ls migrations/versions/$(DATE)*.py 2>/dev/null | wc -l | tr -d ' ' | xargs printf '%04d')

# Run all pending migrations (uses DB_HOST / DB_USER / DB_NAME + RDS IAM auth, or DATABASE_URL)
upgrade:
	alembic upgrade head

# Rollback one migration
downgrade:
	alembic downgrade -1

# Show migration history
history:
	alembic history --verbose

# Show current revision (requires DB connection)
current:
	alembic current

# Validate migration chain — no DB connection needed
heads:
	alembic heads --verbose

# Create a new DDL migration (schema change): make new-ddl msg="add_users_table"
# Generated downgrade() raises NotImplementedError — you must implement it.
new-ddl:
	@if [ -z "$(msg)" ]; then echo "Usage: make new-ddl msg=<description>"; exit 1; fi
	alembic revision --rev-id="$(DATE)$(SEQ)" -m "ddl_$(msg)"

# Create a new DML migration (data change): make new-dml msg="seed_feature_flags"
# Generated downgrade() is a no-op pass — implement it if reversal is meaningful.
new-dml:
	@if [ -z "$(msg)" ]; then echo "Usage: make new-dml msg=<description>"; exit 1; fi
	alembic revision --rev-id="$(DATE)$(SEQ)" -m "dml_$(msg)"

# Local development: plain postgres URL (requires local DB or docker-compose)
local-upgrade:
	DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/langgraph_config alembic upgrade head

local-downgrade:
	DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/langgraph_config alembic downgrade -1

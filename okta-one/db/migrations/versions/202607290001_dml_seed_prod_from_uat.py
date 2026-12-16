"""dml_seed skill/agent data from the committed SQL dump

Executes the SQL dump at versions/data/202607290001_prod_seed.sql, which contains
idempotent statements of the form:

    INSERT INTO public.<table> (cols)
    SELECT <values>
    WHERE NOT EXISTS (SELECT 1 FROM public.<table> WHERE <pk> = <value>);

Each statement runs in its own SAVEPOINT. A statement that errors is LOGGED and
SKIPPED, and the load continues — this is intentional: skill_tool_config /
skill_utterance rows that reference a skill (or tool) which isn't part of the active
skill set will hit a foreign-key violation and are skipped. The WHERE NOT EXISTS
guard makes rows already present a no-op, so the seed is safe to re-run in dev / uat /
prod.

Notes
-----
* The dump already contains PROD tool_server_urls and NULL / omitted embeddings, so no
  URL remap or embedding handling happens here.
* Only the tables present in the dump are loaded. kendraindex / kendradatasources are
  intentionally NOT migrated.
* Runs after the reconciliation DDL (202607290000), which adds the columns the dump
  writes (agent_tools.status/hitl_rules, skill.allow_ask_user/collection_source).
* Skippable: set OKTA_ONE_SKIP_DATA_SEED=1 to apply schema only (the db/Makefile local
  targets set this by default). Also auto-skips if the dump file is absent.
* Statements are split on blank lines (the dump never puts a blank line inside a
  statement); do NOT split on ';' — some skill_description values contain semicolons.

Revision ID: 202607290001
Revises: 202607290000
Create Date: 2026-07-29
"""
import logging
import os
import re
from pathlib import Path
from typing import Iterator, Sequence, Union

from alembic import op
from sqlalchemy.exc import SQLAlchemyError

# revision identifiers, used by Alembic.
revision: str = "202607290001"
down_revision: Union[str, None] = "202607290000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.data_seed")

_DATA_DIR = Path(__file__).resolve().parent / "data"
_DUMP = _DATA_DIR / "202607290001_prod_seed.sql"

# Cap on how many individual skips we log in full before summarizing the rest, so a
# large number of orphaned child rows doesn't flood the migration output.
_MAX_SKIP_LOGS = 25


def _truthy(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _statements(sql_text: str) -> Iterator[str]:
    """Yield individual SQL statements from the dump.

    Statements are separated by blank lines; comment-only / section-header blocks are
    dropped. Splitting on blank lines (not on ';') is deliberate — some values contain
    semicolons, but no statement contains an internal blank line.
    """
    normalized = sql_text.replace("\r\n", "\n")
    for block in re.split(r"\n\s*\n", normalized):
        stmt = block.strip()
        if stmt and "insert" in stmt.lower():
            yield stmt


# Each dump statement guards itself with
#   WHERE NOT EXISTS (SELECT 1 FROM <table> WHERE <pk-predicate>)
# which is exactly the row's identity — reuse it verbatim to build the inverse DELETE.
_ROW_IDENTITY = re.compile(
    r"NOT\s+EXISTS\s*\(\s*SELECT\s+1\s+FROM\s+([\w.]+)\s+WHERE\s+(.+?)\)\s*;?\s*$",
    re.IGNORECASE | re.DOTALL,
)


def _delete_for(stmt: str) -> str | None:
    """Derive the reversing DELETE for an insert statement, or None if it can't."""
    m = _ROW_IDENTITY.search(stmt)
    if not m:
        return None
    table, predicate = m.group(1), m.group(2).strip()
    return f"DELETE FROM {table} WHERE {predicate}"


def upgrade() -> None:
    if _truthy(os.environ.get("OKTA_ONE_SKIP_DATA_SEED", "")):
        log.info("OKTA_ONE_SKIP_DATA_SEED set — skipping data seed (schema already applied).")
        return
    if not _DUMP.exists():
        log.warning("no seed dump at %s — skipping data seed.", _DUMP)
        return

    conn = op.get_bind()
    applied = skipped = 0
    for stmt in _statements(_DUMP.read_text(encoding="utf-8")):
        nested = conn.begin_nested()  # SAVEPOINT
        try:
            conn.exec_driver_sql(stmt)  # raw execute: no bind-param / '%' processing
            nested.commit()
            applied += 1
        except SQLAlchemyError as e:
            nested.rollback()
            skipped += 1
            if skipped <= _MAX_SKIP_LOGS:
                orig = str(getattr(e, "orig", e)).splitlines()[0]
                log.warning("skipped statement — %s | %s", orig, stmt.splitlines()[0][:140])
            elif skipped == _MAX_SKIP_LOGS + 1:
                log.warning("… further skipped statements suppressed (see final summary).")

    log.info("data seed complete — executed=%d, skipped=%d", applied, skipped)


def downgrade() -> None:
    """Reverse the seed: delete exactly the rows the dump inserted.

    Each insert's own WHERE NOT EXISTS predicate identifies its row, so the inverse is
    a DELETE with that same predicate. Statements are applied in REVERSE order (the
    dump is ordered parents-first, so reverse = children-first) to satisfy FKs. Each
    DELETE runs in its own SAVEPOINT; anything that can't be removed is logged and
    skipped. (A row that pre-existed the seed and shared a PK would also be removed —
    inherent to reversing a data seed.)
    """
    if _truthy(os.environ.get("OKTA_ONE_SKIP_DATA_SEED", "")):
        log.info("OKTA_ONE_SKIP_DATA_SEED set — skipping data-seed downgrade.")
        return
    if not _DUMP.exists():
        log.warning("no seed dump at %s — cannot reverse seed; nothing to do.", _DUMP)
        return

    conn = op.get_bind()
    deleted = skipped = 0
    for stmt in reversed(list(_statements(_DUMP.read_text(encoding="utf-8")))):
        delete_sql = _delete_for(stmt)
        if delete_sql is None:
            skipped += 1
            log.warning("could not derive DELETE for: %s", stmt.splitlines()[0][:140])
            continue
        nested = conn.begin_nested()  # SAVEPOINT
        try:
            result = conn.exec_driver_sql(delete_sql)
            nested.commit()
            deleted += result.rowcount or 0
        except SQLAlchemyError as e:
            nested.rollback()
            skipped += 1
            if skipped <= _MAX_SKIP_LOGS:
                orig = str(getattr(e, "orig", e)).splitlines()[0]
                log.warning("skipped delete — %s | %s", orig, delete_sql[:140])
            elif skipped == _MAX_SKIP_LOGS + 1:
                log.warning("… further skipped deletes suppressed (see final summary).")

    log.info("data seed downgrade complete — deleted=%d, skipped=%d", deleted, skipped)

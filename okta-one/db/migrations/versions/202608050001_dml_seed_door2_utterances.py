"""dml_seed new skill_utterance rows for the "Door 2" policy question

Adds two new ``skill_utterance`` rows for the People Ops Knowledge skill
(``8cbbb9f9-cabe-46b6-847f-f72e8be65cc3``) from the committed dump at
versions/data/202608050001_prod_seed.sql:

* an ``utterance`` row — "What is Door 2 policy?"
* a ``topic`` row — "Door 2 Policy"
Purely additive: no existing skill_utterance rows are touched or deleted, unlike
202608010001 which reseeds a skill's rows wholesale. Both statements are plain
``INSERT INTO skill_utterance (cols) SELECT <values>;`` with a NULL embedding (the
column is omitted) and created_by / last_updated_by = alembic_migration_script; a
follow-up migration backfills embeddings, matching the pattern used for prior
utterance seeds.

Each statement runs in its own SAVEPOINT: one that errors (e.g. a re-run hitting the
utterance_id primary key) is LOGGED and SKIPPED rather than aborting the migration.

Revision ID: 202608050001
Revises: 202608030000
Create Date: 2026-08-05
"""
import logging
import re
from pathlib import Path
from typing import Iterator, Sequence, Union

from alembic import op
from sqlalchemy.exc import SQLAlchemyError

# revision identifiers, used by Alembic.
revision: str = "202608050001"
down_revision: Union[str, None] = "202608030000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.data_seed")

_DATA_DIR = Path(__file__).resolve().parent / "data"
_DUMP = _DATA_DIR / "202608050001_prod_seed.sql"

# The utterance_id primary keys this migration inserts, used to build the downgrade.
_UTTERANCE_IDS = (
    "2290691c-06ef-4382-8ef9-65b65edb49f9",
    "34cd19fa-e24d-45c5-9c00-5140c6b135cf",
)


def _statements(sql_text: str) -> Iterator[str]:
    """Yield individual SQL statements from the dump.

    Statements are separated by blank lines; do NOT split on ';' — utterance_text
    values may contain semicolons, and no statement contains an internal blank line.
    """
    normalized = sql_text.replace("\r\n", "\n")
    for block in re.split(r"\n\s*\n", normalized):
        stmt = block.strip()
        if stmt and "insert" in stmt.lower():
            yield stmt


def upgrade() -> None:
    if not _DUMP.exists():
        log.warning("no seed dump at %s — skipping Door 2 utterance seed.", _DUMP)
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
            orig = str(getattr(e, "orig", e)).splitlines()[0]
            log.warning("skipped statement — %s | %s", orig, stmt.splitlines()[0][:140])

    log.info("Door 2 utterance seed complete — executed=%d, skipped=%d", applied, skipped)


def downgrade() -> None:
    conn = op.get_bind()
    id_list = ",".join(f"'{u}'::uuid" for u in _UTTERANCE_IDS)
    deleted = conn.exec_driver_sql(
        f"DELETE FROM skill_utterance WHERE utterance_id IN ({id_list})"
    ).rowcount or 0
    log.info("Door 2 utterance seed downgrade complete — deleted=%d row(s).", deleted)

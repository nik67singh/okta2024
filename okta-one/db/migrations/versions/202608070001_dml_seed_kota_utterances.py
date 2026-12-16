"""dml_seed new skill_utterance rows for the Kota (IT support) skill

Adds 24 net-new ``skill_utterance`` rows for the Kota skill
(``270a41cc-9d83-4836-b3aa-643ce9a03d36``) from the committed dump at
versions/data/202608070001_prod_seed.sql:

* 16 ``utterance`` rows covering endpoint protection status, security feature
  ownership, bot capabilities, emergency IT contact, lost/locked corporate
  devices, the Ask Gemini Chrome sidebar, Google Workspace session drops, and
  VPN zone enforcement sign-in alerts
* 8 ``topic`` rows — the matching short-form topics
Purely additive: no existing skill_utterance rows are touched or deleted, unlike
202608010001 which reseeds a skill's rows wholesale. Every statement is an
``INSERT INTO skill_utterance (cols) SELECT <values> WHERE NOT EXISTS (...)`` with
a NULL embedding (the column is omitted) and created_by / last_updated_by =
alembic_migration_script; a follow-up migration (202608070002) backfills
embeddings, matching the pattern used for prior utterance seeds.

Each statement runs in its own SAVEPOINT: one that errors (e.g. a re-run hitting the
utterance_id primary key) is LOGGED and SKIPPED rather than aborting the migration.

Revision ID: 202608070001
Revises: 202608060002
Create Date: 2026-08-07
"""
import logging
import re
from pathlib import Path
from typing import Iterator, Sequence, Union

from alembic import op
from sqlalchemy.exc import SQLAlchemyError

# revision identifiers, used by Alembic.
revision: str = "202608070001"
down_revision: Union[str, None] = "202608060002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.data_seed")

_DATA_DIR = Path(__file__).resolve().parent / "data"
_DUMP = _DATA_DIR / "202608070001_prod_seed.sql"

# The utterance_id primary keys this migration inserts, used to build the downgrade.
_UTTERANCE_IDS = (
    "e77a0679-3674-4d30-b99e-64d3af497777",
    "65f11171-a144-4a86-9306-39ff24e7d0a3",
    "15c386ce-bc1f-41d4-b6e2-c9b2511475f9",
    "c867974f-7a65-40c3-b84c-7bdae037b82b",
    "9097179c-9cb8-43cc-bd66-c815b924dbd7",
    "8e662716-91e3-4ccd-acdb-9c8e4e251fc7",
    "a07d0254-b150-42b8-80bb-54195cb2b638",
    "93e17358-86f6-44b2-bfbb-5e5964dc08d4",
    "9359a0c7-1e41-4d9c-9827-d77416d8a5a1",
    "cb750c3b-3427-46ae-bb06-f65c86cea439",
    "54969a6c-d3f2-4cda-908c-f4adb0749e7a",
    "9baada6e-e456-49a5-94d3-1d48140389ad",
    "85d2436f-b6ea-42d0-9a3f-73674bb3f3cb",
    "3c742bef-a96a-4c6f-9245-ed51116146b6",
    "9f492ef5-2807-4f4a-81a6-c4f9d90995e6",
    "db2a3bbc-62db-4c96-a703-15beccf7db72",
    "0217dcda-cf3a-4220-a736-61b0bca944b0",
    "ad2d26c9-7671-4292-9146-84925f48cdd8",
    "49f18d7d-ea8c-4fb4-bd6f-3bd33787030a",
    "d9e1fede-aa12-468b-869a-3f9397e6f8a6",
    "2b1aadc7-f4fc-4d67-a6f8-19020a7d71b7",
    "b6e46655-0856-487d-85aa-d13fb9ffe488",
    "0f574178-253a-4132-bd20-e35209f851e5",
    "692482e6-3a38-49c8-bd4e-ab16698f9ac1",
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
        log.warning("no seed dump at %s — skipping Kota utterance seed.", _DUMP)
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

    log.info("Kota utterance seed complete — executed=%d, skipped=%d", applied, skipped)


def downgrade() -> None:
    conn = op.get_bind()
    id_list = ",".join(f"'{u}'::uuid" for u in _UTTERANCE_IDS)
    deleted = conn.exec_driver_sql(
        f"DELETE FROM skill_utterance WHERE utterance_id IN ({id_list})"
    ).rowcount or 0
    log.info("Kota utterance seed downgrade complete — deleted=%d row(s).", deleted)

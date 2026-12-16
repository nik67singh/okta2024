"""dml_seed new skill_utterance rows for the People Ops Escalation skill

Adds 12 net-new ``skill_utterance`` rows from the committed dump at
versions/data/202609110001_prod_seed.sql for the People Ops Escalation skill
(``9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c``):

* 10 ``utterance`` rows anchoring the "a job posting shows a higher/market
  salary range for my role than what I'm paid" phrasing. A routing_decision
  log showed this exact query pattern shortlisting People Team Knowledge and
  People Team Workday but not People Team Escalation, even though Escalation
  already owns underpaid/raise/bonus-denied/pay-equity utterances — none of
  the existing rows anchored the "range from a job posting" framing.
* 2 ``topic`` rows — the matching short-form topics
Purely additive: no existing skill_utterance rows are touched or deleted, unlike
202608010001 which reseeds a skill's rows wholesale. Every statement is an
``INSERT INTO skill_utterance (cols) SELECT <values> WHERE NOT EXISTS (...)`` with
a NULL embedding (the column is omitted) and created_by / last_updated_by =
alembic_migration_script; a follow-up migration (202609110002) backfills
embeddings, matching the pattern used for prior utterance seeds.

Each statement runs in its own SAVEPOINT: one that errors (e.g. a re-run hitting the
utterance_id primary key) is LOGGED and SKIPPED rather than aborting the migration.

Revision ID: 202609110001
Revises: 202609090000
Create Date: 2026-09-11
"""
import logging
import re
from pathlib import Path
from typing import Iterator, Sequence, Union

from alembic import op
from sqlalchemy.exc import SQLAlchemyError

# revision identifiers, used by Alembic.
revision: str = "202609110001"
down_revision: Union[str, None] = "202609090000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.data_seed")

_DATA_DIR = Path(__file__).resolve().parent / "data"
_DUMP = _DATA_DIR / "202609110001_prod_seed.sql"

# The utterance_id primary keys this migration inserts, used to build the downgrade.
_UTTERANCE_IDS = (
    "a1ab473e-b201-4815-8a3e-41bd11708c40",
    "5e9549a4-c0ec-4c06-8f3e-d8d6a3c93c6e",
    "ac117781-5894-4885-9692-4e11c46e6969",
    "530e659d-47f1-4053-b7b6-425b5e947732",
    "77de78cf-8993-4afc-b528-672374989dc1",
    "dea38adc-d5be-4df9-838d-5869d3303cd8",
    "d9983175-f4f6-4213-85c3-443fd8445574",
    "7d9f0b76-46ce-4aa0-b59b-51198de53a09",
    "d115c5fc-8590-46e1-9e89-31fbadf4e2c3",
    "be8c995e-a608-4023-9c51-af297ffd60ba",
    "098bd774-eeee-4f3f-926e-351ec96e280c",
    "e9fc7f1d-2386-4468-bc81-92d985c4288e",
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
        log.warning("no seed dump at %s — skipping People Ops Escalation utterance seed.", _DUMP)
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

    log.info("People Ops Escalation utterance seed complete — executed=%d, skipped=%d", applied, skipped)


def downgrade() -> None:
    conn = op.get_bind()
    id_list = ",".join(f"'{u}'::uuid" for u in _UTTERANCE_IDS)
    deleted = conn.exec_driver_sql(
        f"DELETE FROM skill_utterance WHERE utterance_id IN ({id_list})"
    ).rowcount or 0
    log.info("People Ops Escalation utterance seed downgrade complete — deleted=%d row(s).", deleted)

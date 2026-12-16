"""dml_seed new skill_utterance rows for the Expensepert skill

Adds 79 net-new ``skill_utterance`` rows for the Expensepert skill
(``edafeffa-d4b1-4ba9-a0ef-490011b05688``) from the committed dump at
versions/data/202608050002_prod_seed.sql:

* 42 ``utterance`` rows — Travel & Expense policy questions
* 37 ``topic`` rows — the matching short-form topics
Purely additive: no existing skill_utterance rows are touched or deleted, unlike
202608010001 which reseeds a skill's rows wholesale. Every statement is an
``INSERT INTO skill_utterance (cols) SELECT <values> WHERE NOT EXISTS (...)`` with
a NULL embedding (the column is omitted) and created_by / last_updated_by =
alembic_migration_script; a follow-up migration (202608050004) backfills
embeddings, matching the pattern used for prior utterance seeds.

Each statement runs in its own SAVEPOINT: one that errors (e.g. a re-run hitting the
utterance_id primary key) is LOGGED and SKIPPED rather than aborting the migration.

Revision ID: 202608050003
Revises: 202608050002
Create Date: 2026-08-05
"""
import logging
import re
from pathlib import Path
from typing import Iterator, Sequence, Union

from alembic import op
from sqlalchemy.exc import SQLAlchemyError

# revision identifiers, used by Alembic.
revision: str = "202608050003"
down_revision: Union[str, None] = "202608050002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.data_seed")

_DATA_DIR = Path(__file__).resolve().parent / "data"
_DUMP = _DATA_DIR / "202608050002_prod_seed.sql"

# The utterance_id primary keys this migration inserts, used to build the downgrade.
_UTTERANCE_IDS = (
    "f5960eaf-b707-48da-b220-b34a18b3b62f",
    "07a5d058-f894-483e-85b6-c5b078450486",
    "fae01e65-6581-49e7-8529-c4ed4948fc27",
    "afd546b3-1635-4c07-9a1d-e38de45eb9ee",
    "513cbf2c-04ec-47be-b7c8-324f57b98150",
    "0d88596d-0858-4245-9f8e-ba9d5362e36d",
    "3280b588-e3c9-4148-afdf-6cb4410771ec",
    "3189db9b-8676-40d7-8fc7-fe9f06dbc586",
    "cf911737-406c-47e6-82fe-297e61683283",
    "3ccd2b32-2bce-4b79-a25c-17acfe316509",
    "c8ebdbd3-8244-4ada-b9f7-b900f1599c1b",
    "dc632fec-fc17-4477-99dc-9b12c6c66fb8",
    "80237ef4-2519-4c06-81f0-ee4cb6802112",
    "73726398-4f89-49b8-a098-e24bb771b88a",
    "95e5d07d-10d8-4d90-bc94-ecd73ab99637",
    "bd694fc3-baf6-4de2-8445-7e5e65990a7e",
    "ada37270-4a65-4dc1-bb73-c9096c45f854",
    "88b74380-a189-40fc-852a-ba5034037308",
    "a14642ea-0543-4a07-83e8-cb6f7a1e0abd",
    "8874bacf-e350-4832-96d7-bb666f8f0f78",
    "d30d3a7a-029b-4828-8ada-6e31cf0e3bd2",
    "fe30688f-d5f5-42ed-91ad-ac067b4c19c7",
    "4037be82-da90-4ea5-aee2-4eb789e2e7ef",
    "3ae86b83-67ff-4bba-a7c7-24e6f1a91ca8",
    "9feacbe4-17de-49d6-8a7b-bb8dca7ec0b7",
    "c8125534-4469-449e-8dd6-b55acb47ce77",
    "72364c18-d710-4903-9208-89a327a75f6d",
    "deaacb76-5c09-4d67-be8a-90b78688dbab",
    "5896cd89-cd30-471b-a38d-4919dce05a65",
    "10271f0d-8393-4e52-b65d-f2bc96dceeae",
    "6c2e0052-32c6-4001-bf60-cab66f5c0943",
    "04dd1dbc-f6ae-42f6-8e66-59be7647e593",
    "6a865257-895d-4c81-b663-bced28d6a7cd",
    "edb738ca-cb28-4ec6-9884-1c3bc85e7c23",
    "4d4b8779-e6ff-429d-b77f-a6deb63ba5e6",
    "920ec872-f1d0-48c0-8454-4785d45933aa",
    "3c727169-7663-4a98-aef6-34033e8c03d0",
    "61229bc4-7e2a-4cf5-854b-f03661a96fb1",
    "54c9511d-ad73-477b-a559-7335a751a1a5",
    "1a249aea-356c-47f3-8021-1226f8907368",
    "396705f9-8381-45af-9b0d-c31c2bf69044",
    "413a3883-50f9-4d78-b15b-acc76e805a28",
    "3af8d3c5-dc10-4a7c-8514-11c3a2768406",
    "bf1cbcb9-9372-4b44-8578-5ac23ae0f2d3",
    "9b611e9c-de45-4c89-b903-fe0244859ca5",
    "207b85bb-e0d2-46dd-b362-4c9715ec4879",
    "51c9b01d-5507-42d0-b6ee-e2c6347cab3e",
    "93b3b39b-e9fa-4f60-83f9-c60f49cdcba1",
    "7d538654-e681-49de-acc0-b3c1de3fbbc2",
    "18db5f08-4ca1-44c8-a4a6-e0a8d062ba4e",
    "ecf164cf-3cd9-48ee-b519-379d24a4d378",
    "936bb348-84cf-4532-850a-ff89649ac3ff",
    "b0d39669-f598-4cb2-aa36-6a12f5f3ea9b",
    "2c16fa36-ba68-44fb-8b5b-13f1ef5fb93d",
    "b66a4609-bcfb-4ea3-8619-5e70a2ae9bdf",
    "c5da1da9-deb6-4e8e-9ca1-3e9855d0d44c",
    "5f6b3cb1-b4af-42e9-aa14-52755cb79a27",
    "92550a74-1f5d-4065-9058-c960781583e3",
    "2633dd46-a438-4506-982e-e0934d977663",
    "790e7f28-12e8-4abc-be7c-f8fedf53cc4b",
    "20b5f8c7-9046-49a9-a18b-f1d6b0ae73e9",
    "5479eb32-076b-4be5-ab03-bf0e25c8b767",
    "7c229fdb-b967-4098-a0e0-febb8bb0a1f6",
    "a32790d8-9b95-45b3-a568-b83864ccc8bc",
    "a0f339b2-2e72-4183-ac68-68caf98896dc",
    "4fd7d256-3818-468c-96ad-77bfe5b1cee5",
    "eb14a837-5623-4d37-9eda-1c65e5bcfa62",
    "0f64eb51-42bd-4074-b571-5e00f0ccfc6a",
    "3547093f-fbb9-4355-95f0-42894855d87e",
    "16934e7b-15de-464e-b2cf-62b078273ee9",
    "896b93af-7c04-4080-b1b3-7557d3570d1a",
    "9f3b2a59-93e7-4b1c-89e8-3760b86e7fe1",
    "a18f2460-a696-4993-a7e1-a3f1d8525daf",
    "e9f68a8e-f643-4e89-be30-53aa3da945be",
    "88ebf152-8433-4492-b495-42b87e428de3",
    "db8ab22c-a3c9-4259-ba2b-8f64bd877fcb",
    "bb7ced22-ccca-4391-ba4d-ddd12c9b4b7b",
    "58963993-bdb9-4d7e-9882-db90a76f4ee6",
    "7af9885a-9565-4bb9-8d98-44ce0a0cc128",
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
        log.warning("no seed dump at %s — skipping Expensepert utterance seed.", _DUMP)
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

    log.info("Expensepert utterance seed complete — executed=%d, skipped=%d", applied, skipped)


def downgrade() -> None:
    conn = op.get_bind()
    id_list = ",".join(f"'{u}'::uuid" for u in _UTTERANCE_IDS)
    deleted = conn.exec_driver_sql(
        f"DELETE FROM skill_utterance WHERE utterance_id IN ({id_list})"
    ).rowcount or 0
    log.info("Expensepert utterance seed downgrade complete — deleted=%d row(s).", deleted)

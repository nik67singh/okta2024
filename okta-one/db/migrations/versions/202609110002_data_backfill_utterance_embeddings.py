"""backfill skill_utterance embeddings after People Ops Escalation utterance seed

Fills ``skill_utterance.embedding`` for every row where the column is NULL —
both ``utterance_type='utterance'`` and ``'topic'``. Runs after the People Ops
Escalation utterance seed (202609110001), which inserts its 12 new rows with
NULL embeddings, so this encodes the stored ``utterance_text`` with the current
embedding model (``sentence-transformers/all-MiniLM-L6-v2``) and writes the
vector in place. Idempotent: subsequent runs no-op once every row is filled.

Model weights (~90MB) download on each Job pod cold-start via fastembed
(ONNX-only runtime). No local cache configured.

Revision ID: 202609110002
Revises: 202609110001
Create Date: 2026-09-11
"""
import os

from alembic import op


revision = "202609110002"
down_revision = "202609110001"
branch_labels = None
depends_on = None


BATCH_SIZE = 128


def _vec_literal(vec) -> str:
    return "[" + ",".join(f"{x:.10f}" for x in vec) + "]"


def upgrade() -> None:
    bind = op.get_bind()

    rows = bind.exec_driver_sql(
        "SELECT utterance_id, utterance_text FROM skill_utterance "
        "WHERE embedding IS NULL "
        "ORDER BY created_at"
    ).fetchall()

    if not rows:
        print("No rows with NULL embedding — nothing to backfill.")
        return

    from fastembed import TextEmbedding
    model_name = os.getenv(
        "EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2"
    )
    cache_path = os.getenv("FASTEMBED_CACHE_PATH")
    print(f"Backfilling {len(rows)} embedding(s) with {model_name}...")
    model = (
        TextEmbedding(model_name, cache_dir=cache_path)
        if cache_path
        else TextEmbedding(model_name)
    )

    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i : i + BATCH_SIZE]
        vectors = list(model.embed([r[1] for r in batch]))
        for (uid, _), vec in zip(batch, vectors):
            bind.exec_driver_sql(
                "UPDATE skill_utterance SET embedding = %s::vector "
                "WHERE utterance_id = %s",
                (_vec_literal(vec.tolist()), uid),
            )
        print(f"  {min(i + BATCH_SIZE, len(rows))}/{len(rows)} done")


def downgrade() -> None:
    # Cannot un-embed a row without losing the vector; intentional no-op.
    pass

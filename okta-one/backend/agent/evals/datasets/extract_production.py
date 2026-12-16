"""
Production dataset extraction for LangSmith evaluation.

Extracts real conversations from the `generic_slack_handler_db` database
and creates LangSmith datasets for Level 1 (local dev) evaluation per
the RFD sections 4 and 5.

Datasets created:
  - sanity-small:    Output quality -- positive feedback, high-confidence examples
  - routing-sanity:  Trajectory -- annotated with expected routing decisions

Usage:
    python -m evals.datasets.extract_production           # create both
    python -m evals.datasets.extract_production --dry-run  # preview only
"""
import argparse
import hashlib
import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

import psycopg2
from psycopg2.extras import RealDictCursor

# ── Resolve agent/.env ──────────────────────────────────────────────────────
_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

from langsmith import Client

logger = logging.getLogger(__name__)

# ── Chat history DB config ──────────────────────────────────────────────────
# All DB connection details MUST be provided via env vars (or .env).
# No production defaults — keeps prod endpoints out of source and forces
# explicit configuration. Validated lazily so imports and --help still work.

def _require_env(name: str) -> str:
    val = os.getenv(name)
    if not val:
        raise RuntimeError(
            f"Required env var {name} is not set. "
            "Check your .env or export it before running extraction."
        )
    return val


def _get_db_config() -> dict:
    """Return DB connection config, validating required env vars on first use."""
    return {
        "host": _require_env("CHAT_DB_HOST"),
        "port": int(os.getenv("CHAT_DB_PORT", "5432")),
        "database": os.getenv("CHAT_DB_NAME", "generic_slack_handler_db"),
        "user": os.getenv("CHAT_DB_USER", "postgres"),
        "secret": _require_env("CHAT_DB_SECRET"),
    }

# Path to AWS RDS CA bundle for SSL — set RDS_SSL_CERT in .env if needed.
SSL_CERT_PATH = os.getenv("RDS_SSL_CERT", "")

# ── Mapping: slack_app_name → agent skill name ─────────────────────────────
# Used for trajectory annotation (expected routing target).
# These must match the actual skill_name values returned by the deployed
# agent's router_result (not abbreviated names).
APP_TO_SKILL = {
    "Nexus-bot-test": "NEXUS",
    "expense-bot-dev": "EXPENSE",
    "Ask-POPs-test": "POPS_BOT",
    "Alpaca-pnp-uat": "PNP",
    "Alpaca-pnp-dev": "PNP",
}

# ── Expected node trajectories ─────────────────────────────────────────────
# Shared templates with full inner-subgraph node sequences.
from evals.datasets.trajectory_templates import TRAJECTORY_TEMPLATES, get_template


def _get_db_password(secret_name: str) -> str:
    """Fetch the chat DB password from AWS Secrets Manager."""
    try:
        import boto3
        client = boto3.client(
            "secretsmanager",
            region_name=os.getenv("AWS_REGION", "us-west-2"),
        )
        resp = client.get_secret_value(SecretId=secret_name)
        secret = json.loads(resp["SecretString"])
        return secret["password"]
    except Exception as e:
        logger.warning(f"Failed to fetch password from Secrets Manager: {e}")
        pw = os.getenv("CHAT_DB_PASSWORD", "")
        if not pw:
            raise RuntimeError(
                "Cannot determine chat DB password. Set CHAT_DB_PASSWORD env var "
                "or ensure AWS credentials are configured."
            )
        return pw


def _connect():
    """Connect to the chat history database."""
    db = _get_db_config()
    password = _get_db_password(db["secret"])
    ssl_kwargs = {}
    if SSL_CERT_PATH:
        ssl_kwargs = {"sslmode": "verify-full", "sslrootcert": SSL_CERT_PATH}
    else:
        ssl_kwargs = {"sslmode": "require"}
    return psycopg2.connect(
        host=db["host"],
        port=db["port"],
        database=db["database"],
        user=db["user"],
        password=password,
        **ssl_kwargs,
        cursor_factory=RealDictCursor,
    )


def _example_id(text: str) -> str:
    """Deterministic ID from input text for idempotent upserts."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


# ── Dataset: sanity-small (output quality) ──────────────────────────────────

SANITY_SMALL_QUERY = """
    SELECT
        ch.message_id,
        ch.question,
        ch.answer,
        ch.confidence_score,
        ch.feedback,
        ch.slack_app_name,
        ARRAY_AGG(DISTINCT sd.source_title) FILTER (WHERE sd.source_title IS NOT NULL)
            AS source_titles
    FROM conversation_history ch
    LEFT JOIN source_doc sd ON ch.response_message_id = sd.source_message_id
    WHERE ch.feedback = 'Yes'
      AND ch.confidence_score >= 0.7
      AND ch.question IS NOT NULL
      AND LENGTH(ch.question) > 10
      AND ch.answer IS NOT NULL
      AND LENGTH(ch.answer) > 20
    GROUP BY ch.message_id, ch.question, ch.answer,
             ch.confidence_score, ch.feedback, ch.slack_app_name
    ORDER BY ch.confidence_score DESC
    LIMIT 30
"""


def extract_sanity_small(cur) -> List[Dict]:
    """Extract output quality examples from positive-feedback conversations."""
    cur.execute(SANITY_SMALL_QUERY)
    rows = cur.fetchall()

    examples = []
    for row in rows:
        sources = row["source_titles"] or []
        examples.append({
            "inputs": {
                "messages": [{"role": "user", "content": row["question"]}],
                "user_id": "eval-user",
                "session_id": f"eval-prod-{_example_id(row['message_id'])}",
            },
            "outputs": {
                "final_answer": row["answer"],
                "sources": sources,
            },
            "metadata": {
                "source": "production",
                "category": "positive-feedback",
                "confidence_score": float(row["confidence_score"]) if row["confidence_score"] else None,
                "slack_app": row["slack_app_name"],
                "message_id": row["message_id"],
            },
        })

    return examples


# ── Dataset: routing-sanity (trajectory) ────────────────────────────────────

ROUTING_SANITY_QUERY = """
    SELECT
        ch.message_id,
        ch.question,
        ch.answer,
        ch.confidence_score,
        ch.slack_app_name
    FROM conversation_history ch
    WHERE ch.feedback = 'Yes'
      AND ch.confidence_score >= 0.7
      AND ch.question IS NOT NULL
      AND LENGTH(ch.question) > 10
      AND ch.slack_app_name IS NOT NULL
    ORDER BY ch.confidence_score DESC
    LIMIT 500
"""


def extract_routing_sanity(cur) -> List[Dict]:
    """Extract trajectory examples annotated with expected routing decisions.

    Selects a balanced set: ~3 examples per known skill app.
    """
    cur.execute(ROUTING_SANITY_QUERY)
    rows = cur.fetchall()

    # Group by skill and sample up to 3 per skill
    by_skill: Dict[str, list] = {}
    for row in rows:
        skill = APP_TO_SKILL.get(row["slack_app_name"])
        if not skill:
            continue
        by_skill.setdefault(skill, []).append(row)

    examples = []
    for skill_name, skill_rows in by_skill.items():
        for row in skill_rows[:3]:
            trajectory = get_template(category=None, expected_skill=skill_name)
            examples.append({
                "inputs": {
                    "messages": [{"role": "user", "content": row["question"]}],
                    "user_id": "eval-user",
                    "session_id": f"eval-traj-{_example_id(row['message_id'])}",
                },
                "outputs": {
                    "expected_skill": skill_name,
                    "expected_nodes": trajectory.get("expected_nodes", []),
                    "expected_tools": trajectory.get("expected_tools", []),
                    "max_steps": trajectory.get("max_steps", 10),
                },
                "metadata": {
                    "source": "production",
                    "category": f"routing-{skill_name.lower()}",
                    "confidence_score": float(row["confidence_score"]) if row["confidence_score"] else None,
                    "slack_app": row["slack_app_name"],
                    "message_id": row["message_id"],
                },
            })

    return examples


# ── LangSmith upload ────────────────────────────────────────────────────────

def upload_dataset(
    client: Client,
    dataset_name: str,
    examples: List[Dict],
    description: str,
    dry_run: bool = False,
) -> None:
    """Create or update a LangSmith dataset idempotently."""
    print(f"\n{'[DRY RUN] ' if dry_run else ''}Dataset: {dataset_name}")
    print(f"  Examples to load: {len(examples)}")

    if not examples:
        print("  No examples extracted — skipping.")
        return

    # Preview
    for i, ex in enumerate(examples[:3]):
        q = ex["inputs"]["messages"][0]["content"][:80]
        cat = ex["metadata"].get("category", "?")
        print(f"  [{i+1}] ({cat}) {q}...")

    if dry_run:
        print(f"  ... {max(0, len(examples) - 3)} more (dry run, not uploading)")
        return

    # Create or find dataset
    datasets = list(client.list_datasets(dataset_name=dataset_name))
    if datasets:
        ds = datasets[0]
        print(f"  Using existing dataset {ds.id}")
    else:
        ds = client.create_dataset(dataset_name, description=description)
        print(f"  Created dataset {ds.id}")

    # Fetch existing example IDs to avoid duplicates
    existing = set()
    for ex in client.list_examples(dataset_id=ds.id):
        mid = (ex.metadata or {}).get("message_id")
        if mid:
            existing.add(mid)

    created = 0
    skipped = 0
    for ex in examples:
        mid = ex["metadata"].get("message_id")
        if mid in existing:
            skipped += 1
            continue
        client.create_example(
            inputs=ex["inputs"],
            outputs=ex["outputs"],
            metadata=ex["metadata"],
            dataset_id=ds.id,
        )
        created += 1

    print(f"  Done: {created} created, {skipped} skipped (already exist)")


# ── Main ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Extract production data into LangSmith eval datasets."
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Preview extractions without uploading to LangSmith.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    print("Connecting to chat history database...")
    conn = _connect()
    cur = conn.cursor()

    print("Extracting examples...\n")

    sanity_examples = extract_sanity_small(cur)
    routing_examples = extract_routing_sanity(cur)

    cur.close()
    conn.close()
    print(f"\nExtracted: {len(sanity_examples)} sanity-small, {len(routing_examples)} routing-sanity")

    client = Client() if not args.dry_run else None

    upload_dataset(
        client,
        "sanity-small-prod",
        sanity_examples,
        description=(
            "Production-derived output quality dataset. "
            "Positive feedback, high-confidence conversations."
        ),
        dry_run=args.dry_run,
    )

    upload_dataset(
        client,
        "routing-sanity",
        routing_examples,
        description=(
            "Production-derived trajectory dataset for routing validation. "
            "Annotated with expected skill and node sequences."
        ),
        dry_run=args.dry_run,
    )

    print("\nDone.")


if __name__ == "__main__":
    main()

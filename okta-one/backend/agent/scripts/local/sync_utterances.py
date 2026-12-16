#!/usr/bin/env python3
"""
Sync skill utterances and topics from a SOURCE DB to a TARGET DB.

For each specified skill name:
  1. Resolve the skill in both SOURCE and TARGET by name (IDs may differ).
  2. Fetch all utterances (utterance_type='utterance') and topics
     (utterance_type='topic') from SOURCE.
  3. Delete all utterances and topics for that skill in TARGET.
  4. Re-insert the SOURCE rows into TARGET using TARGET's skill_id.

Embeddings are copied verbatim — no re-encoding.  The script is intentionally
read-only on the SOURCE and only mutates TARGET.

Usage (from repo root or backend/agent/):
    uv run backend/agent/scripts/local/sync_utterances.py "Skill A" "Skill B"
    uv run backend/agent/scripts/local/sync_utterances.py --dry-run "Skill A"

Connection resolution order for SOURCE and TARGET (independently):
    --source-db-url / --target-db-url  →  SYNC_SOURCE_DB_URL / SYNC_TARGET_DB_URL
    →  SYNC_SOURCE_DB_HOST/PORT/USER/PASS/NAME  /  SYNC_TARGET_DB_HOST/...
    →  defaults (localhost:5433 / agent)

All vars are read from backend/agent/.env if present.
"""
import argparse
import os
import sys
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

AGENT_DIR = Path(__file__).resolve().parents[2]
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from dotenv import load_dotenv

_ENV = AGENT_DIR / ".env"
if _ENV.exists():
    load_dotenv(_ENV)
    print(f"Loaded env from: {_ENV}")
else:
    print(f"Warning: .env not found at {_ENV}")

CREATED_BY = "sync_utterances"


# ── Connection helpers ────────────────────────────────────────────────────────

def _build_url(host_var, port_var, user_var, pass_var, name_var,
               h_default="localhost", p_default="5433",
               u_default="agent", pw_default="localdev", n_default="agent") -> str:
    host = os.getenv(host_var, h_default)
    port = os.getenv(port_var, p_default)
    user = os.getenv(user_var, u_default)
    pw   = os.getenv(pass_var, pw_default)
    name = os.getenv(name_var, n_default)
    return f"postgresql://{user}:{pw}@{host}:{port}/{name}"


def source_db_url(args) -> str:
    if args.source_db_url:
        return args.source_db_url
    if os.getenv("SYNC_SOURCE_DB_URL"):
        return os.getenv("SYNC_SOURCE_DB_URL")
    return _build_url(
        "SYNC_SOURCE_DB_HOST", "SYNC_SOURCE_DB_PORT",
        "SYNC_SOURCE_DB_USER", "SYNC_SOURCE_DB_PASS", "SYNC_SOURCE_DB_NAME",
    )


def target_db_url(args) -> str:
    if args.target_db_url:
        return args.target_db_url
    if os.getenv("SYNC_TARGET_DB_URL"):
        return os.getenv("SYNC_TARGET_DB_URL")
    return _build_url(
        "SYNC_TARGET_DB_HOST", "SYNC_TARGET_DB_PORT",
        "SYNC_TARGET_DB_USER", "SYNC_TARGET_DB_PASS", "SYNC_TARGET_DB_NAME",
    )


def _redact(url: str) -> str:
    """Strip user:pass from a connection URL for display."""
    at = url.rfind("@")
    return url[at + 1:] if at != -1 else url


# ── DB helpers ────────────────────────────────────────────────────────────────

def lookup_skill(conn_url: str, skill_name: str) -> dict | None:
    with psycopg.connect(conn_url) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT skill_id, skill_name, version, status FROM skill "
                "WHERE skill_name = %s AND deleted_at IS NULL "
                "ORDER BY (status = 'active') DESC, version DESC "
                "LIMIT 1",
                (skill_name,),
            )
            return cur.fetchone()


def fetch_utterances(conn_url: str, skill_id: str) -> list[dict]:
    """Return all utterance and topic rows for a skill from SOURCE."""
    with psycopg.connect(conn_url) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT utterance_text, embedding::text AS embedding, "
                "       utterance_type, created_by, last_updated_by "
                "FROM skill_utterance "
                "WHERE skill_id = %s "
                "ORDER BY utterance_type, created_at",
                (skill_id,),
            )
            return cur.fetchall()


def replace_utterances(conn_url: str, skill_id: str, rows: list[dict], dry_run: bool) -> tuple[int, int]:
    """
    Delete existing utterances/topics for skill_id in TARGET and insert rows.
    Returns (deleted_count, inserted_count).
    """
    if dry_run:
        utterance_count = sum(1 for r in rows if r["utterance_type"] == "utterance")
        topic_count     = sum(1 for r in rows if r["utterance_type"] == "topic")
        print(f"  [DRY RUN] Would delete existing rows and insert "
              f"{utterance_count} utterance(s) + {topic_count} topic(s)")
        return 0, 0

    with psycopg.connect(conn_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM skill_utterance WHERE skill_id = %s",
                (skill_id,),
            )
            deleted = cur.rowcount

            for r in rows:
                cur.execute(
                    "INSERT INTO skill_utterance "
                    "(skill_id, utterance_text, embedding, utterance_type, "
                    " created_by, last_updated_by) "
                    "VALUES (%s, %s, %s::vector, %s, %s, %s)",
                    (
                        skill_id,
                        r["utterance_text"],
                        r["embedding"],
                        r["utterance_type"],
                        r["created_by"] or CREATED_BY,
                        r["last_updated_by"] or CREATED_BY,
                    ),
                )
        conn.commit()

    return deleted, len(rows)


# ── Main ──────────────────────────────────────────────────────────────────────

def run(args) -> None:
    src_url = source_db_url(args)
    tgt_url = target_db_url(args)

    print(f"SOURCE: {_redact(src_url)}")
    print(f"TARGET: {_redact(tgt_url)}")

    # Compare on host/port/db (creds stripped): the common footgun is one URL
    # set explicitly and the other falling back to defaults on the same DB but
    # with different credentials.
    if _redact(src_url) == _redact(tgt_url):
        print("ERROR: SOURCE and TARGET resolve to the same DB — aborting to prevent data loss.")
        sys.exit(1)

    skill_names: list[str] = args.skills

    ok = failed = 0
    for skill_name in skill_names:
        print(f"\n{'='*60}\n  Skill: {skill_name}\n{'='*60}")

        src_skill = lookup_skill(src_url, skill_name)
        if not src_skill:
            print(f"  ✗ Not found in SOURCE DB — skipping")
            failed += 1
            continue

        tgt_skill = lookup_skill(tgt_url, skill_name)
        if not tgt_skill:
            print(f"  ✗ Not found in TARGET DB — skipping")
            failed += 1
            continue

        print(f"  source skill_id: {src_skill['skill_id']}")
        print(f"  target skill_id: {tgt_skill['skill_id']}")

        rows = fetch_utterances(src_url, str(src_skill["skill_id"]))

        utterance_count = sum(1 for r in rows if r["utterance_type"] == "utterance")
        topic_count     = sum(1 for r in rows if r["utterance_type"] == "topic")
        print(f"  SOURCE has {utterance_count} utterance(s) and {topic_count} topic(s)")

        if not rows:
            print("  (nothing to sync)")
            ok += 1
            continue

        deleted, inserted = replace_utterances(tgt_url, str(tgt_skill["skill_id"]), rows, args.dry_run)
        if not args.dry_run:
            print(f"  ✓ Deleted {deleted} old row(s), inserted {inserted} row(s)")
        ok += 1

    print(f"\n{'='*60}\n  Done: {ok} skill(s) synced, {failed} skipped\n{'='*60}")
    if failed:
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sync skill utterances and topics from SOURCE DB to TARGET DB"
    )
    parser.add_argument(
        "skills",
        nargs="+",
        metavar="SKILL_NAME",
        help="One or more skill names to sync (must exist in both SOURCE and TARGET)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would change without writing to TARGET DB",
    )
    parser.add_argument(
        "--source-db-url",
        metavar="URL",
        help="Override SOURCE DB connection URL (else SYNC_SOURCE_DB_URL / SYNC_SOURCE_DB_* env vars)",
    )
    parser.add_argument(
        "--target-db-url",
        metavar="URL",
        help="Override TARGET DB connection URL (else SYNC_TARGET_DB_URL / SYNC_TARGET_DB_* env vars)",
    )
    args = parser.parse_args()
    run(args)


if __name__ == "__main__":
    main()

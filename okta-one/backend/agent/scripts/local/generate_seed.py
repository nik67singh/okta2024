#!/usr/bin/env python3
"""
Generate seed_data.sql from the dev RDS database.

Connects to the dev database (via AWS Secrets Manager), extracts all rows from
the skill-related tables, and writes a SQL seed file to scripts/local/seed_data.sql.

The generated file is gitignored and should NOT be committed — it is an
ephemeral artifact used only to populate the local database.

Usage (from backend/agent/ with .env loaded and VPN connected):
    # Step 1: Generate SQL from dev RDS
    PYTHONPATH=. python3 scripts/generate_seed.py

    # Step 2: Apply to local DB
    PYTHONPATH=. python3 scripts/local/apply_seed.py

    # Or override output path:
    PYTHONPATH=. python3 scripts/local/generate_seed.py --output /tmp/seed.sql

Prerequisites:
    - AWS credentials configured (AWS_PROFILE in .env)
    - VPN connected (dev RDS is not publicly accessible)
    - backend/agent/.env loaded (DB_SECRET_NAME, DB_HOST, DB_PORT)
"""
import argparse
import sys
import json
from datetime import datetime, date
from decimal import Decimal
from pathlib import Path
from uuid import UUID

# ── Setup ─────────────────────────────────────────────────────────────────────
_agent_dir = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_agent_dir))

_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

import psycopg
from psycopg.rows import dict_row

from agent_core.core.secrets import SecretsManager

# ── Configuration ─────────────────────────────────────────────────────────────
OUTPUT_DEFAULT = _agent_dir / "scripts" / "local" / "seed_data.sql"

# Tables in dependency order (parents first for FK constraints)
TABLES = [
    "agent_tools",
    "documentcollections",
    "kendraindex",
    "kendradatasources",
    "skill_category",
    "skill",
    "skill_tool_config",
    "skill_utterance",
]


def get_dev_conninfo() -> str:
    """Build psycopg3 conninfo from AWS Secrets Manager."""
    sm = SecretsManager()
    creds = sm.get_database_credentials()
    return (
        f"host={creds['host']} port={creds['port']} "
        f"user={creds['user']} password={creds['password']} "
        f"dbname={creds['dbname']}"
    )


def sql_literal(value) -> str:
    """Convert a Python value to a SQL literal string."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    if isinstance(value, UUID):
        return f"'{value}'"
    if isinstance(value, (datetime, date)):
        return f"'{value.isoformat()}'"
    if isinstance(value, dict):
        return f"'{json.dumps(value, default=str).replace(chr(39), chr(39)+chr(39))}'"
    if isinstance(value, list):
        # pgvector embedding or JSON array
        escaped = json.dumps(value, default=str).replace(chr(39), chr(39)+chr(39))
        return f"'{escaped}'"
    if isinstance(value, str):
        # Escape single quotes
        escaped = value.replace("'", "''")
        return f"'{escaped}'"
    # Fallback
    return f"'{str(value).replace(chr(39), chr(39)+chr(39))}'"


def generate_inserts(conn: psycopg.Connection, table: str) -> tuple[list[str], int]:
    """Generate INSERT statements for all rows in a table. Returns (lines, row_count)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(f"SELECT * FROM {table}")  # noqa: S608
        rows = cur.fetchall()

    if not rows:
        return [f"-- {table}: no data"], 0

    lines = [f"-- {table}: {len(rows)} rows"]
    columns = list(rows[0].keys())
    col_list = ", ".join(columns)

    for row in rows:
        values = ", ".join(sql_literal(row[c]) for c in columns)
        lines.append(f"INSERT INTO {table} ({col_list}) VALUES ({values});")

    return lines, len(rows)


def main():
    parser = argparse.ArgumentParser(description="Generate seed_data.sql from dev DB")
    parser.add_argument(
        "--output", "-o",
        type=Path,
        default=OUTPUT_DEFAULT,
        help=f"Output file path (default: {OUTPUT_DEFAULT})",
    )
    args = parser.parse_args()

    print("=" * 60)
    print("Generate seed_data.sql from Dev RDS")
    print("=" * 60)

    print("\n[1/3] Connecting to dev RDS...")
    conninfo = get_dev_conninfo()
    conn = psycopg.connect(conninfo, row_factory=dict_row)
    print("  Connected.")

    print(f"\n[2/3] Extracting {len(TABLES)} tables...")
    all_lines = [
        "-- =============================================================================",
        "-- seed_data.sql — Auto-generated from dev RDS",
        f"-- Generated: {datetime.now().isoformat(timespec='seconds')}",
        "-- ",
        "-- Apply after create_skills_schema.sql:",
        "--   psql postgresql://agent:localdev@localhost:5433/agent -f scripts/local/seed_data.sql",
        "-- =============================================================================",
        "",
        "BEGIN;",
        "",
        "-- Truncate all tables in reverse FK order (children first) to avoid cascade surprises.",
    ]

    for table in reversed(TABLES):
        all_lines.append(f"TRUNCATE {table} CASCADE;")
    all_lines.append("")

    # Insert in FK order (parents first)
    for table in TABLES:
        insert_lines, row_count = generate_inserts(conn, table)
        all_lines.extend(insert_lines)
        all_lines.append("")
        print(f"  {table}: {row_count} rows")

    all_lines.append("COMMIT;")
    all_lines.append("")

    conn.close()

    print(f"\n[3/3] Writing to {args.output}...")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(all_lines))
    print(f"  Written ({len(all_lines)} lines).")

    print(f"\n{'='*60}")
    print("Done! To apply to local DB:")
    print("  PYTHONPATH=. python3 scripts/local/apply_seed.py")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Fetch the persisted `values` jsonb state for one or more LangGraph thread IDs
directly from Postgres — a fallback for when a thread's LangSmith trace is
missing/expired but its row still exists in the `public.thread` table.

Usage:
    Set FETCH_THREAD_VALUES_THREAD_IDS in backend/agent/.env, then run:
    uv run backend/agent/scripts/local/fetch_thread_values.py

    Or pass thread IDs directly as arguments (overrides the env var):
    uv run backend/agent/scripts/local/fetch_thread_values.py <thread-uuid> [<thread-uuid> ...]

DB connection is resolved from backend/agent/.env using the same precedence
as SecretsManager.get_database_credentials (agent_core/core/secrets.py):
  1. USE_LOCAL_DB=1            -> LOCAL_DB_HOST/PORT/USER/PASS/NAME
  2. DATABASE_URI              -> parsed connection URL
  3. DB_SECRET_NAME + DB_HOST [+ DB_PORT] -> credentials pulled from AWS
                                   Secrets Manager (uses AWS_PROFILE/AWS_REGION)

Output:
  .localdev/agent/thread_values_<thread_id>.json  (one file per thread, gitignored)
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qsl, unquote, urlparse

# ── Load env from backend/agent/.env ──────────────────────────────────────────
_script_dir = Path(__file__).resolve().parent
_agent_env = (_script_dir / "../../.env").resolve()

try:
    from dotenv import load_dotenv
    if _agent_env.exists():
        load_dotenv(dotenv_path=_agent_env, override=False)
except ImportError:
    pass  # env vars must already be exported

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:
    sys.exit("ERROR: 'psycopg' not installed. Run: uv pip install psycopg")

_VALID_DB_URI_SCHEMES = ("postgresql", "postgres")

# ── Thread IDs — CLI args take precedence over env var ───────────────────────
_parser = argparse.ArgumentParser(
    description="Fetch public.thread.values (jsonb) for one or more thread IDs."
)
_parser.add_argument("thread_ids", nargs="*", metavar="THREAD_ID",
                     help="One or more thread UUIDs (overrides FETCH_THREAD_VALUES_THREAD_IDS env var)")
_args = _parser.parse_args()

if _args.thread_ids:
    THREAD_IDS = _args.thread_ids
else:
    _raw_ids = os.environ.get("FETCH_THREAD_VALUES_THREAD_IDS", "")
    THREAD_IDS = [t.strip() for t in _raw_ids.split(",") if t.strip()]

# ── Output directory (.localdev/agent/ at repo root — gitignored) ─────────────
_repo_root = (_script_dir / "../../../../").resolve()
_output_dir = _repo_root / ".localdev" / "agent"
_output_dir.mkdir(parents=True, exist_ok=True)

# ── Validate ──────────────────────────────────────────────────────────────────
if not THREAD_IDS:
    sys.exit(
        "ERROR: No thread IDs provided.\n"
        "Pass them as arguments, or set FETCH_THREAD_VALUES_THREAD_IDS in backend/agent/.env"
    )


def _env_bool(name: str, default: bool = False) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _parse_database_uri(uri: str) -> Dict[str, Any]:
    """Parse a postgresql:// URI into psycopg connect() kwargs."""
    parsed = urlparse(uri)
    if parsed.scheme not in _VALID_DB_URI_SCHEMES:
        sys.exit(f"ERROR: DATABASE_URI scheme {parsed.scheme!r} is not supported; "
                  f"expected one of {_VALID_DB_URI_SCHEMES}")
    if not parsed.hostname:
        sys.exit("ERROR: DATABASE_URI must include a hostname")

    try:
        port = parsed.port
    except ValueError as e:
        sys.exit(f"ERROR: DATABASE_URI port is not a valid integer: {e}")

    creds: Dict[str, Any] = {
        "host": parsed.hostname,
        "port": port or 5432,
        "user": unquote(parsed.username) if parsed.username else None,
        "password": unquote(parsed.password) if parsed.password else None,
        "dbname": (parsed.path.lstrip("/") or None) if parsed.path else None,
    }
    for key, value in parse_qsl(parsed.query, keep_blank_values=False):
        creds[key] = value
    return creds


def get_database_credentials() -> Dict[str, Any]:
    """Mirrors SecretsManager.get_database_credentials() resolution order."""
    # 1. Local dev shortcut.
    if _env_bool("USE_LOCAL_DB"):
        environment = os.environ.get("ENVIRONMENT", "local")
        if environment in ("prod", "uat"):
            sys.exit(
                f"ERROR: USE_LOCAL_DB=1 is not allowed in ENVIRONMENT={environment}. "
                "It bypasses AWS Secrets Manager and must only be used locally."
            )
        return {
            "host": os.environ.get("LOCAL_DB_HOST", "localhost"),
            "port": int(os.environ.get("LOCAL_DB_PORT", "5433")),
            "user": os.environ.get("LOCAL_DB_USER", "agent"),
            "password": os.environ.get("LOCAL_DB_PASS", "localdev"),
            "dbname": os.environ.get("LOCAL_DB_NAME", "agent"),
        }

    # 2. Platform deploy path: single DATABASE_URI.
    database_uri = os.environ.get("DATABASE_URI")
    if database_uri and database_uri != ":memory:":
        return _parse_database_uri(database_uri)

    # 3. Legacy path: DB_SECRET_NAME + DB_HOST + DB_PORT via AWS Secrets Manager.
    secret_name = os.environ.get("DB_SECRET_NAME")
    if not secret_name:
        sys.exit(
            "ERROR: Database connection is not configured.\n"
            "Set USE_LOCAL_DB=1, or DATABASE_URI, or DB_SECRET_NAME + DB_HOST "
            "[+ DB_PORT] in backend/agent/.env"
        )

    try:
        import boto3
    except ImportError:
        sys.exit("ERROR: 'boto3' not installed. Run: uv pip install boto3")

    region = os.environ.get("AWS_REGION", "us-west-2")
    client = boto3.client("secretsmanager", region_name=region)
    response = client.get_secret_value(SecretId=secret_name)
    secret = json.loads(response["SecretString"])

    db_host = os.environ.get("DB_HOST")
    if not db_host:
        sys.exit("ERROR: DB_HOST is not set (required alongside DB_SECRET_NAME)")

    return {
        "host": db_host,
        "port": int(os.environ.get("DB_PORT", "5432")),
        "user": secret.get("username"),
        "password": secret.get("password"),
        "dbname": secret.get("dbname", secret.get("username", "postgres")),
    }


# ── DB helpers ────────────────────────────────────────────────────────────────

def fetch_thread_values(creds: Dict[str, Any], thread_id: str) -> Optional[Any]:
    with psycopg.connect(**{k: v for k, v in creds.items() if v is not None}) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                'SELECT "values" FROM public.thread WHERE thread_id = %s',
                (thread_id,),
            )
            row = cur.fetchone()
    return row["values"] if row else None


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    print("=" * 60)
    print("  Thread Values Fetcher (Postgres)")
    print("=" * 60)
    print(f"  Thread IDs : {', '.join(THREAD_IDS)}")
    print()

    creds = get_database_credentials()
    print(f"DB: {creds.get('user')}@{creds.get('host')}:{creds.get('port')}/{creds.get('dbname')}")

    for thread_id in THREAD_IDS:
        print(f"\nFetching values for thread '{thread_id}'...")
        try:
            values = fetch_thread_values(creds, thread_id)
        except Exception as e:
            print(f"  ✗ Query failed: {e}")
            continue

        if values is None:
            print(f"  No row found in public.thread for thread_id = '{thread_id}'")
            continue

        out_path = _output_dir / f"thread_values_{thread_id}.json"
        out_path.write_text(json.dumps(values, indent=2, default=str), encoding="utf-8")
        print(f"  Saved → {out_path}")

    print("\nDone.")


if __name__ == "__main__":
    main()

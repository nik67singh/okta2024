#!/usr/bin/env python3
"""
manage_db.py — CLI wrapper around Alembic for orchestrator database management.

Provides a simple interface without needing to remember Alembic flags.
DB credentials are resolved from AWS Secrets Manager automatically.

Usage:
    # Apply all pending migrations
    python db/manage_db.py upgrade

    # Roll back one migration
    python scripts/manage_db.py downgrade

    # Show current migration revision
    python scripts/manage_db.py current

    # Show migration history
    python scripts/manage_db.py history

    # Create a new migration (auto-detect schema changes)
    python scripts/manage_db.py revision "add friendly_name to skill"

    # Apply all migrations AND refresh views
    python db/manage_db.py upgrade --refresh-views

    # Show what SQL would be emitted (offline / dry-run)
    python db/manage_db.py upgrade --sql

    # Override DB URL (skip Secrets Manager)
    DATABASE_URL="postgresql://user:pass@localhost/mydb" python scripts/manage_db.py upgrade
"""
import argparse
import os
import subprocess
import sys

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
ALEMBIC_INI = os.path.join(SCRIPTS_DIR, "alembic", "alembic.ini")


def _run_alembic(*args: str) -> int:
    """Run an alembic command via subprocess, returning the exit code."""
    cmd = ["alembic", "-c", ALEMBIC_INI] + list(args)
    print(f"$ {' '.join(cmd)}")
    return subprocess.call(cmd, cwd=SCRIPTS_DIR)


def cmd_upgrade(args: argparse.Namespace) -> int:
    """Apply migrations up to the target revision (default: head)."""
    extra = ["--sql"] if args.sql else []
    rc = _run_alembic("upgrade", args.revision, *extra)
    if rc == 0 and args.refresh_views:
        print("\n── Refreshing views ──")
        rc = _refresh_views()
    return rc


def cmd_downgrade(args: argparse.Namespace) -> int:
    """Roll back migrations to the target revision (default: -1)."""
    extra = ["--sql"] if args.sql else []
    return _run_alembic("downgrade", args.revision, *extra)


def cmd_current(_args: argparse.Namespace) -> int:
    """Show the current migration revision on the database."""
    return _run_alembic("current", "--verbose")


def cmd_history(_args: argparse.Namespace) -> int:
    """Show migration history."""
    return _run_alembic("history", "--verbose")


def cmd_revision(args: argparse.Namespace) -> int:
    """Create a new revision file (auto-detect changes by default)."""
    cmd_args = ["revision", "--autogenerate", "-m", args.message]
    return _run_alembic(*cmd_args)


def cmd_heads(_args: argparse.Namespace) -> int:
    """Show the latest available migration head(s)."""
    return _run_alembic("heads", "--verbose")


def _refresh_views() -> int:
    """Re-run CREATE OR REPLACE VIEW statements from the latest schema."""
    sql_path = os.path.join(
        SCRIPTS_DIR, "..", "backend", "agent", "Docs", "SQL", "create_skills_schema.sql"
    )
    sql_path = os.path.abspath(sql_path)

    if not os.path.exists(sql_path):
        print(f"⚠  SQL file not found: {sql_path}")
        return 1

    # Extract only the CREATE OR REPLACE VIEW statements
    with open(sql_path) as f:
        content = f.read()

    views_sql = []
    in_view = False
    buf = []
    for line in content.splitlines():
        if line.strip().upper().startswith("CREATE OR REPLACE VIEW"):
            in_view = True
            buf = [line]
        elif in_view:
            buf.append(line)
            if ";" in line:
                views_sql.append("\n".join(buf))
                in_view = False
                buf = []

    if not views_sql:
        print("No views found in schema file — skipping refresh.")
        return 0

    # Execute via psql or direct connection
    try:
        from agent_core.core.secrets import SecretsManager
        import psycopg

        sm = SecretsManager()
        creds = sm.get_database_credentials()
        conn = psycopg.connect(**creds, autocommit=True)
        cur = conn.cursor()
        for sql in views_sql:
            view_name = sql.split("VIEW")[1].split("AS")[0].strip()
            print(f"  Refreshing {view_name}...")
            cur.execute(sql)
        cur.close()
        conn.close()
        print("  ✓ Views refreshed")
        return 0
    except Exception as e:
        print(f"  ✗ Failed to refresh views: {e}")
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="manage_db",
        description="Database migration CLI for orchestrator (wraps Alembic)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # upgrade
    p = sub.add_parser("upgrade", help="Apply migrations")
    p.add_argument("revision", nargs="?", default="head", help="Target revision (default: head)")
    p.add_argument("--sql", action="store_true", help="Emit SQL only, don't execute")
    p.add_argument("--refresh-views", action="store_true", help="Also refresh DB views after upgrade")
    p.set_defaults(func=cmd_upgrade)

    # downgrade
    p = sub.add_parser("downgrade", help="Roll back migrations")
    p.add_argument("revision", nargs="?", default="-1", help="Target revision (default: -1)")
    p.add_argument("--sql", action="store_true", help="Emit SQL only, don't execute")
    p.set_defaults(func=cmd_downgrade)

    # current
    p = sub.add_parser("current", help="Show current DB revision")
    p.set_defaults(func=cmd_current)

    # history
    p = sub.add_parser("history", help="Show migration history")
    p.set_defaults(func=cmd_history)

    # revision
    p = sub.add_parser("revision", help="Create a new migration")
    p.add_argument("message", help="Short description of the change")
    p.set_defaults(func=cmd_revision)

    # heads
    p = sub.add_parser("heads", help="Show latest migration heads")
    p.set_defaults(func=cmd_heads)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

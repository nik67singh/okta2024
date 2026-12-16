#!/usr/bin/env python3
"""
Load test data (CSV or LangSmith) into the question_bank DB.

Inserts rows into the ``threads`` and ``questions`` tables.
Safe to re-run — existing rows (matched by bot_name + thread_ref + turn_number)
are skipped, not duplicated.

Usage
-----
# From CSV (auto-resolves path from agents_config.json)
python tdi_ai_testing/tools/load_testdata.py --bot=external_cs --env=dev

# Explicit CSV path
python tdi_ai_testing/tools/load_testdata.py --bot=external_cs --env=dev \
    --csv=bot_tests/external_cs/openevals/testdata/dev/okta_support_chatbot_test_dataset.csv

# Source is auto-detected from agents_config.json:
#   - CSV  if  environments.<env>.dataset is set
#   - LangSmith  if  langsmith_dataset is set and no CSV configured
# Override with --source=csv | --source=langsmith if needed.

# Dry-run (print rows, don't write to DB)
python tdi_ai_testing/tools/load_testdata.py --bot=external_cs --env=dev --dry-run
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import defaultdict
from pathlib import Path

# ── project root on path ────────────────────────────────────────────────────
_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT))

from dotenv import load_dotenv
load_dotenv(_REPO_ROOT / "config" / ".env")

from tdi_ai_testing.aws.db_helper import DBContext
from tdi_ai_testing.config.loader import load_agent_config


# ═══════════════════════════════════════════════════════════════════════════════
#  CSV loader
# ═══════════════════════════════════════════════════════════════════════════════

def _load_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return [dict(row) for row in csv.DictReader(fh)]


def _parse_bool(value: str) -> bool:
    return str(value).strip().lower() in ("true", "1", "yes")


# ═══════════════════════════════════════════════════════════════════════════════
#  LangSmith loader
# ═══════════════════════════════════════════════════════════════════════════════

def _load_langsmith(dataset_name: str) -> list[dict[str, str]]:
    """Fetch examples from a LangSmith dataset and normalise to CSV-like rows."""
    try:
        from langsmith import Client
    except ImportError:
        print("ERROR: langsmith not installed.  Run: pip install langsmith")
        sys.exit(1)

    api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
    api_url = os.getenv("LANGCHAIN_ENDPOINT") or os.getenv("LANGSMITH_ENDPOINT")

    client = Client(api_key=api_key, api_url=api_url) if api_url else Client(api_key=api_key)

    print(f"Fetching LangSmith dataset: '{dataset_name}'")
    examples = list(client.list_examples(dataset_name=dataset_name))
    if not examples:
        print(f"WARNING: dataset '{dataset_name}' returned 0 examples.")
        return []

    rows = []
    for idx, ex in enumerate(examples, start=1):
        inp = ex.inputs or {}
        out = ex.outputs or {}
        question = (
            inp.get("input") or inp.get("question") or inp.get("query") or ""
        ).strip()
        reference = (
            out.get("reference_output") or out.get("reference") or
            out.get("expected") or out.get("answer") or ""
        ).strip()
        rows.append({
            "thread_id":             f"LS-{idx:06d}",
            "salesforce_case_id":    "",
            "turn_number":           "1",
            "total_turns_in_thread": "1",
            "topic_category":        (ex.metadata or {}).get("category", ""),
            "input":                 question,
            "reference_output":      reference,
            "is_follow_up":          "False",
        })
    print(f"Fetched {len(rows)} examples from LangSmith.")
    return rows


# ═══════════════════════════════════════════════════════════════════════════════
#  DB queries  (SQLAlchemy :name placeholders)
# ═══════════════════════════════════════════════════════════════════════════════

_FETCH_EXISTING_THREADS = """
SELECT id, thread_ref FROM threads WHERE bot_name = :bot_name
"""

_FETCH_EXISTING_QUESTIONS = """
SELECT q.thread_id, q.turn_number
FROM questions q
JOIN threads t ON q.thread_id = t.id
WHERE t.bot_name = :bot_name
"""

_THREAD_INSERT_BATCH = """
INSERT INTO threads (bot_name, thread_ref, test_type, salesforce_case_id, total_turns)
VALUES (:bot_name, :thread_ref, 'openevals', :salesforce_case_id, :total_turns)
"""

_QUESTION_INSERT = """
INSERT INTO questions (thread_id, turn_number, is_follow_up, category, question, reference_answer)
VALUES (:thread_id, :turn_number, :is_follow_up, :category, :question, :reference_answer)
"""


def _bulk_load(db: DBContext, bot_name: str, rows: list[dict]) -> tuple[int, int, int, int]:
    """
    Load all rows efficiently using two bulk pre-fetches instead of per-row checks.

    Returns (inserted_threads, skipped_threads, inserted_questions, skipped_questions).
    """
    # ── 1. pre-fetch all existing threads for this bot (one query) ────────
    existing_threads: dict[str, int] = {
        r["thread_ref"]: r["id"]
        for r in db.fetch_all(_FETCH_EXISTING_THREADS, {"bot_name": bot_name})
    }

    # ── 2. group CSV rows by thread_id, batch-insert new threads ─────────
    from sqlalchemy import text as _text

    thread_groups: dict[str, list[dict]] = {}
    for row in rows:
        thread_groups.setdefault(row["thread_id"], []).append(row)

    new_thread_params = [
        {
            "bot_name":           bot_name,
            "thread_ref":         tid,
            "salesforce_case_id": (
                t_rows[0].get("salesforce_case_id") or t_rows[0].get("case_id") or ""
            ).strip() or None,
            "total_turns":        int(t_rows[0].get("total_turns_in_thread") or 1),
        }
        for tid, t_rows in thread_groups.items()
        if tid not in existing_threads
    ]

    skipped_threads = len(thread_groups) - len(new_thread_params)

    if new_thread_params:
        # executemany — one network call for all new threads
        db._conn.execute(_text(_THREAD_INSERT_BATCH), new_thread_params)
        # re-fetch to get assigned IDs
        fresh = db.fetch_all(_FETCH_EXISTING_THREADS, {"bot_name": bot_name})
        existing_threads = {r["thread_ref"]: r["id"] for r in fresh}

    inserted_threads = len(new_thread_params)
    print(f"  Threads  inserted={inserted_threads}  skipped={skipped_threads}", flush=True)

    # ── 3. pre-fetch all existing questions for this bot (one query) ──────
    existing_questions: set[tuple[int, int]] = {
        (r["thread_id"], r["turn_number"])
        for r in db.fetch_all(_FETCH_EXISTING_QUESTIONS, {"bot_name": bot_name})
    }

    # ── 4. batch-insert new questions ─────────────────────────────────────
    new_question_params = [
        {
            "thread_id":        existing_threads[row["thread_id"]],
            "turn_number":      int(row.get("turn_number") or 1),
            "is_follow_up":     _parse_bool(row.get("is_follow_up", "False")),
            "category":         (row.get("topic_category") or "").strip() or None,
            "question":         (row.get("input") or "").strip(),
            "reference_answer": (row.get("reference_output") or "").strip() or None,
        }
        for row in rows
        if (existing_threads[row["thread_id"]], int(row.get("turn_number") or 1))
           not in existing_questions
    ]

    skipped_questions = len(rows) - len(new_question_params)
    inserted_questions = len(new_question_params)

    if new_question_params:
        # executemany — one network call for all new questions
        db._conn.execute(_text(_QUESTION_INSERT), new_question_params)

    print(f"  Questions inserted={inserted_questions}  skipped={skipped_questions}", flush=True)

    return inserted_threads, skipped_threads, inserted_questions, skipped_questions


# ═══════════════════════════════════════════════════════════════════════════════
#  Main
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="Load test data from CSV or LangSmith into the question_bank DB."
    )
    parser.add_argument("--bot",     required=True, help="Bot slug (e.g. external_cs)")
    parser.add_argument("--env",     default="dev",  help="Environment: dev|uat|prod")
    parser.add_argument("--source",  default=None,   choices=["csv", "langsmith"],
                        help="Force a source. Omit to auto-detect from agents_config.json "
                             "(CSV if configured, LangSmith fallback).")
    parser.add_argument("--csv",     default=None,
                        help="Explicit CSV path (overrides agents_config resolution)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print rows without writing to DB")
    parser.add_argument("--limit",   default=None, type=int,
                        help="Cap number of rows loaded (e.g. --limit=50 for a quick test)")
    args = parser.parse_args()

    # ── 1. resolve dataset — auto-detect source from agents_config.json ───
    agent_cfg = load_agent_config(args.bot)
    rows: list[dict[str, str]] = []

    # Explicit --csv path always wins
    if args.csv:
        print(f"Reading CSV: {args.csv}")
        rows = _load_csv(Path(args.csv))

    # --source=langsmith forced
    elif args.source == "langsmith":
        dataset_name = agent_cfg.get_langsmith_dataset()
        if not dataset_name:
            print(f"ERROR: no langsmith_dataset configured for bot '{args.bot}' in agents_config.json")
            sys.exit(1)
        rows = _load_langsmith(dataset_name)

    # --source=csv forced
    elif args.source == "csv":
        csv_path = agent_cfg.get_dataset_path(env=args.env, test_type="openevals")
        if not csv_path:
            print(
                f"ERROR: no CSV dataset configured for bot='{args.bot}' env='{args.env}'.\n"
                f"Set environments.{args.env}.dataset in agents_config.json or pass --csv=<path>."
            )
            sys.exit(1)
        print(f"Reading CSV: {csv_path}")
        rows = _load_csv(csv_path)

    # Auto-detect: try CSV first, fall back to LangSmith
    else:
        csv_path = agent_cfg.get_dataset_path(env=args.env, test_type="openevals")
        if csv_path:
            print(f"Auto-detected CSV: {csv_path}")
            rows = _load_csv(csv_path)
        else:
            dataset_name = agent_cfg.get_langsmith_dataset()
            if dataset_name:
                print(f"Auto-detected LangSmith dataset: '{dataset_name}'")
                rows = _load_langsmith(dataset_name)
            else:
                print(
                    f"ERROR: no dataset configured for bot='{args.bot}' env='{args.env}'.\n"
                    f"Set environments.{args.env}.dataset (CSV) or langsmith_dataset "
                    f"in agents_config.json."
                )
                sys.exit(1)

    if not rows:
        print("No rows to load. Exiting.")
        sys.exit(0)

    # ── 2. dry-run: print and exit ─────────────────────────────────────────
    if args.dry_run:
        by_thread: dict[str, list] = defaultdict(list)
        for r in rows:
            by_thread[r.get("thread_id", "?")].append(r)

        print(f"\n{'='*60}")
        print(f"DRY RUN — bot={args.bot}  env={args.env}  rows={len(rows)}")
        print(f"{'='*60}")
        for tid, turns in list(by_thread.items())[:5]:
            print(f"\n  Thread: {tid}  (turns: {len(turns)})")
            for t in turns:
                print(f"    [{t.get('turn_number')}] {t.get('input', '')[:80]}")
        if len(by_thread) > 5:
            print(f"\n  ... and {len(by_thread) - 5} more threads")
        print(f"\nTotal threads : {len(by_thread)}")
        print(f"Total turns   : {len(rows)}")
        return

    # ── 3. write to DB ────────────────────────────────────────────────────
    print(f"\nConnecting to DB...")
    with DBContext() as db:
        ins_t, skip_t, ins_q, skip_q = _bulk_load(db, args.bot, rows)

    print(f"\n{'='*60}")
    print(f"Load complete — bot={args.bot}  env={args.env}")
    print(f"{'='*60}")
    print(f"  Threads   inserted={ins_t}   skipped={skip_t}")
    print(f"  Questions inserted={ins_q}  skipped={skip_q}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()

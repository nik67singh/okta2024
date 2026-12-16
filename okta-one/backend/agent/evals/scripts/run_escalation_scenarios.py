"""
Run all questions in 'Test Scenarios' sheet of Escalation Path Scenarios.xlsx
against the agent via the UI chat path (/langgraph/threads/runs/chat) and write:
  - Col 5  (Actual behavior)   : last AI message content (human-readable)
  - Col 7  (Chat API response) : full JSON response from /runs/chat

NOTE: Use run_escalation_eval.py for the full eval with LangSmith enrichment
and xlsx output. This script is the older, simpler version that writes back
directly into the input xlsx.

Prerequisites:
    1. VPN on.
    2. Get a fresh okta1_session cookie from DevTools → Application → Cookies.
    3. Input xlsx: backend/agent/docs/Escalation Path Scenarios.xlsx must exist.

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    export EVAL_SESSION_COOKIE="<cookie>"
    ./.venv/bin/python evals/scripts/run_escalation_scenarios.py
"""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import openpyxl
from openpyxl.styles import Alignment

XLSX_PATH  = "backend/agent/docs/Escalation Path Scenarios.xlsx"
SHEET_NAME = "Test Scenarios"
COL_QUESTION     = 3
COL_ACTUAL       = 5   # "Actual behavior" — last AI message text
COL_FULL_RESP    = 7   # new column: full JSON from /runs/chat

API_URL    = os.environ.get("EVAL_API_URL", "https://api.one.dev.atko.ai")
API_PREFIX = "/api/v1"
COOKIE     = os.environ.get("EVAL_SESSION_COOKIE", "")

if not COOKIE:
    print("ERROR: EVAL_SESSION_COOKIE is not set.")
    sys.exit(1)

CONCURRENCY = 5
TIMEOUT     = 120.0


def call_agent(question: str) -> tuple[str, str]:
    """Returns (last_ai_message, full_json_str)."""
    cookie_header = f"okta1_session={COOKIE}"
    try:
        resp = requests.post(
            f"{API_URL}{API_PREFIX}/langgraph/threads/runs/chat",
            headers={"Cookie": cookie_header, "Content-Type": "application/json"},
            json={"message": question},
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()

        # Extract last AI message — /runs/chat returns LangGraph state where
        # messages use "type": "ai" (not "role"). final_answer is the cleaner field.
        last_ai = ""
        if isinstance(data, dict):
            last_ai = data.get("final_answer", "")
            if not last_ai:
                messages = data.get("messages", [])
                for msg in reversed(messages):
                    if isinstance(msg, dict) and msg.get("type") == "ai":
                        last_ai = msg.get("content", "")
                        break

        full_json = json.dumps(data, indent=2, ensure_ascii=False)
        return last_ai, full_json

    except Exception as exc:
        err = f"[ERROR: {exc}]"
        return err, err


def run_all(rows: list[tuple[int, str]]) -> dict[int, tuple[str, str]]:
    results: dict[int, tuple[str, str]] = {}
    completed = 0

    with ThreadPoolExecutor(max_workers=CONCURRENCY) as executor:
        future_to_row = {executor.submit(call_agent, q): (i, q) for i, q in rows}
        for future in as_completed(future_to_row):
            row_idx, question = future_to_row[future]
            results[row_idx] = future.result()
            completed += 1
            print(f"  [{completed}/{len(rows)}] row {row_idx}: {question[:60]}...", flush=True)

    return results


def main():
    wb = openpyxl.load_workbook(XLSX_PATH)
    ws = wb[SHEET_NAME]

    # Write header for new column if empty
    if not ws.cell(1, COL_FULL_RESP).value:
        ws.cell(1, COL_FULL_RESP).value = "Chat API response (full JSON)"

    # Collect rows: question present and actual behavior not yet filled (or errored)
    rows = []
    for row_idx in range(2, ws.max_row + 1):
        question = ws.cell(row_idx, COL_QUESTION).value
        existing = ws.cell(row_idx, COL_ACTUAL).value
        if question and (not existing or str(existing).startswith("[ERROR:")):
            rows.append((row_idx, str(question).strip()))

    print(f"Found {len(rows)} rows to run.")
    if not rows:
        print("Nothing to do — 'Actual behavior' column already filled.")
        return

    print(f"Running against {API_URL}/runs/chat with concurrency={CONCURRENCY}...")
    results = run_all(rows)

    wrap = Alignment(wrap_text=True, vertical="top")
    for row_idx, (last_ai, full_json) in results.items():
        c1 = ws.cell(row_idx, COL_ACTUAL, value=last_ai)
        c1.alignment = wrap
        c2 = ws.cell(row_idx, COL_FULL_RESP, value=full_json)
        c2.alignment = wrap

    ws.column_dimensions[openpyxl.utils.get_column_letter(COL_FULL_RESP)].width = 80

    wb.save(XLSX_PATH)
    print(f"\nDone. Written {len(results)} responses to '{XLSX_PATH}'")


if __name__ == "__main__":
    main()

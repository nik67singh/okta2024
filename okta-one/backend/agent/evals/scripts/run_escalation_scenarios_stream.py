"""
Run all questions in 'Test Scenarios' sheet of Escalation Path Scenarios.xlsx
against the agent via the SSE streaming path — exactly what the UI uses:
  POST /langgraph/threads       (create thread)
  POST /langgraph/threads/{id}/runs/stream  (SSE stream, same as browser)

Writes results to a NEW sheet "Stream Results" in the same xlsx:
  Col 1  Scenario
  Col 2  Trigger Keyword(s)
  Col 3  Test Input (question)
  Col 4  Expected Behavior
  Col 5  Final Answer (last AI message)
  Col 6  Skill Routed To
  Col 7  Thread ID
  Col 8  Full SSE Events (JSON array)

NOTE: Use run_escalation_eval.py for the full eval with LangSmith enrichment
and a separate output xlsx. This script writes back into the input xlsx.

Prerequisites:
    1. VPN on.
    2. Get a fresh okta1_session cookie from DevTools → Application → Cookies.
    3. Input xlsx: backend/agent/docs/Escalation Path Scenarios.xlsx must exist.

Usage:
    source backend/agent/docs/newenv.env
    export EVAL_SESSION_COOKIE="<cookie>"
    python3 run_escalation_scenarios_stream.py
"""

import json
import os
import sys

import requests
import openpyxl
from openpyxl.styles import Alignment

XLSX_PATH    = "backend/agent/docs/Escalation Path Scenarios.xlsx"
SRC_SHEET    = "Test Scenarios"
OUT_SHEET    = "Stream Results"

API_URL    = os.environ.get("EVAL_API_URL", "https://api.one.dev.atko.ai")
API_PREFIX = "/api/v1"
COOKIE     = os.environ.get("EVAL_SESSION_COOKIE", "")

if not COOKIE:
    print("ERROR: EVAL_SESSION_COOKIE is not set.")
    sys.exit(1)

CONCURRENCY = 3   # lower — SSE streams hold connections longer
TIMEOUT     = 180.0


def _cookie_header() -> str:
    return f"okta1_session={COOKIE}"


def _create_thread() -> str | None:
    """Create a new thread and return its thread_id."""
    resp = requests.post(
        f"{API_URL}{API_PREFIX}/langgraph/threads",
        headers={"Cookie": _cookie_header(), "Content-Type": "application/json"},
        json={},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    return data.get("thread_id") or data.get("id")


def _stream_run(thread_id: str, question: str) -> tuple[str, str, list[dict]]:
    """
    POST to the SSE stream endpoint and collect all events.
    Returns (last_ai_content, skill_name, list_of_all_events).
    """
    events: list[dict] = []
    last_ai = ""
    skill_name = ""

    with requests.post(
        f"{API_URL}{API_PREFIX}/langgraph/threads/{thread_id}/runs/stream",
        headers={
            "Cookie": _cookie_header(),
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        },
        json={"message": question},
        stream=True,
        timeout=TIMEOUT,
    ) as resp:
        resp.raise_for_status()

        current_event = ""
        data_buf = ""

        for line in resp.iter_lines(decode_unicode=True):
            if line is None:
                continue
            if line.startswith("event: "):
                current_event = line[7:].strip()
                data_buf = ""
            elif line.startswith("data: "):
                data_buf += line[6:]
            elif line == "":
                # End of one SSE message
                if current_event and data_buf:
                    try:
                        parsed = json.loads(data_buf)
                    except json.JSONDecodeError:
                        parsed = data_buf
                    events.append({"event": current_event, "data": parsed})

                    # Extract last AI message and skill from "values" events
                    if current_event == "values" and isinstance(parsed, dict):
                        msgs = parsed.get("messages", [])
                        for msg in reversed(msgs):
                            if isinstance(msg, dict) and msg.get("type") == "ai":
                                last_ai = msg.get("content", "")
                                break
                        if not last_ai:
                            last_ai = parsed.get("final_answer", "")
                        router = parsed.get("router_result") or {}
                        if isinstance(router, dict) and router.get("skill_name"):
                            skill_name = router["skill_name"]

                current_event = ""
                data_buf = ""

    return last_ai, skill_name, events


def call_agent(question: str) -> tuple[str, str, str, str]:
    """Returns (last_ai_message, skill_name, thread_id, full_events_json)."""
    try:
        thread_id = _create_thread()
        if not thread_id:
            return "[ERROR: could not create thread]", "", "", "[]"
        last_ai, skill_name, events = _stream_run(thread_id, question)
        return last_ai, skill_name, thread_id, json.dumps(events, indent=2, ensure_ascii=False)
    except Exception as exc:
        err = f"[ERROR: {exc}]"
        return err, "", "", "[]"


def run_all(rows: list[tuple[int, list]]) -> dict[int, tuple[str, str, str, str]]:
    from concurrent.futures import ThreadPoolExecutor, as_completed
    results: dict[int, tuple[str, str, str, str]] = {}
    completed = 0

    with ThreadPoolExecutor(max_workers=CONCURRENCY) as executor:
        future_to_row = {executor.submit(call_agent, r[1]): r for r in rows}
        for future in as_completed(future_to_row):
            row = future_to_row[future]
            row_idx, question = row[0], row[1]
            results[row_idx] = future.result()
            completed += 1
            print(f"  [{completed}/{len(rows)}] row {row_idx}: {question[:60]}...", flush=True)

    return results


HEADERS = [
    "Scenario", "Trigger Keyword(s)", "Test Input (Employee Question)",
    "Expected Behavior", "Final Answer", "Skill Routed To",
    "Thread ID", "Full SSE Events (JSON)",
]

HEADER_FILL = openpyxl.styles.PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = openpyxl.styles.Font(color="FFFFFF", bold=True, name="Calibri", size=10)
WRAP        = Alignment(wrap_text=True, vertical="top")


def main():
    wb = openpyxl.load_workbook(XLSX_PATH)
    src = wb[SRC_SHEET]

    # Read all source rows (scenario, keyword, question, expected)
    src_rows = []
    for row in src.iter_rows(min_row=2, values_only=True):
        scenario, keyword, question, expected = (row[0], row[1], row[2], row[3])
        if question:
            src_rows.append((scenario, keyword, str(question).strip(), expected))

    print(f"Found {len(src_rows)} questions to run.")

    print(f"Running against {API_URL}/runs/stream with concurrency={CONCURRENCY}...")
    # Pass index alongside row data for result tracking
    indexed = [(i, r[2]) for i, r in enumerate(src_rows)]
    results = run_all(indexed)

    # Create or replace output sheet
    if OUT_SHEET in wb.sheetnames:
        del wb[OUT_SHEET]
    ws = wb.create_sheet(OUT_SHEET)

    # Header row
    for c, h in enumerate(HEADERS, 1):
        cell = ws.cell(1, c, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
    ws.freeze_panes = "A2"

    # Data rows
    for i, (scenario, keyword, question, expected) in enumerate(src_rows):
        r = i + 2
        last_ai, skill, thread_id, events_json = results.get(i, ("", "", "", "[]"))
        row_data = [scenario, keyword, question, expected, last_ai, skill, thread_id, events_json]
        for c, val in enumerate(row_data, 1):
            cell = ws.cell(r, c, value=val)
            cell.alignment = WRAP
            cell.font = openpyxl.styles.Font(name="Calibri", size=9)

    col_widths = {1: 28, 2: 22, 3: 50, 4: 50, 5: 55, 6: 22, 7: 38, 8: 80}
    for col, w in col_widths.items():
        ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = w

    wb.save(XLSX_PATH)
    print(f"\nDone. Sheet '{OUT_SHEET}' written to '{XLSX_PATH}'")


if __name__ == "__main__":
    main()

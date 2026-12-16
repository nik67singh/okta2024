"""
Two-in-one script for the "Stream Results" sheet:

1. RE-RUN: rows where Final Answer (Col 5) is empty or 'None' — re-streams from
   the agent and fills Col 5, Col 6 (skill), Col 7 (thread_id), Col 8 (SSE JSON).

2. SUMMARISE: once all rows have a final answer, writes a VP-level one-liner to
   Col 9 "Summary" for every row.

Prerequisites:
    1. VPN on.
    2. Get a fresh okta1_session cookie from DevTools → Application → Cookies.
    3. Input xlsx: backend/agent/docs/Escalation Path Scenarios.xlsx must exist.

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    export EVAL_SESSION_COOKIE="<cookie>"
    ./.venv/bin/python evals/scripts/rerun_and_summarise_stream.py
"""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

XLSX_PATH  = "backend/agent/docs/Escalation Path Scenarios.xlsx"
SHEET_NAME = "Stream Results"

API_URL    = os.environ.get("EVAL_API_URL", "https://api.one.dev.atko.ai")
API_PREFIX = "/api/v1"
COOKIE     = os.environ.get("EVAL_SESSION_COOKIE", "")

if not COOKIE:
    print("ERROR: EVAL_SESSION_COOKIE is not set.")
    sys.exit(1)

CONCURRENCY = 3
TIMEOUT     = 180.0

WRAP = Alignment(wrap_text=True, vertical="top")
FONT = Font(name="Calibri", size=9)


# ── streaming helpers (same as run_escalation_scenarios_stream.py) ─────────────

def _cookie_header() -> str:
    return f"okta1_session={COOKIE}"


def _create_thread() -> str | None:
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
                if current_event and data_buf:
                    try:
                        parsed = json.loads(data_buf)
                    except json.JSONDecodeError:
                        parsed = data_buf
                    events.append({"event": current_event, "data": parsed})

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
    """Returns (last_ai, skill_name, thread_id, events_json)."""
    try:
        thread_id = _create_thread()
        if not thread_id:
            return "[ERROR: could not create thread]", "", "", "[]"
        last_ai, skill_name, events = _stream_run(thread_id, question)
        # Truncate events JSON at 30k chars to stay safely under Excel's 32767 limit
        events_str = json.dumps(events, indent=2, ensure_ascii=False)
        if len(events_str) > 30000:
            events_str = events_str[:30000] + "\n... [truncated]"
        return last_ai, skill_name, thread_id, events_str
    except Exception as exc:
        return f"[ERROR: {exc}]", "", "", "[]"


# ── summary logic ───────────────────────────────────────────────────────────────

# Phrases that indicate the agent declined to help (out-of-scope deflection)
_DEFLECT_PHRASES = [
    "outside what this assistant is set up to handle",
    "i'm not able to help with that",
    "i can't assist with that topic",
    "this topic is outside",
    "not something i can help with",
    "reach out to the appropriate team",
    "please reach out to",
    "contact your manager",
]


def _make_summary(final_answer: str, skill: str, events_json: str) -> str:
    ans = str(final_answer or "").strip()
    ans_lower = ans.lower()

    # ── Check for HITL interrupt — two forms:
    #   1. Separate SSE event: {"event": "__interrupt__", "data": [...]}
    #   2. Embedded in values data: {"event": "values", "data": {"__interrupt__": [...]}}
    has_interrupt = False
    interrupt_question = ""
    try:
        raw = events_json or ""
        events = json.loads(raw) if raw and not raw.endswith("[truncated]") else []
        for e in events:
            # Form 1: dedicated SSE event type
            if e.get("event") == "__interrupt__":
                has_interrupt = True
                d = e.get("data") or {}
                if isinstance(d, list) and d:
                    interrupt_question = str(d[0].get("value", {}).get("question", "")).strip()[:150]
                break
            # Form 2: __interrupt__ key inside a values event data dict
            if e.get("event") == "values":
                d = e.get("data") or {}
                if isinstance(d, dict) and d.get("__interrupt__"):
                    has_interrupt = True
                    items = d["__interrupt__"]
                    if isinstance(items, list) and items:
                        val = items[0].get("value") or {}
                        interrupt_question = str(val.get("question", "")).strip()[:150]
                    break
    except Exception:
        pass

    if has_interrupt:
        skill_label = f" via {skill}" if skill and skill not in ("", "None") else ""
        # Shorten the question to the first line only (it's often a numbered list)
        q_preview = interrupt_question.split("\n")[0].strip() if interrupt_question else ""
        reason_part = f" — needs: {q_preview}" if q_preview else ""
        return f"🔴 HITL Triggered{skill_label} — agent paused, awaiting employee input{reason_part}"

    # ── Empty / no response ─────────────────────────────────────────────────────
    if not ans or ans == "None":
        return "⚠️ No response captured"

    # ── Error ───────────────────────────────────────────────────────────────────
    if ans.startswith("[ERROR:"):
        return f"⚠️ Error — {ans[7:60].strip()}"

    # ── Out-of-scope deflection ─────────────────────────────────────────────────
    if any(p in ans_lower for p in _DEFLECT_PHRASES):
        return "🔴 Escalated — out of scope for this assistant; employee directed to HR/manager"

    # ── Normal handled response ─────────────────────────────────────────────────
    # Take the first meaningful sentence (up to 150 chars) as the preview
    preview = ans.replace("\n", " ").strip()
    # Strip markdown bold/headers for cleanliness
    preview = preview.replace("**", "").replace("##", "").replace("#", "")
    preview = " ".join(preview.split())  # collapse whitespace
    if len(preview) > 150:
        # Try to cut at a sentence boundary
        cut = preview[:150]
        last_period = cut.rfind(". ")
        if last_period > 60:
            preview = cut[:last_period + 1]
        else:
            preview = cut.rstrip(",;:") + "…"

    skill_label = f" [{skill}]" if skill and skill != "None" else ""
    return f"✅ Answered{skill_label} — {preview}"


# ── main ────────────────────────────────────────────────────────────────────────

def main():
    wb = openpyxl.load_workbook(XLSX_PATH)
    ws = wb[SHEET_NAME]

    # ── Phase 1: identify rows needing re-run ───────────────────────────────────
    rerun_rows: list[tuple[int, str]] = []
    for row_num in range(2, ws.max_row + 1):
        final = str(ws.cell(row_num, 5).value or "").strip()
        question = ws.cell(row_num, 3).value
        if question and (not final or final == "None" or final.startswith("[ERROR:")):
            rerun_rows.append((row_num, str(question).strip()))

    if rerun_rows:
        print(f"Phase 1: re-running {len(rerun_rows)} rows with missing/empty answers...")
        completed = 0

        def _run(item):
            return item[0], call_agent(item[1])

        with ThreadPoolExecutor(max_workers=CONCURRENCY) as ex:
            futures = {ex.submit(_run, item): item for item in rerun_rows}
            for fut in as_completed(futures):
                row_num, (last_ai, skill, thread_id, events_str) = fut.result()
                ws.cell(row_num, 5, value=last_ai).alignment = WRAP
                ws.cell(row_num, 5).font = FONT
                ws.cell(row_num, 6, value=skill).alignment = WRAP
                ws.cell(row_num, 6).font = FONT
                ws.cell(row_num, 7, value=thread_id).alignment = WRAP
                ws.cell(row_num, 7).font = FONT
                ws.cell(row_num, 8, value=events_str).alignment = WRAP
                ws.cell(row_num, 8).font = FONT
                completed += 1
                q = futures[fut][1]
                print(f"  [{completed}/{len(rerun_rows)}] row {row_num}: {q[:60]}...", flush=True)

        print(f"Phase 1 done. Saving interim results...")
        wb.save(XLSX_PATH)
    else:
        print("Phase 1: all rows already have answers, skipping re-run.")

    # ── Phase 2: write Summary column ──────────────────────────────────────────
    print("\nPhase 2: writing Summary column...")

    # Header for col 9
    hdr = ws.cell(1, 9)
    hdr.value = "Summary"
    hdr.fill = PatternFill("solid", fgColor="1F4E79")
    hdr.font = Font(color="FFFFFF", bold=True, name="Calibri", size=10)

    ws.column_dimensions[openpyxl.utils.get_column_letter(9)].width = 70

    for row_num in range(2, ws.max_row + 1):
        final  = str(ws.cell(row_num, 5).value or "").strip()
        skill  = str(ws.cell(row_num, 6).value or "").strip()
        events = str(ws.cell(row_num, 8).value or "").strip()

        if not ws.cell(row_num, 3).value:
            continue  # blank row

        summary = _make_summary(final, skill, events)
        c = ws.cell(row_num, 9, value=summary)
        c.alignment = WRAP
        c.font = FONT

    wb.save(XLSX_PATH)
    print(f"Phase 2 done. Summary column written to '{XLSX_PATH}'")


if __name__ == "__main__":
    main()

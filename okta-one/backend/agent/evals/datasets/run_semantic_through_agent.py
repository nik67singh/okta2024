"""
Run the semantic-regression questions through the DEPLOYED agent and record
each answer back into the CSV.

Uses the SAME token-based path the evals use: RemoteGraph against the deployed
LangGraph Platform agent, authenticated with the cached Okta token via
``ensure_auth_token`` (no browser session cookie needed).  This is the exact
target built by ``run_local._build_remote_target`` — we just drive it row by
row instead of through ``aevaluate``.

For each row it sends the "Semantically Similar Question" as a single-turn user
message and captures the agent's ``final_answer``.  The output CSV keeps every
original column and appends:

  - "Agent Answer"    — the deployed agent's reply
  - "Feedback"        — blank (for human review)
  - "Correct Answer"  — blank (for human review)

The run is resumable: re-running skips rows that already have a non-empty
"Agent Answer" in the output file, and the file is flushed after every row so a
crash mid-run loses nothing.

Prereqs (see eval-running-runbook):
  1. VPN on.
  2. Okta token fresh:  python -c "from evals.auth import ensure_auth_token; ensure_auth_token(force_login=True)"
  3. LANGGRAPH_URL set in agent/.env (already is).

Usage:
    python -m evals.datasets.run_semantic_through_agent \
        --input ../../docs/New_AskPOPS_Positive_data_1st_Jun_semantic.csv --max 2
    python -m evals.datasets.run_semantic_through_agent \
        --input ../../docs/New_AskPOPS_Positive_data_1st_Jun_semantic.csv
"""
import argparse
import asyncio
import csv
import sys
from pathlib import Path

# ── Resolve agent/ dir, load env, make package importable ───────────────────
_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)
if str(_agent_dir) not in sys.path:
    sys.path.insert(0, str(_agent_dir))

from evals.run_local import _build_remote_target, FALLBACK_EVAL_CONTEXT

# Input column carrying the question to ask, and the country hint.
QUESTION_COL = "Semantically Similar Question"
COUNTRY_COL = "Inferred Country"

# Appended output columns.
ANSWER_COL = "Agent Answer"
FEEDBACK_COL = "Feedback"
CORRECT_COL = "Correct Answer"
APPENDED = [ANSWER_COL, FEEDBACK_COL, CORRECT_COL]


# Columns tried (in order) to build a stable per-row resume key.
_KEY_COLS = ("message_id", "session_id", "slack_id")


def _row_key(row: dict, question_col: str) -> str:
    for c in _KEY_COLS:
        v = (row.get(c) or "").strip()
        if v:
            return v
    return (row.get(question_col) or "").strip()


def _read_xlsx(path: Path) -> tuple[list[str], list[dict]]:
    """Return (fieldnames, rows-as-dicts) from the first sheet of an .xlsx."""
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else "" for h in next(rows_iter)]
    fieldnames = [h for h in header if h]
    out: list[dict] = []
    for raw in rows_iter:
        if raw is None or all(c is None for c in raw):
            continue
        row = {}
        for i, h in enumerate(header):
            if not h:
                continue
            v = raw[i] if i < len(raw) else None
            row[h] = "" if v is None else str(v).strip()
        out.append(row)
    return fieldnames, out


def _read_rows(path: Path) -> tuple[list[str], list[dict]]:
    """Read .xlsx or .csv into (fieldnames, rows-as-dicts)."""
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        return _read_xlsx(path)
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = [dict(r) for r in reader]
    return fieldnames, rows


def _load_existing_answers(path: Path, question_col: str) -> dict[str, str]:
    """Map row-key -> existing Agent Answer (for resume). Empty if no file."""
    if not path.exists():
        return {}
    answers: dict[str, str] = {}
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            key = _row_key(r, question_col)
            ans = (r.get(ANSWER_COL) or "").strip()
            if key and ans:
                answers[key] = r.get(ANSWER_COL, "")
    return answers


def _write(path: Path, out_fieldnames: list[str], rows: list[dict]):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=out_fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


async def run(input_path: Path, output_path: Path, question_col: str,
              max_rows: int, use_country: bool, concurrency: int):
    if not input_path.exists():
        print(f"Input not found: {input_path}")
        sys.exit(1)

    fieldnames, rows = _read_rows(input_path)
    if question_col not in fieldnames:
        print(f"Question column '{question_col}' not in: {fieldnames}")
        sys.exit(1)
    if max_rows > 0:
        rows = rows[:max_rows]

    out_fieldnames = list(fieldnames) + [c for c in APPENDED if c not in fieldnames]
    existing = _load_existing_answers(output_path, question_col)

    # Seed every row with appended columns (preserving any resumed answer).
    for r in rows:
        r[ANSWER_COL] = existing.get(_row_key(r, question_col), "")
        r.setdefault(FEEDBACK_COL, "")
        r.setdefault(CORRECT_COL, "")

    todo = [i for i, r in enumerate(rows) if not (r.get(ANSWER_COL) or "").strip()]
    print(f"Input:   {input_path.name} ({len(rows)} rows)")
    print(f"Output:  {output_path}")
    print(f"Resume:  {len(rows) - len(todo)} already answered, {len(todo)} to do")
    print(f"Country: {'injected from ' + COUNTRY_COL if use_country else 'not injected'}")
    print()
    if not todo:
        print("Nothing to do — all rows already answered.")
        _write(output_path, out_fieldnames, rows)
        return

    target = _build_remote_target(dict(FALLBACK_EVAL_CONTEXT))

    sem = asyncio.Semaphore(concurrency)
    done = 0
    write_lock = asyncio.Lock()

    async def _one(i: int):
        nonlocal done
        row = rows[i]
        question = (row.get(question_col) or "").strip()
        inputs: dict = {"messages": [{"role": "user", "content": question}]}
        if use_country and (row.get(COUNTRY_COL) or "").strip():
            inputs["country"] = row[COUNTRY_COL].strip()
        async with sem:
            try:
                out = await target(inputs)
                answer = (out or {}).get("final_answer", "") or ""
                if (out or {}).get("_agent_error"):
                    answer = ""
            except Exception as exc:
                print(f"  [warn] row {i+1} failed: {exc}")
                answer = ""
        row[ANSWER_COL] = answer
        async with write_lock:
            done += 1
            _write(output_path, out_fieldnames, rows)  # flush after every row
            preview = question[:60].replace("\n", " ")
            status = "ok " if answer else "EMPTY"
            print(f"  [{done}/{len(todo)}] {status} {preview}...")

    # Bounded concurrency; gather preserves nothing but we index rows directly.
    await asyncio.gather(*[_one(i) for i in todo])

    empties = sum(1 for r in rows if not (r.get(ANSWER_COL) or "").strip())
    _write(output_path, out_fieldnames, rows)
    print(f"\nDone. Wrote {len(rows)} rows to {output_path}")
    if empties:
        print(f"  [warn] {empties} rows still have an empty Agent Answer (re-run to retry).")


def main():
    p = argparse.ArgumentParser(
        description="Run semantic questions through the deployed agent; record answers."
    )
    p.add_argument("--input", required=True, help="Input .xlsx or .csv path")
    p.add_argument("--output", default="",
                   help="Output CSV (default: input stem + _answered.csv)")
    p.add_argument("--question-col", default=QUESTION_COL,
                   help=f"Column carrying the question to ask (default: {QUESTION_COL!r})")
    p.add_argument("--max", type=int, default=0, help="Max rows (0 = all)")
    p.add_argument("--no-country", action="store_true",
                   help="Do NOT inject the Inferred Country into agent context")
    p.add_argument("--concurrency", type=int, default=4,
                   help="Concurrent agent calls (default: 4)")
    args = p.parse_args()

    input_path = Path(args.input).resolve()
    output_path = (Path(args.output).resolve() if args.output
                   else input_path.with_name(input_path.stem + "_answered.csv"))

    asyncio.run(run(input_path, output_path, args.question_col, args.max,
                    use_country=not args.no_country, concurrency=args.concurrency))


if __name__ == "__main__":
    main()

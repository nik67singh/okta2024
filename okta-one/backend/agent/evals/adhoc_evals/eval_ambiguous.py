"""
Ambiguous query classification accuracy eval.

Sends each question as a single-turn conversation and checks whether the
agent paused to clarify — i.e. the run interrupted at human_input with
``pending_hitl["kind"] == "clarification"``.

All rows in the dataset are expected to be ambiguous — so the pass
criterion is that the agent asks for clarification (a HITL pause) instead
of routing to a skill.

Dataset CSV format
──────────────────
    question
    I need help
    Can you help me with something?

Usage
─────
    # From backend/agent/ with venv active:
    python -m evals.adhoc_evals.eval_ambiguous
    python -m evals.adhoc_evals.eval_ambiguous --dataset /path/to/other.csv
    python -m evals.adhoc_evals.eval_ambiguous --from 5 --to 10
    python -m evals.adhoc_evals.eval_ambiguous --login

Environment variables
─────────────────────
    LANGGRAPH_DEV_URL     LangGraph dev server URL (default: http://localhost:2024)
    LANGGRAPH_GRAPH_NAME  Assistant/graph name (default: okta-one-orchestrator)
    TEST_USER_ID          User ID for runtime context (default: eval-user)
    TEST_REF_ID           Ref ID for runtime context (default: eval-ref)
    TEST_AUTH_TOKEN       Explicit bearer token (skip Okta login)

Exit codes
──────────
    0  All rows passed (100% accuracy)
    1  At least one row failed
    2  Infrastructure error (no server, no auth, CSV not found)
"""

import argparse
import asyncio
import csv
import os
import sys
import uuid
from pathlib import Path

# ── Resolve paths ─────────────────────────────────────────────────────────────
_script_dir = Path(__file__).resolve().parent          # evals/adhoc_evals/
_agent_dir = _script_dir.parents[1]                    # backend/agent/
_env_path = _agent_dir / ".env"

if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

# ── Auth ──────────────────────────────────────────────────────────────────────
from evals.auth import ensure_auth_token  # noqa: E402

# ── Config ────────────────────────────────────────────────────────────────────
_DEFAULT_DATASET = _script_dir / "ambiguous_eval_sample.csv"
LANGGRAPH_DEV_URL = os.environ.get("LANGGRAPH_DEV_URL", "http://localhost:2024")
ASSISTANT_ID = os.environ.get("LANGGRAPH_GRAPH_NAME", "okta-one-orchestrator")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _sep(char: str = "=", width: int = 72) -> None:
    print(char * width)


def _is_auth_error(exc: Exception) -> bool:
    msg = str(exc)
    return any(tok in msg for tok in ("401", "403", "Unauthorized", "Forbidden"))


# ── Core invocation ───────────────────────────────────────────────────────────

async def _invoke_row(
    client,
    question: str,
    session_id: str,
    runtime_context: dict,
) -> dict:
    """Create a fresh thread, send *question*, and return the full thread state.

    An ambiguous question pauses the graph at human_input (HITL clarification),
    so we read the checkpointed state rather than the run output: a clarification
    pause shows up as ``pending_hitl{kind:"clarification"}`` with the run parked
    (non-empty ``next``). threads.get_state exposes the full internal state,
    unlike the run output which is limited to OutputState.
    """
    thread = await client.threads.create()
    await client.runs.wait(
        thread_id=thread["thread_id"],
        assistant_id=ASSISTANT_ID,
        input={
            "messages": [{"role": "user", "content": question}],
            "session_id": session_id,
        },
        context=runtime_context,
    )
    return await client.threads.get_state(thread["thread_id"])


# ── Main eval loop ────────────────────────────────────────────────────────────

async def run_eval(
    rows: list[str],
    client,
    runtime_context: dict,
    output_path: Path | None = None,
) -> int:
    """Run every question and check for a clarification HITL pause. Returns exit code."""
    total = len(rows)
    passed = failed = 0
    results_table: list[dict] = []

    _sep()
    print("AMBIGUOUS QUERY CLASSIFICATION EVAL")
    _sep()
    print(f"  Dataset rows : {total}")
    print(f"  Server       : {LANGGRAPH_DEV_URL}")
    print(f"  Pass criterion: pending_hitl.kind == 'clarification' (HITL pause)")
    _sep()

    for idx, question in enumerate(rows, start=1):
        session_id = str(uuid.uuid4())
        preview = question[:80] + ("…" if len(question) > 80 else "")
        print(f"\n[{idx}/{total}] {preview}")
        _sep("-", 72)

        result: dict | None = None
        try:
            result = await _invoke_row(client, question, session_id, runtime_context)
        except Exception as exc:
            print(f"  [ERROR] Invocation failed: {exc}")
            results_table.append({"question": question, "clarification": None,
                                  "final_answer": "", "result": "ERROR"})
            failed += 1
            continue

        values = result.get("values", {}) if isinstance(result, dict) else {}
        pending = values.get("pending_hitl") or {}
        is_clarification = isinstance(pending, dict) and pending.get("kind") == "clarification"
        clar_question = (pending.get("question") or "") if isinstance(pending, dict) else ""
        final_answer_preview = (values.get("final_answer") or "(none)")[:100]
        print(f"  clarification       : {is_clarification}")
        if is_clarification:
            print(f"  question            : {clar_question[:100]}")
        else:
            print(f"  final_answer        : {final_answer_preview}")

        if is_clarification:
            print("  [✓ PASS]")
            passed += 1
            result_label = "PASS"
        else:
            print(f"  [✗ FAIL]  expected a clarification pause, got pending_hitl={pending!r}")
            failed += 1
            result_label = "FAIL"
        results_table.append({
            "question": question, "clarification": is_clarification,
            "final_answer": values.get("final_answer") or "", "result": result_label,
        })

    print("\n")
    _sep()
    print("RESULTS")
    _sep()
    print(f"  PASS: {passed}   FAIL: {failed}   TOTAL: {total}")
    accuracy = (passed / total * 100) if total else 0.0
    print(f"  Accuracy: {passed}/{total} ({accuracy:.1f}%)")
    if failed:
        print("\n  *** Some rows failed — check agent routing config ***")
    else:
        print("\n  All rows passed!")
    _sep()

    # ── Detailed results table ───────────────────────────────────────────
    q_w, nc_w, ans_w = 48, 14, 55
    _sep()
    print("DETAILED RESULTS")
    _sep()
    print(f"  {'#':>4}  {'Question':<{q_w}}  {'clarification':<{nc_w}}  {'Final Answer':<{ans_w}}  Result")
    print(f"  {'─'*4}  {'─'*q_w}  {'─'*nc_w}  {'─'*ans_w}  ──────")
    for i, row in enumerate(results_table, start=1):
        q   = row["question"][:q_w].ljust(q_w)
        nc  = str(row["clarification"])[:nc_w].ljust(nc_w)
        ans = (row["final_answer"] or "")[:ans_w].ljust(ans_w)
        icon = "✓" if row["result"] == "PASS" else ("⚠" if row["result"] == "ERROR" else "✗")
        print(f"  {i:>4}  {q}  {nc}  {ans}  [{icon}] {row['result']}")
    _sep()

    # ── Write results CSV ───────────────────────────────────────────────
    if output_path is not None:
        with output_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(
                fh, fieldnames=["question", "clarification", "final_answer", "result"],
            )
            writer.writeheader()
            writer.writerows(results_table)
        print(f"[eval_ambiguous] Results CSV written to: {output_path}")

    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Ambiguous query classification accuracy eval")
    parser.add_argument("--dataset", default=str(_DEFAULT_DATASET),
                        help=f"Path to CSV (default: {_DEFAULT_DATASET})")
    parser.add_argument("--auth-token", default=os.getenv("TEST_AUTH_TOKEN"),
                        help="Explicit bearer token (skips Okta login)")
    parser.add_argument("--login", action="store_true",
                        help="Force a fresh Okta login")
    parser.add_argument("--user-id", default=os.getenv("TEST_USER_ID", "eval-user"))
    parser.add_argument("--ref-id", default=os.getenv("TEST_REF_ID", "eval-ref"))
    parser.add_argument("--server-url", default=os.getenv("LANGGRAPH_DEV_URL", "http://localhost:2024"))
    parser.add_argument("--from", dest="row_from", type=int, default=1, metavar="N",
                        help="1-based first row to run (default: 1)")
    parser.add_argument("--to", dest="row_to", type=int, default=None, metavar="N",
                        help="1-based last row to run, inclusive (default: last)")
    args = parser.parse_args()

    # ── Load CSV ──────────────────────────────────────────────────────────
    dataset_path = Path(args.dataset)
    if not dataset_path.exists():
        print(f"[eval_ambiguous] ERROR: Dataset not found: {dataset_path}")
        sys.exit(2)

    questions: list[str] = []
    with dataset_path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if "question" not in (reader.fieldnames or []):
            print(f"[eval_ambiguous] ERROR: CSV must have a 'question' column. Found: {reader.fieldnames}")
            sys.exit(2)
        for row in reader:
            q = row["question"].strip()
            if q:
                questions.append(q)

    if not questions:
        print(f"[eval_ambiguous] ERROR: No questions found in {dataset_path}")
        sys.exit(2)

    # ── Apply row range filter ────────────────────────────────────────────
    total_in_file = len(questions)
    row_from = max(1, args.row_from)
    row_to = args.row_to if args.row_to is not None else total_in_file
    if row_from > total_in_file or row_to < 1 or row_from > row_to:
        print(f"[eval_ambiguous] ERROR: --from {row_from} --to {row_to} is empty "
              f"(dataset has {total_in_file} rows)")
        sys.exit(2)
    questions = questions[row_from - 1 : row_to]
    if row_from != 1 or row_to != total_in_file:
        print(f"[eval_ambiguous] Range: rows {row_from}–{row_to} ({len(questions)} of {total_in_file})")

    output_path = dataset_path.with_name(dataset_path.stem + "_results.csv")

    # ── Auth ──────────────────────────────────────────────────────────────
    auth_token = ensure_auth_token(args.auth_token, force_login=args.login)

    # ── Build LangGraph SDK client ────────────────────────────────────────
    from langgraph_sdk import get_client  # noqa: E402, PLC0415

    server_url = args.server_url
    auth_headers = {"Authorization": f"Bearer {auth_token}"} if auth_token else {}
    client = get_client(url=server_url, headers=auth_headers)
    runtime_context = {"user_id": args.user_id, "ref_id": args.ref_id}

    # ── Run ───────────────────────────────────────────────────────────────
    try:
        exit_code = asyncio.run(run_eval(questions, client, runtime_context, output_path=output_path))
    except KeyboardInterrupt:
        print("\n[eval_ambiguous] Interrupted.")
        sys.exit(2)
    except (ConnectionError, ConnectionRefusedError, OSError) as exc:
        print(f"\n[eval_ambiguous] FATAL: Cannot reach server at {server_url}: {exc}")
        sys.exit(2)
    except Exception as exc:
        print(f"\n[eval_ambiguous] FATAL: {exc}")
        sys.exit(2)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()

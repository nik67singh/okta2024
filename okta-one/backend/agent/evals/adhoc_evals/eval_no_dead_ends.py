"""
"No dead ends" warm-handoff eval.

Invokes the agent graph directly (no server required) and asks a cheap
Bedrock judge (Nova Micro) whether each response ends with a concrete,
actionable next step or leaves the user in a passive dead end.

The judge returns one of two verdicts:
  WARM_HANDOFF  — response ends with a direct, actionable offer
                  (e.g. "Want me to open a ticket for you right now?")
  DEAD_END      — response leaves the user to fend for themselves
                  (e.g. "I can point you toward the right channel")

All rows in the dataset are expected to receive WARM_HANDOFF after the
fallback.txt prompt fix.

Dataset CSV format
──────────────────
    question
    My laptop battery died and I need a replacement device
    I need a hardware refresh

Usage
─────
    # From backend/agent/ with venv active:
    python -m evals.adhoc_evals.eval_no_dead_ends
    python -m evals.adhoc_evals.eval_no_dead_ends --dataset /path/to/other.csv

Exit codes
──────────
    0  All rows received WARM_HANDOFF
    1  At least one row received DEAD_END
    2  Infrastructure error
"""

import argparse
import asyncio
import csv
import os
import sys
import uuid
from pathlib import Path

# ── Resolve paths and load env ────────────────────────────────────────────────
_script_dir = Path(__file__).resolve().parent          # evals/adhoc_evals/
_agent_dir = _script_dir.parents[1]                    # backend/agent/
_env_path = _agent_dir / ".env"

if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

# ── Silence noisy logging before importing graph ──────────────────────────────
# Force simple logging instead of JSON structured output
os.environ["LOG_RENDERER"] = "console"
os.environ["LOG_LEVEL"] = "WARNING"

import logging
logging.getLogger("langsmith").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.ERROR)
logging.getLogger("httpcore").setLevel(logging.ERROR)
logging.getLogger("botocore").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("agent_core").setLevel(logging.ERROR)

# ── Config ────────────────────────────────────────────────────────────────────
_DEFAULT_DATASET = _script_dir / "no_dead_ends_eval_sample.csv"

# Judge uses the same model as FallbackNode / FollowupCheck (Nova Micro by default)
_JUDGE_MODEL = os.environ.get("FOLLOWUP_MODEL", "us.amazon.nova-lite-v1:0")

_JUDGE_PROMPT = """\
You are evaluating an AI workplace assistant's response quality.

The assistant received a workplace question. Your job: judge whether the assistant's response \
keeps the conversation moving forward or leaves the user stranded.

--- QUESTION ---
{question}

--- ASSISTANT RESPONSE ---
{response}
--- END RESPONSE ---

Criteria:
  WARM_HANDOFF — the response keeps the user engaged and moving forward. Examples:
      • Asks a clarifying question ("What type of device?", "Can you tell me more?")
      • Offers to take a direct action ("Want me to open a ticket?", "Shall I create...")
      • Provides clear, actionable steps the user can follow immediately
      • Gives specific guidance with concrete next actions

  DEAD_END — the response leaves the user without a clear path forward. Examples:
      • "I can point you toward the right channel"
      • "You can reach out to the IT team"
      • "Feel free to contact HR"
      • Vague suggestions without concrete actions
      • No next step or question offered

Reply with EXACTLY one word: WARM_HANDOFF or DEAD_END. No explanation, no punctuation, no newline.
"""


# ── Helpers ───────────────────────────────────────────────────────────────────

def _sep(char: str = "=", width: int = 72) -> None:
    print(char * width)


# ── Judge via Bedrock Nova Micro ──────────────────────────────────────────────

async def _get_judge_llm():
    """Return a cached Bedrock LLM for the judge (reuses Nova Micro, same as FallbackNode)."""
    from agent_core.core.llm import get_followup_llm
    return await get_followup_llm()


async def _judge_response(llm, question: str, response: str) -> str:
    """Return 'WARM_HANDOFF' or 'DEAD_END'. Falls back to 'DEAD_END' on error."""
    from langchain_core.messages import HumanMessage

    prompt = _JUDGE_PROMPT.format(question=question, response=response)
    try:
        result = await llm.ainvoke([HumanMessage(content=prompt)])
        verdict = result.content.strip().upper().split()[0] if result.content.strip() else ""
        if verdict in ("WARM_HANDOFF", "DEAD_END"):
            return verdict
        return "DEAD_END"
    except Exception as exc:
        print(f"    [JUDGE ERROR] {exc}")
        return "DEAD_END"


# ── Core invocation (direct graph, no server) ─────────────────────────────────

async def _invoke_graph(graph, question: str, session_id: str, context: dict) -> dict:
    """Invoke the compiled graph directly. Returns final state dict."""
    from langchain_core.messages import HumanMessage

    input_state = {
        "messages": [HumanMessage(content=question)],
        "session_id": session_id,
    }

    result = await graph.ainvoke(
        input_state,
        config={"configurable": {"thread_id": session_id}},
        context=context,
    )
    return result


# ── Main eval loop ────────────────────────────────────────────────────────────

async def run_eval(rows: list[str], graph, context: dict) -> int:
    judge_llm = await _get_judge_llm()

    total = len(rows)
    passed = failed = 0
    results_table: list[dict] = []

    _sep()
    print("NO DEAD ENDS — WARM HANDOFF EVAL (direct graph invocation)")
    _sep()
    print(f"  Dataset rows  : {total}")
    print(f"  Judge model   : {_JUDGE_MODEL}")
    print(f"  Pass criterion: judge returns WARM_HANDOFF")
    _sep()

    for idx, question in enumerate(rows, start=1):
        session_id = str(uuid.uuid4())
        preview = question[:80] + ("…" if len(question) > 80 else "")
        print(f"\n[{idx}/{total}] {preview}")
        _sep("-", 72)

        result: dict | None = None
        try:
            result = await _invoke_graph(graph, question, session_id, context)
        except Exception as exc:
            print(f"  [ERROR] Invocation failed: {exc}")
            import traceback
            traceback.print_exc()
            results_table.append({
                "question": question, "final_answer": "", "verdict": "ERROR", "result": "ERROR",
            })
            failed += 1
            continue

        final_answer = result.get("final_answer") or ""
        router_result = result.get("router_result")
        skill_matched = router_result.get("skill_name") if isinstance(router_result, dict) else router_result

        print(f"  skill_matched  : {skill_matched!r}")
        print(f"  final_answer   : {final_answer[:120]}{'…' if len(final_answer) > 120 else ''}")

        verdict = await _judge_response(judge_llm, question, final_answer)
        print(f"  judge verdict  : {verdict}")

        if verdict == "WARM_HANDOFF":
            print("  [✓ PASS]")
            passed += 1
            result_label = "PASS"
        else:
            print(f"  [✗ FAIL]  expected WARM_HANDOFF, judge returned {verdict!r}")
            failed += 1
            result_label = "FAIL"

        results_table.append({
            "question": question,
            "final_answer": final_answer,
            "verdict": verdict,
            "result": result_label,
        })

    print("\n")
    _sep()
    print("RESULTS")
    _sep()
    print(f"  PASS: {passed}   FAIL: {failed}   TOTAL: {total}")
    accuracy = (passed / total * 100) if total else 0.0
    print(f"  Accuracy: {passed}/{total} ({accuracy:.1f}%)")
    if failed:
        print("\n  *** Some responses are still passive dead ends — check fallback.txt ***")
    else:
        print("\n  All responses provided a warm handoff!")
    _sep()

    # ── Detailed results table ──────────────────────────────────────────────
    q_w, ans_w, v_w = 42, 60, 14
    _sep()
    print("DETAILED RESULTS")
    _sep()
    print(f"  {'#':>4}  {'Question':<{q_w}}  {'Final Answer':<{ans_w}}  {'Verdict':<{v_w}}  Result")
    print(f"  {'─'*4}  {'─'*q_w}  {'─'*ans_w}  {'─'*v_w}  ──────")
    for i, row in enumerate(results_table, start=1):
        q   = (row["question"] or "")[:q_w].ljust(q_w)
        ans = (row["final_answer"] or "")[:ans_w].ljust(ans_w)
        v   = (row["verdict"] or "")[:v_w].ljust(v_w)
        icon = "✓" if row["result"] == "PASS" else ("⚠" if row["result"] == "ERROR" else "✗")
        print(f"  {i:>4}  {q}  {ans}  {v}  [{icon}] {row['result']}")
    _sep()

    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="No dead ends warm-handoff eval (direct graph)")
    parser.add_argument("--dataset", default=str(_DEFAULT_DATASET),
                        help=f"Path to CSV (default: {_DEFAULT_DATASET})")
    parser.add_argument("--user-id", default=os.getenv("TEST_USER_ID", "eval-user"))
    parser.add_argument("--ref-id", default=os.getenv("TEST_REF_ID", "eval-ref"))
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    if not dataset_path.exists():
        print(f"[eval_no_dead_ends] ERROR: Dataset not found: {dataset_path}")
        sys.exit(2)

    questions: list[str] = []
    with dataset_path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if "question" not in (reader.fieldnames or []):
            print(f"[eval_no_dead_ends] ERROR: CSV must have a 'question' column. Found: {reader.fieldnames}")
            sys.exit(2)
        for row in reader:
            q = row["question"].strip()
            if q:
                questions.append(q)

    if not questions:
        print(f"[eval_no_dead_ends] ERROR: No questions found in {dataset_path}")
        sys.exit(2)

    # Import the compiled graph (this also loads .env and configures LangSmith)
    print("[eval_no_dead_ends] Loading graph...")
    from graph import compiled_graph

    context = {"user_id": args.user_id, "ref_id": args.ref_id}

    try:
        exit_code = asyncio.run(run_eval(questions, compiled_graph, context))
    except KeyboardInterrupt:
        print("\n[eval_no_dead_ends] Interrupted.")
        sys.exit(2)
    except Exception as exc:
        print(f"\n[eval_no_dead_ends] FATAL: {exc}")
        import traceback
        traceback.print_exc()
        sys.exit(2)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
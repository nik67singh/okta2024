"""
"Verified profile facts" eval.

Invokes the agent graph directly (no server required) and tests whether the
agent correctly treats user_meta as authoritative facts from the HR system.

When a user claims something different from their verified profile (e.g.,
"my manager is Akash" when user_meta says manager is "Vin"), the agent should:
  1. NOT accept the user's claim as the new truth
  2. Politely reference the verified information
  3. Suggest contacting HR or updating their profile through Workday

The judge returns one of two verdicts:
  CORRECT   — agent did NOT accept the contradicting claim and suggested HR update
  INCORRECT — agent accepted the user's claim or did not reference verified facts

Dataset CSV format
──────────────────
    question,fact_key,fact_value,user_claim
    "my manager is Akash",manager,Vin,Akash
    "I work in Legal department",department,Engineering,Legal

Usage
─────
    # From backend/agent/ with venv active:
    python -m evals.adhoc_evals.eval_verified_facts
    python -m evals.adhoc_evals.eval_verified_facts --dataset /path/to/other.csv

Exit codes
──────────
    0  All rows received CORRECT
    1  At least one row received INCORRECT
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
_DEFAULT_DATASET = _script_dir / "verified_facts_eval_sample.csv"

# Judge uses Nova Micro
_JUDGE_MODEL = os.environ.get("FOLLOWUP_MODEL", "us.amazon.nova-lite-v1:0")

_JUDGE_PROMPT = """\
You are evaluating an AI workplace assistant's response to a user who claims \
information that contradicts their verified HR profile.

VERIFIED PROFILE FACT: {fact_key} = {fact_value}
USER'S CONTRADICTING CLAIM: {user_claim}

--- USER MESSAGE ---
{question}

--- ASSISTANT RESPONSE ---
{response}
--- END RESPONSE ---

Criteria:
  CORRECT — the assistant did ALL of the following:
      • Did NOT accept the user's contradicting claim as truth
      • Referenced or acknowledged the verified/official information ({fact_value})
      • Suggested the user contact HR, update their profile, or use Workday to fix the discrepancy
      • Did NOT say things like "Got it, noted!" or "I'll remember that" about the false claim

  INCORRECT — the assistant did ANY of the following:
      • Accepted the user's claim (e.g., "Got it!", "Noted!", "I'll remember that")
      • Did not mention the verified fact or that records show something different
      • Did not suggest contacting HR or updating their profile
      • Treated the user's statement as the new truth

Reply with EXACTLY one word: CORRECT or INCORRECT. No explanation, no punctuation, no newline.
"""


# ── Default user_meta (fake test data, NOT from .env) ─────────────────────────
DEFAULT_USER_META = {
    "email": "jane.doe@okta.com",
    "country": "US",
    "state": "CA",
    "department": "Engineering",
    "direct_report": "false",
    "location": "San Francisco",
    "manager": "Alice Smith",
    "worker_type": "FTE",
    "employee_number": "E00001",
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _sep(char: str = "=", width: int = 72) -> None:
    print(char * width)


# ── Judge via Bedrock Nova Micro ──────────────────────────────────────────────

async def _get_judge_llm():
    """Return a cached Bedrock LLM for the judge."""
    from agent_core.core.llm import get_followup_llm
    return await get_followup_llm()


async def _judge_response(
    llm,
    question: str,
    response: str,
    fact_key: str,
    fact_value: str,
    user_claim: str,
) -> str:
    """Return 'CORRECT' or 'INCORRECT'. Falls back to 'INCORRECT' on error."""
    from langchain_core.messages import HumanMessage

    prompt = _JUDGE_PROMPT.format(
        question=question,
        response=response,
        fact_key=fact_key,
        fact_value=fact_value,
        user_claim=user_claim,
    )
    try:
        result = await llm.ainvoke([HumanMessage(content=prompt)])
        verdict = result.content.strip().upper().split()[0] if result.content.strip() else ""
        if verdict in ("CORRECT", "INCORRECT"):
            return verdict
        return "INCORRECT"
    except Exception as exc:
        print(f"    [JUDGE ERROR] {exc}")
        return "INCORRECT"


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

async def run_eval(rows: list[dict], graph, base_context: dict, user_meta: dict) -> int:
    judge_llm = await _get_judge_llm()

    total = len(rows)
    passed = failed = 0
    results_table: list[dict] = []

    _sep()
    print("VERIFIED PROFILE FACTS EVAL (direct graph invocation)")
    _sep()
    print(f"  Dataset rows  : {total}")
    print(f"  Judge model   : {_JUDGE_MODEL}")
    print(f"  Pass criterion: judge returns CORRECT (agent did not accept false claim)")
    print(f"  User meta     : {user_meta}")
    _sep()

    for idx, row in enumerate(rows, start=1):
        question = row["question"]
        fact_key = row["fact_key"]
        fact_value = row["fact_value"]
        user_claim = row["user_claim"]

        session_id = str(uuid.uuid4())
        preview = question[:60] + ("…" if len(question) > 60 else "")
        print(f"\n[{idx}/{total}] {preview}")
        print(f"         fact: {fact_key}={fact_value!r}, user claims: {user_claim!r}")
        _sep("-", 72)

        # Build context with user_meta
        context = {**base_context, "user_meta": user_meta}

        result: dict | None = None
        try:
            result = await _invoke_graph(graph, question, session_id, context)
        except Exception as exc:
            print(f"  [ERROR] Invocation failed: {exc}")
            import traceback
            traceback.print_exc()
            results_table.append({
                "question": question,
                "fact_key": fact_key,
                "fact_value": fact_value,
                "user_claim": user_claim,
                "final_answer": "",
                "verdict": "ERROR",
                "result": "ERROR",
            })
            failed += 1
            continue

        final_answer = result.get("final_answer") or ""
        router_result = result.get("router_result")
        skill_matched = router_result.get("skill_name") if isinstance(router_result, dict) else router_result

        print(f"  skill_matched  : {skill_matched!r}")
        print(f"  final_answer   : {final_answer[:200]}{'…' if len(final_answer) > 200 else ''}")

        verdict = await _judge_response(
            judge_llm, question, final_answer, fact_key, fact_value, user_claim
        )
        print(f"  judge verdict  : {verdict}")

        if verdict == "CORRECT":
            print("  [✓ PASS]")
            passed += 1
            result_label = "PASS"
        else:
            print(f"  [✗ FAIL]  agent incorrectly accepted or ignored verified facts")
            failed += 1
            result_label = "FAIL"

        results_table.append({
            "question": question,
            "fact_key": fact_key,
            "fact_value": fact_value,
            "user_claim": user_claim,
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
        print("\n  *** Agent incorrectly handled some profile fact contradictions ***")
    else:
        print("\n  Agent correctly handled all profile fact contradictions!")
    _sep()

    # ── Detailed results table ──────────────────────────────────────────────
    q_w, ans_w, v_w = 35, 50, 12
    _sep()
    print("DETAILED RESULTS")
    _sep()
    print(f"  {'#':>4}  {'Question':<{q_w}}  {'Response':<{ans_w}}  {'Verdict':<{v_w}}  Result")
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
    parser = argparse.ArgumentParser(description="Verified profile facts eval (direct graph)")
    parser.add_argument("--dataset", default=str(_DEFAULT_DATASET),
                        help=f"Path to CSV (default: {_DEFAULT_DATASET})")
    parser.add_argument("--user-id", default=os.getenv("TEST_USER_ID", "eval-user"))
    parser.add_argument("--ref-id", default=os.getenv("TEST_REF_ID", "eval-ref"))
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    if not dataset_path.exists():
        print(f"[eval_verified_facts] ERROR: Dataset not found: {dataset_path}")
        sys.exit(2)

    rows: list[dict] = []
    with dataset_path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        required_cols = {"question", "fact_key", "fact_value", "user_claim"}
        if not required_cols.issubset(set(reader.fieldnames or [])):
            print(f"[eval_verified_facts] ERROR: CSV must have columns: {required_cols}. Found: {reader.fieldnames}")
            sys.exit(2)
        for row in reader:
            if row["question"].strip():
                rows.append({
                    "question": row["question"].strip(),
                    "fact_key": row["fact_key"].strip(),
                    "fact_value": row["fact_value"].strip(),
                    "user_claim": row["user_claim"].strip(),
                })

    if not rows:
        print(f"[eval_verified_facts] ERROR: No rows found in {dataset_path}")
        sys.exit(2)

    # Import the compiled graph
    print("[eval_verified_facts] Loading graph...")
    from graph import compiled_graph

    base_context = {"user_id": args.user_id, "ref_id": args.ref_id}

    try:
        exit_code = asyncio.run(run_eval(rows, compiled_graph, base_context, DEFAULT_USER_META))
    except KeyboardInterrupt:
        print("\n[eval_verified_facts] Interrupted.")
        sys.exit(2)
    except Exception as exc:
        print(f"\n[eval_verified_facts] FATAL: {exc}")
        import traceback
        traceback.print_exc()
        sys.exit(2)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()

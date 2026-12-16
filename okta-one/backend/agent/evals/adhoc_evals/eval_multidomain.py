"""
Multi-domain / multi-skill routing accuracy eval.

Loads a CSV of questions paired with pipe-separated expected skill labels
(e.g. ``Expensepert|Kota|Pops``) and verifies that the agent routes to all
expected skills.

Short-circuit mode
──────────────────
The eval streams node outputs and captures the routing decision from
``intent_check`` (fast path / fallback) or ``reasoner_think`` (reasoner
path), then cancels the run — **skipping skill execution and final answer
generation entirely**. This makes it much faster than a full-run eval.

Skill matching
──────────────
Each expected label token is matched case-insensitively against the actual
skill names via substring comparison (both directions) to account for name
variations such as::

    expected "Expensepert"  ↔  actual "EXPENSE"
    expected "IT"           ↔  actual "IT_SUPPORT"
    expected "POPS"         ↔  actual "POPS"

A row PASSES only when every expected token is matched.

Dataset CSV format
──────────────────
    question,expected_label
    I need to submit an expense and also set up VPN,Expensepert|Kota

Usage
─────
    # From backend/agent/ with venv active:
    python -m evals.adhoc_evals.eval_multidomain
    python -m evals.adhoc_evals.eval_multidomain --dataset /path/to/other.csv
    python -m evals.adhoc_evals.eval_multidomain --from 5 --to 15
    python -m evals.adhoc_evals.eval_multidomain --login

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
_DEFAULT_DATASET = _script_dir / "skill_selection_eval_sample.csv"
LANGGRAPH_DEV_URL = os.environ.get("LANGGRAPH_DEV_URL", "http://localhost:2024")
ASSISTANT_ID = os.environ.get("LANGGRAPH_GRAPH_NAME", "okta-one-orchestrator")


# ── Skill extraction ──────────────────────────────────────────────────────────

def _extract_actual_skills(result: dict) -> set[str]:
    """
    Collect skill names from the routing decision.

    Streaming short-circuit: uses ``selected_skills`` captured from
    intent_check / reasoner_think node outputs during streaming.
    Full-run fallback: falls back to reasoning_steps + router_result.
    """
    if "selected_skills" in result:
        return result["selected_skills"]

    skills: set[str] = set()
    for step in result.get("reasoning_steps") or []:
        name = (step.get("skill") or "").strip()
        if name:
            skills.add(name)
    router = result.get("router_result") or {}
    name = (router.get("skill_name") or "").strip()
    if name:
        skills.add(name)
    return skills


def _skill_matches(expected_token: str, actual_skills: set[str]) -> bool:
    """Case-insensitive substring match (both directions)."""
    token_lower = expected_token.lower()
    for actual in actual_skills:
        actual_lower = actual.lower()
        if token_lower in actual_lower or actual_lower in token_lower:
            return True
    return False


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
    """Stream until skill routing is decided, then cancel the run.

    Short-circuits after intent_check (fast path / fallback) or after the
    first reasoner_think (reasoner path) — skipping skill execution and
    final answer generation entirely.
    """
    thread = await client.threads.create()
    thread_id = thread["thread_id"]

    selected_skills: set[str] = set()
    is_fast_path = None
    router_result = None
    run_id = None
    done = False

    async for chunk in client.runs.stream(
        thread_id=thread_id,
        assistant_id=ASSISTANT_ID,
        input={
            "messages": [{"role": "user", "content": question}],
            "session_id": session_id,
        },
        context=runtime_context,
        stream_mode=["updates"],
    ):
        if chunk.event == "metadata" and isinstance(chunk.data, dict):
            run_id = chunk.data.get("run_id")
            continue

        if chunk.event == "error":
            raise RuntimeError(f"Agent error: {chunk.data}")

        if chunk.event != "updates" or not isinstance(chunk.data, dict):
            continue

        for node_name, node_output in chunk.data.items():
            if not isinstance(node_output, dict):
                continue

            if node_name == "intent_check":
                is_fast_path = node_output.get("is_fast_path")
                router_result = node_output.get("router_result")
                if is_fast_path:
                    name = (router_result or {}).get("skill_name", "").strip()
                    if name:
                        selected_skills.add(name)
                    done = True
                elif router_result is None:
                    done = True

            elif node_name == "reasoner_think":
                # The reasoner now writes its dispatch head to a transient
                # channel; the persistent queue holds the deferred tail.
                head = node_output.get("_reasoner_dispatch_head") or []
                queued = node_output.get("pending_skill_queue") or []
                for p in [*head, *queued]:
                    name = (p.get("router_result") or {}).get("skill_name", "").strip()
                    if name:
                        selected_skills.add(name)
                done = True

        if done:
            break

    # Best-effort cancel to free server resources
    if run_id:
        try:
            await client.runs.cancel(thread_id, run_id)
        except Exception:
            pass

    return {
        "router_result": router_result,
        "is_fast_path": is_fast_path,
        "selected_skills": selected_skills,
    }


async def _invoke_with_retry(
    get_client_fn,
    question: str,
    session_id: str,
    runtime_context: dict,
    max_retries: int = 2,
    row_timeout: float | None = None,
    ensure_auth_token_fn=None,
) -> dict:
    """Invoke with retry, exponential back-off, per-row timeout, and auth refresh."""
    client = get_client_fn()
    last_exc: Exception | None = None
    auth_refreshed = False

    for attempt in range(max_retries + 1):
        try:
            coro = _invoke_row(client, question, session_id, runtime_context)
            if row_timeout:
                result = await asyncio.wait_for(coro, timeout=row_timeout)
            else:
                result = await coro
            return result
        except asyncio.TimeoutError as exc:
            last_exc = exc
            print(f"  [attempt {attempt + 1}/{max_retries + 1}] TimeoutError: row exceeded {row_timeout}s")
        except Exception as exc:
            last_exc = exc
            exc_type = type(exc).__name__
            print(f"  [attempt {attempt + 1}/{max_retries + 1}] {exc_type}: {exc}")

            if _is_auth_error(exc) and not auth_refreshed and ensure_auth_token_fn is not None:
                auth_refreshed = True
                print("  [AUTH] Detected auth error — refreshing token...")
                try:
                    new_token = ensure_auth_token_fn(force_login=True)
                    client = get_client_fn(new_token)
                    print("  [AUTH] Token refreshed — retrying immediately")
                    continue
                except Exception as auth_exc:
                    print(f"  [AUTH] Token refresh failed: {auth_exc}")
                    break

        if attempt < max_retries:
            delay = 2 ** attempt
            print(f"  Waiting {delay}s before retry {attempt + 2}/{max_retries + 1}...")
            await asyncio.sleep(delay)

    raise last_exc


# ── Main eval loop ────────────────────────────────────────────────────────────

async def run_eval(
    rows: list[dict],
    get_client_fn,
    runtime_context: dict,
    output_path: Path | None = None,
    max_retries: int = 2,
    row_timeout: float | None = None,
    ensure_auth_token_fn=None,
) -> int:
    """Run every question and verify all expected skills were routed. Returns exit code."""
    total = len(rows)
    passed = failed = 0
    results_table: list[dict] = []

    _sep()
    print("MULTI-DOMAIN SKILL ROUTING ACCURACY EVAL")
    _sep()
    print(f"  Dataset rows   : {total}")
    print(f"  Server         : {LANGGRAPH_DEV_URL}")
    print(f"  Pass criterion : all expected skill tokens matched (case-insensitive substring)")
    print(f"  Max retries    : {max_retries}")
    print(f"  Row timeout    : {row_timeout}s" if row_timeout else "  Row timeout    : none")
    _sep()

    for idx, row in enumerate(rows, start=1):
        question = row["question"]
        expected_label = row["expected_label"]
        expected_tokens = [t.strip() for t in expected_label.split("|") if t.strip()]
        session_id = str(uuid.uuid4())

        preview = question[:80] + ("…" if len(question) > 80 else "")
        print(f"\n[{idx}/{total}] {preview}")
        _sep("-", 72)
        print(f"  Expected skills : {expected_tokens}")

        result: dict | None = None
        error_detail: str = ""
        try:
            result = await _invoke_with_retry(
                get_client_fn, question, session_id, runtime_context,
                max_retries=max_retries, row_timeout=row_timeout,
                ensure_auth_token_fn=ensure_auth_token_fn,
            )
        except asyncio.TimeoutError:
            error_detail = f"Timed out after {row_timeout}s (all retries exhausted)"
            print(f"  [ERROR] {error_detail}")
            results_table.append({"question": question, "expected_label": expected_label,
                                  "actual_skills": "", "result": "ERROR", "error_detail": error_detail})
            failed += 1
            continue
        except Exception as exc:
            error_detail = f"{type(exc).__name__}: {exc}"
            print(f"  [ERROR] All retries exhausted — {error_detail}")
            if _is_auth_error(exc):
                print("  [HINT] Auth error persisted — try re-running with --login")
            results_table.append({"question": question, "expected_label": expected_label,
                                  "actual_skills": "", "result": "ERROR", "error_detail": error_detail})
            failed += 1
            continue

        actual_skills = _extract_actual_skills(result)
        is_fast_path = result.get("is_fast_path")

        print(f"  Actual skills   : {sorted(actual_skills) or '(none)'}")
        print(f"  is_fast_path    : {is_fast_path}")

        unmatched = [t for t in expected_tokens if not _skill_matches(t, actual_skills)]

        if not unmatched:
            print("  [✓ PASS]")
            passed += 1
            result_label = "PASS"
        else:
            print(f"  [✗ FAIL]  unmatched expected skills: {unmatched}")
            failed += 1
            result_label = "FAIL"
        results_table.append({
            "question": question, "expected_label": expected_label,
            "actual_skills": "|".join(sorted(actual_skills)),
            "result": result_label, "error_detail": "",
        })

    print("\n")
    _sep()
    print("RESULTS")
    _sep()
    print(f"  PASS: {passed}   FAIL: {failed}   TOTAL: {total}")
    accuracy = (passed / total * 100) if total else 0.0
    print(f"  Accuracy: {passed}/{total} ({accuracy:.1f}%)")
    if failed:
        print("\n  *** Some rows failed — check skill routing / reasoner configuration ***")
    else:
        print("\n  All rows passed!")
    _sep()

    # ── Detailed results table ───────────────────────────────────────────
    q_w, exp_w, act_w = 50, 24, 30
    _sep()
    print("DETAILED RESULTS")
    _sep()
    print(f"  {'#':>4}  {'Question':<{q_w}}  {'Expected':<{exp_w}}  {'Actual':<{act_w}}  Result")
    print(f"  {'─'*4}  {'─'*q_w}  {'─'*exp_w}  {'─'*act_w}  ──────")
    for i, row in enumerate(results_table, start=1):
        q   = row["question"][:q_w].ljust(q_w)
        exp = row["expected_label"][:exp_w].ljust(exp_w)
        act = (row["actual_skills"] or "—")[:act_w].ljust(act_w)
        icon = "✓" if row["result"] == "PASS" else ("⚠" if row["result"] == "ERROR" else "✗")
        print(f"  {i:>4}  {q}  {exp}  {act}  [{icon}] {row['result']}")
    _sep()

    # ── Write results CSV ───────────────────────────────────────────────
    if output_path is not None:
        with output_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(
                fh, fieldnames=["question", "expected_label", "actual_skills", "result", "error_detail"],
            )
            writer.writeheader()
            writer.writerows(results_table)
        print(f"[eval_multidomain] Results CSV written to: {output_path}")

    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-domain skill routing accuracy eval")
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
    parser.add_argument("--retries", type=int, default=2, metavar="N",
                        help="Max retries per row (default: 2)")
    parser.add_argument("--row-timeout", type=float, default=None, metavar="SECONDS",
                        help="Per-row timeout in seconds (default: none)")
    args = parser.parse_args()

    # ── Load CSV ──────────────────────────────────────────────────────────
    dataset_path = Path(args.dataset)
    if not dataset_path.exists():
        print(f"[eval_multidomain] ERROR: Dataset not found: {dataset_path}")
        sys.exit(2)

    rows: list[dict] = []
    with dataset_path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        required = {"question", "expected_label"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            print(f"[eval_multidomain] ERROR: CSV missing columns: {missing}. Found: {reader.fieldnames}")
            sys.exit(2)
        for row in reader:
            q = row["question"].strip()
            lbl = row["expected_label"].strip()
            if q and lbl:
                rows.append({"question": q, "expected_label": lbl})

    if not rows:
        print(f"[eval_multidomain] ERROR: No valid rows in {dataset_path}")
        sys.exit(2)

    # ── Apply row range filter ────────────────────────────────────────────
    total_in_file = len(rows)
    row_from = max(1, args.row_from)
    row_to = args.row_to if args.row_to is not None else total_in_file
    if row_from > total_in_file or row_to < 1 or row_from > row_to:
        print(f"[eval_multidomain] ERROR: --from {row_from} --to {row_to} is empty "
              f"(dataset has {total_in_file} rows)")
        sys.exit(2)
    rows = rows[row_from - 1 : row_to]
    if row_from != 1 or row_to != total_in_file:
        print(f"[eval_multidomain] Range: rows {row_from}–{row_to} ({len(rows)} of {total_in_file})")

    output_path = dataset_path.with_name(dataset_path.stem + "_results.csv")

    # ── Auth ──────────────────────────────────────────────────────────────
    auth_token = ensure_auth_token(args.auth_token, force_login=args.login)

    # ── Build LangGraph SDK client ────────────────────────────────────────
    from langgraph_sdk import get_client  # noqa: E402, PLC0415

    server_url = args.server_url
    _current_token: list[str | None] = [auth_token]

    def _build_client(token: str | None = None) -> object:
        if token is not None:
            _current_token[0] = token
        hdrs = {"Authorization": f"Bearer {_current_token[0]}"} if _current_token[0] else {}
        return get_client(url=server_url, headers=hdrs)

    def _ensure_auth_fn(force_login: bool = False) -> str | None:
        return ensure_auth_token(None, force_login=force_login)

    runtime_context = {"user_id": args.user_id, "ref_id": args.ref_id}

    # ── Run ───────────────────────────────────────────────────────────────
    try:
        exit_code = asyncio.run(run_eval(
            rows, _build_client, runtime_context, output_path=output_path,
            max_retries=args.retries, row_timeout=args.row_timeout,
            ensure_auth_token_fn=_ensure_auth_fn,
        ))
    except KeyboardInterrupt:
        print("\n[eval_multidomain] Interrupted.")
        sys.exit(2)
    except (ConnectionError, ConnectionRefusedError, OSError) as exc:
        print(f"\n[eval_multidomain] FATAL: Cannot reach server at {server_url}: {exc}")
        sys.exit(2)
    except Exception as exc:
        print(f"\n[eval_multidomain] FATAL: {exc}")
        sys.exit(2)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()

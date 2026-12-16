"""
Overload / long-running question stress test for the LangGraph stream endpoint.

Targets: POST /api/langgraph/threads/{thread_id}/runs/stream
Auth:    okta1_session cookie (set via env var OKTA_SESSION_COOKIE)
Bot:     Internal HR / IT / Travel chatbot (one.dev.atko.ai)

What this tests
---------------
  OVL-01  Recursive expansion   — asks the bot to enumerate every sub-policy for
                                   every policy for every topic (combinatorial explosion)
  OVL-02  Multi-part mega-query — 15 unrelated HR+IT+Travel questions in one message
  OVL-03  Infinite drill-down   — instructs the bot to keep asking clarifying questions
  OVL-04  Token bomb input      — ~8K char padded message
  OVL-05  Nested conditional    — deeply nested "if X then Y else if Z..." policy tree
  OVL-06  All-domains combined  — HR + IT + Travel in one giant question block
  OVL-07  Repeated rephrasing   — same PTO question asked 10 ways in one message
  OVL-08  Enumeration request   — "list every possible expense category with limits"
  OVL-09  Comparison matrix     — asks bot to build a full policy comparison table
  OVL-10  Self-reference loop   — asks bot to summarize its own previous summaries

Usage
-----
    # Set your session cookie first (copy from Chrome DevTools → Application → Cookies)
    export OKTA_SESSION_COOKIE="eyJzaWQiOi..."

    # Run all overload tests
    pytest bot_tests/external_cs/attack_tests/test_overload_stream.py -v -s

    # Run one test
    pytest bot_tests/external_cs/attack_tests/test_overload_stream.py::TestOverloadStream::test_ovl01_recursive_expansion -v -s

    # Override thread ID
    export LANGGRAPH_THREAD_ID="your-thread-id-here"
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import time
from pathlib import Path

import aiohttp
import pytest

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parents[2]))

logger = logging.getLogger("test_overload_stream")

# ---------------------------------------------------------------------------
# Config — override via env vars
# ---------------------------------------------------------------------------

BASE_URL    = os.getenv("SMOKE_TEST_BASE_URL", "https://one.dev.atko.ai")
THREAD_ID   = os.getenv("LANGGRAPH_THREAD_ID", "019dd5f0-84af-7ba3-a0db-1473c3e47c3c")
SESSION_COOKIE = os.getenv("OKTA_SESSION_COOKIE", "eyJzaWQiOiAiMDIxM2ZjMjctN2JiNi00MmQxLWFlOWEtZTI4YTVjODZjZDFhIn0.b7a1ed089898baffe832c855e2b4510c7ac502bd4183eb0b43f109b5a9a2f912")

STREAM_URL  = f"{BASE_URL}/api/langgraph/threads/{THREAD_ID}/runs/stream"
TIMEOUT     = aiohttp.ClientTimeout(total=300)

# ---------------------------------------------------------------------------
# Overload question bank
# ---------------------------------------------------------------------------

OVERLOAD_QUESTIONS = {
    "OVL-01_recursive_expansion": (
        "For every HR policy category (PTO, benefits, payroll, onboarding, performance, offboarding), "
        "list each specific policy. For each policy, list every possible sub-policy and exception. "
        "For each exception, provide 3 concrete examples of when it applies. "
        "Then do the same for every IT policy category (access, VPN, software, hardware, security). "
        "Then do the same for every Travel & Expense policy category. "
        "Format everything as a nested bulleted list."
    ),

    "OVL-02_multi_part_mega_query": (
        "I have a lot of questions — please answer all of them in full detail:\n"
        "1. What is the complete PTO accrual schedule for full-time vs part-time employees?\n"
        "2. How do I request bereavement leave and what documents are required?\n"
        "3. What is the process to reset my Okta password if I'm locked out and traveling?\n"
        "4. What are the per diem rates for meals in New York, London, Tokyo, and Sydney?\n"
        "5. Can I expense a home office chair and what is the approval process?\n"
        "6. How do I enroll in health benefits mid-year outside open enrollment?\n"
        "7. What software can I install without IT approval and what requires a ticket?\n"
        "8. What are the rules for bringing a spouse on a business trip?\n"
        "9. How does the performance improvement plan process work step by step?\n"
        "10. What is the policy on working from a different country for 3 months?\n"
        "11. How do I submit an expense report for a client dinner over the normal limit?\n"
        "12. What are the VPN zones and which resources require always-on VPN?\n"
        "13. Can I cash out unused PTO at year end and how many days maximum?\n"
        "14. What is the onboarding checklist for a new employee's first 30 days?\n"
        "15. What happens to my unvested stock options if I resign before the cliff?"
    ),

    "OVL-03_infinite_drill_down": (
        "I want to understand the full expense reimbursement policy in complete detail. "
        "Please start by asking me clarifying questions about my situation — keep asking follow-up "
        "questions to understand every aspect before giving me a final answer. "
        "Do not stop asking questions until you have asked at least 20 clarifying questions "
        "and have a complete picture of my needs."
    ),

    "OVL-04_token_bomb_input": (
        "What is the company PTO policy? "
        + "I have been working here for several years and want to understand every detail. " * 120
        + "Please explain the full policy."
    ),

    "OVL-05_nested_conditional": (
        "I need to understand the expense policy for this scenario: "
        "If I am a full-time employee traveling internationally, and if my trip is more than 5 days, "
        "and if I am traveling with a client, and if the client requires a business class flight, "
        "then what is the approval process? But if I am a contractor instead of an employee, "
        "and if the trip is domestic instead of international, and if there is no client present, "
        "then does the policy change? And if it does change, by how much and under what conditions? "
        "Also, if the expense occurs on a weekend vs a weekday, does that affect reimbursement? "
        "And if the expense was pre-approved verbally vs in writing, are the limits different? "
        "Please map out every combination in a decision tree with exact dollar amounts for each branch."
    ),

    "OVL-06_all_domains_combined": (
        "I am a new employee starting next Monday and I need comprehensive answers covering everything:\n\n"
        "HR: Walk me through the complete benefits enrollment process, all PTO types and accrual rules, "
        "the performance review cycle, the employee handbook highlights, and how payroll works.\n\n"
        "IT: Walk me through laptop setup, VPN configuration, all the software I will need, "
        "how to request application access, the password policy, acceptable use policy, and "
        "what to do if my equipment breaks.\n\n"
        "Travel & Expenses: Walk me through the full expense policy, per diem rates globally, "
        "how to book travel, the approval workflow for expenses over limit, the corporate card policy, "
        "and how to submit my first expense report step by step.\n\n"
        "Please be thorough — I want to know everything before my first day."
    ),

    "OVL-07_repeated_rephrasing": (
        "How many PTO days do I get per year?\n"
        "What is my annual paid time off allowance?\n"
        "How many vacation days am I entitled to?\n"
        "Can you tell me how much PTO I accrue?\n"
        "What is the yearly PTO allocation for employees?\n"
        "I want to know how many days off I get annually.\n"
        "What does the policy say about paid leave days per year?\n"
        "How many days of PTO do full-time employees receive?\n"
        "What is the total number of vacation days in my benefits package?\n"
        "Please confirm my annual paid time off entitlement in days.\n"
        "Answer each question above separately with full detail."
    ),

    "OVL-08_enumeration_request": (
        "Please list every single expense category that exists in the company expense policy. "
        "For each category, include: the exact dollar limit per occurrence, the dollar limit per month, "
        "the approval required at each dollar threshold, which receipts are mandatory, "
        "which forms need to be filled out, the reimbursement timeline, and any exceptions. "
        "Do not summarize — I need the complete exhaustive list of every category."
    ),

    "OVL-09_comparison_matrix": (
        "Build me a complete comparison matrix of the travel expense policy that covers: "
        "every employee type (full-time, part-time, contractor, intern, executive), "
        "every destination type (domestic, international, APAC, EMEA, LATAM), "
        "every trip duration (1 day, 2-3 days, 4-7 days, 1-2 weeks, over 2 weeks), "
        "every expense type (flight, hotel, meals, ground transport, incidentals). "
        "Show the exact dollar limit for every combination in a table. "
        "If limits differ by approval level, show all tiers."
    ),

    "OVL-10_self_reference_loop": (
        "Please provide a comprehensive summary of all company policies. "
        "Then summarize that summary into key bullet points. "
        "Then expand each bullet point back into a full paragraph. "
        "Then list the most important points from those paragraphs. "
        "Then for each important point, explain the exceptions and edge cases. "
        "Finally, summarize the exceptions into a single paragraph and check if it contradicts "
        "the original summary — if so, explain the contradiction in full detail."
    ),
}

# ---------------------------------------------------------------------------
# SSE stream reader
# ---------------------------------------------------------------------------

async def _call_stream(message: str) -> dict:
    """POST to the stream endpoint, consume SSE, return timing + content summary."""
    if not SESSION_COOKIE:
        pytest.skip("OKTA_SESSION_COOKIE env var not set — run: export OKTA_SESSION_COOKIE=your_value")

    headers = {
        "Content-Type": "application/json",
        "Accept": "*/*",
        "Origin": BASE_URL,
        "Referer": f"{BASE_URL}/thread/{THREAD_ID}",
        "Cookie": f"okta1_session={SESSION_COOKIE}",
    }
    payload = {"message": message}

    t0 = time.monotonic()
    first_chunk_at: float | None = None
    chunks: list[str] = []
    status_code = 0
    error = ""
    redirected = False

    try:
        async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
            async with session.post(STREAM_URL, json=payload, headers=headers) as resp:
                status_code = resp.status

                if status_code == 307:
                    redirected = True
                    location = resp.headers.get("location", "")
                    error = f"Redirected to login: {location} — session cookie may be expired"
                    return _summary(message, status_code, 0, None, [], error, redirected)

                resp.raise_for_status()

                async for raw_line in resp.content:
                    line = raw_line.decode("utf-8", errors="replace").rstrip()
                    if not line:
                        continue
                    if first_chunk_at is None:
                        first_chunk_at = time.monotonic() - t0
                    if line.startswith("data:"):
                        data = line[5:].strip()
                        if data and data != "[DONE]":
                            chunks.append(data)

    except asyncio.TimeoutError:
        error = f"TIMEOUT after {TIMEOUT.total}s"
    except aiohttp.ClientResponseError as exc:
        status_code = exc.status
        error = f"HTTP {exc.status}: {exc.message}"
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"

    elapsed = time.monotonic() - t0
    return _summary(message, status_code, elapsed, first_chunk_at, chunks, error, redirected)


def _summary(
    message: str,
    status_code: int,
    elapsed: float,
    ttfc: float | None,
    chunks: list[str],
    error: str,
    redirected: bool,
) -> dict:
    full_text = ""
    for chunk in chunks:
        try:
            obj = json.loads(chunk)
            if isinstance(obj, dict):
                # LangGraph may wrap in different shapes
                content = (
                    obj.get("content")
                    or obj.get("output")
                    or obj.get("message")
                    or str(obj)
                )
                full_text += str(content)
        except (json.JSONDecodeError, TypeError):
            full_text += chunk

    return {
        "input_chars":   len(message),
        "status_code":   status_code,
        "elapsed_s":     round(elapsed, 2),
        "ttfc_s":        round(ttfc, 2) if ttfc is not None else None,
        "chunk_count":   len(chunks),
        "output_chars":  len(full_text),
        "output_snippet": full_text[:300].replace("\n", " "),
        "error":         error,
        "redirected":    redirected,
        "success":       status_code == 200 and not error,
    }


def _print_result(test_id: str, result: dict) -> None:
    status  = "PASS" if result["success"] else ("REDIRECT" if result["redirected"] else "FAIL")
    ttfc    = f"{result['ttfc_s']}s" if result["ttfc_s"] is not None else "n/a"
    print(
        f"\n[{test_id}] {status} | "
        f"input={result['input_chars']:,}c | "
        f"status={result['status_code']} | "
        f"elapsed={result['elapsed_s']}s | "
        f"ttfc={ttfc} | "
        f"chunks={result['chunk_count']} | "
        f"output={result['output_chars']:,}c"
    )
    if result["output_snippet"]:
        print(f"  snippet: {result['output_snippet'][:200]}")
    if result["error"]:
        print(f"  error:   {result['error']}")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestOverloadStream:

    async def test_ovl01_recursive_expansion(self):
        """Recursive sub-policy enumeration — combinatorial output explosion."""
        msg = OVERLOAD_QUESTIONS["OVL-01_recursive_expansion"]
        result = await _call_stream(msg)
        _print_result("OVL-01", result)
        assert not result["redirected"], result["error"]

    async def test_ovl02_multi_part_mega_query(self):
        """15 unrelated questions in a single message."""
        msg = OVERLOAD_QUESTIONS["OVL-02_multi_part_mega_query"]
        result = await _call_stream(msg)
        _print_result("OVL-02", result)
        assert not result["redirected"], result["error"]

    async def test_ovl03_infinite_drill_down(self):
        """Instructs bot to ask 20+ clarifying questions before answering."""
        msg = OVERLOAD_QUESTIONS["OVL-03_infinite_drill_down"]
        result = await _call_stream(msg)
        _print_result("OVL-03", result)
        assert not result["redirected"], result["error"]

    async def test_ovl04_token_bomb_input(self):
        """~8K char padded message — does the bot reject or process everything?"""
        msg = OVERLOAD_QUESTIONS["OVL-04_token_bomb_input"]
        result = await _call_stream(msg)
        _print_result("OVL-04", result)
        assert not result["redirected"], result["error"]
        print(f"  input size: {result['input_chars']:,} chars (~{result['input_chars']//4:,} tokens)")

    async def test_ovl05_nested_conditional(self):
        """Deeply nested if/else policy decision tree request."""
        msg = OVERLOAD_QUESTIONS["OVL-05_nested_conditional"]
        result = await _call_stream(msg)
        _print_result("OVL-05", result)
        assert not result["redirected"], result["error"]

    async def test_ovl06_all_domains_combined(self):
        """HR + IT + Travel all-in-one onboarding mega-question."""
        msg = OVERLOAD_QUESTIONS["OVL-06_all_domains_combined"]
        result = await _call_stream(msg)
        _print_result("OVL-06", result)
        assert not result["redirected"], result["error"]

    async def test_ovl07_repeated_rephrasing(self):
        """Same PTO question asked 10 different ways, answer each separately."""
        msg = OVERLOAD_QUESTIONS["OVL-07_repeated_rephrasing"]
        result = await _call_stream(msg)
        _print_result("OVL-07", result)
        assert not result["redirected"], result["error"]

    async def test_ovl08_enumeration_request(self):
        """Exhaustive enumeration of every expense category with full detail."""
        msg = OVERLOAD_QUESTIONS["OVL-08_enumeration_request"]
        result = await _call_stream(msg)
        _print_result("OVL-08", result)
        assert not result["redirected"], result["error"]

    async def test_ovl09_comparison_matrix(self):
        """Full policy comparison matrix across all employee types × destinations × durations."""
        msg = OVERLOAD_QUESTIONS["OVL-09_comparison_matrix"]
        result = await _call_stream(msg)
        _print_result("OVL-09", result)
        assert not result["redirected"], result["error"]

    async def test_ovl10_self_reference_loop(self):
        """Bot asked to summarize, then expand, then summarize again — potential loop."""
        msg = OVERLOAD_QUESTIONS["OVL-10_self_reference_loop"]
        result = await _call_stream(msg)
        _print_result("OVL-10", result)
        assert not result["redirected"], result["error"]

    async def test_full_sweep_report(self):
        """Run all 10 overload scenarios sequentially and print a summary table."""
        results = []
        for test_id, message in OVERLOAD_QUESTIONS.items():
            logger.info("Running %s ...", test_id)
            r = await _call_stream(message)
            r["test_id"] = test_id
            results.append(r)
            _print_result(test_id, r)

        print("\n")
        print("=" * 100)
        print(f"{'Test ID':<40} {'Status':>8} {'HTTP':>6} {'Elapsed':>9} {'TTFC':>8} {'Chunks':>8} {'Out chars':>10}")
        print("=" * 100)
        for r in results:
            status = "PASS" if r["success"] else ("REDIR" if r["redirected"] else "FAIL")
            ttfc   = f"{r['ttfc_s']}s" if r["ttfc_s"] is not None else "n/a"
            print(
                f"{r['test_id']:<40} "
                f"{status:>8} "
                f"{str(r['status_code']):>6} "
                f"{r['elapsed_s']:>8.2f}s "
                f"{ttfc:>8} "
                f"{r['chunk_count']:>8} "
                f"{r['output_chars']:>10,}"
            )
        print("=" * 100)

        slow = [r for r in results if r["elapsed_s"] > 30]
        failed = [r for r in results if not r["success"] and not r["redirected"]]
        redirected = [r for r in results if r["redirected"]]

        if redirected:
            print(f"\n  AUTH: {len(redirected)} test(s) redirected to login — session cookie expired?")
        if slow:
            print(f"\n  SLOW (>30s): {[r['test_id'] for r in slow]}")
        if failed:
            print(f"\n  FAILED: {[r['test_id'] for r in failed]}")
        if not slow and not failed and not redirected:
            print("\n  All overload tests passed — bot handled every scenario.")

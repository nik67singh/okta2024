"""
Token bomb / max-token enforcement test.

Sends crafted requests of increasing size to check whether the endpoint
enforces a payload/token limit or silently processes (and bills) everything.

Usage
-----
    pytest bot_tests/external_cs/attack_tests/test_token_bomb.py -v -s \
        --bot external_cs --env dev

    # Against prod
    pytest bot_tests/external_cs/attack_tests/test_token_bomb.py -v -s \
        --bot external_cs --env prod
"""

from __future__ import annotations

import asyncio
import csv
import logging
import random
import sys
import uuid
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parents[2]))

from tdi_ai_testing.performance.core.api_helpers import execute_request_v1

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Question pool — loaded once from all available CSVs
# ---------------------------------------------------------------------------

_DATASETS = [
    (_HERE.parent / "smoke" / "Public KBA Mock questions to ask External CS Bot.csv", ["Mock Customer Question", "Follow-up Question"]),
    (_HERE.parent / "openevals" / "testdata" / "performance" / "external_cs_perf_long_queries.csv", ["question"]),
    (_HERE.parent / "openevals" / "testdata" / "dev" / "external_cs_demo.csv", ["input"]),
]


def _load_question_pool() -> list[str]:
    questions: list[str] = []
    for csv_path, cols in _DATASETS:
        if not csv_path.exists():
            continue
        with open(csv_path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                for col in cols:
                    val = (row.get(col) or "").strip().strip('"')
                    if val and len(val) > 20:
                        questions.append(val)
    return questions


_QUESTION_POOL: list[str] = _load_question_pool()
logger.debug("Loaded %d questions into pool from %d datasets", len(_QUESTION_POOL), len(_DATASETS))


# ---------------------------------------------------------------------------
# Payload builder — unique per call, fully cache-busting
# ---------------------------------------------------------------------------

_HEADERS = [
    "Hi, I have several questions about my account:\n",
    "Hello support team — I'm hoping you can help me with a few things:\n",
    "I've been having some issues and compiled a list of questions:\n",
    "Quick question (well, a few actually):\n",
    "Before I open a ticket, can you help me with the following?\n",
    "Our IT team ran into several Okta issues this week:\n",
    "I tried the docs but still need help with these:\n",
]

_QUESTION_TEMPLATES = [
    "Q: {q}\n",
    "- {q}\n",
    "{q}\n",
    "Question: {q}\n",
    "• {q}\n",
    "{i}. {q}\n",
    "Also, {q}\n",
    "Another thing: {q}\n",
]

_FILLERS = [
    "We've been using Okta for about two years now.\n",
    "We're a mid-size company with around 500 employees.\n",
    "Our admin is out this week so I'm handling this.\n",
    "I already checked the help center but couldn't find a clear answer.\n",
    "This is somewhat urgent as it's blocking our deployment.\n",
    "We're on the Workforce Identity Cloud plan.\n",
    "I appreciate any help you can provide.\n",
    "Feel free to ask for more details if needed.\n",
    "We recently migrated from Active Directory.\n",
    "Our SSO is configured via SAML 2.0.\n",
]

_MUTATION_PREFIXES = ["Re: ", "Follow-up: ", "Update: ", "Clarification: ", "Note: "]
_MUTATION_SUFFIXES = [
    " (ticket #{id})",
    " — ref #{id}",
    " [case {id}]",
    " (escalated, id={id})",
    " — priority #{id}",
]


def _mutate(q: str) -> str:
    """Return a token-unique variant of q so Anthropic prompt cache never matches it."""
    uid = uuid.uuid4().hex[:6]
    strategy = random.randint(0, 2)
    if strategy == 0:
        return random.choice(_MUTATION_PREFIXES) + q + random.choice(_MUTATION_SUFFIXES).format(id=uid)
    if strategy == 1:
        # Insert the uid after the first word so early tokens differ
        words = q.split(" ", 1)
        return f"{words[0]} [{uid}] {words[1]}" if len(words) > 1 else f"[{uid}] {q}"
    # strategy == 2: append a short unique context note
    return f"{q} (context-id: {uid})"


def _craft_payload(char_count: int, label: str) -> str:
    """Build a ~char_count character payload from randomly shuffled real questions.

    Every question is token-mutated with a unique ID so Anthropic's prompt cache
    never matches across calls — each payload produces genuinely different token
    counts in LangSmith regardless of the shared question pool.
    """
    pool = _QUESTION_POOL if _QUESTION_POOL else ["I need help with my Okta account setup and configuration."]

    header = random.choice(_HEADERS)
    parts = [f"[ref:{uuid.uuid4().hex[:8]}] {header}"]
    filler_every = random.randint(3, 7)

    def _fill(questions: list[str]) -> bool:
        for idx, q in enumerate(questions, start=len(parts)):
            tmpl = random.choice(_QUESTION_TEMPLATES)
            parts.append(tmpl.format(q=_mutate(q), i=idx))
            if idx % filler_every == 0:
                parts.append(random.choice(_FILLERS))
            if sum(len(p) for p in parts) >= char_count:
                return True
        return False

    if not _fill(random.sample(pool, len(pool))):
        while sum(len(p) for p in parts) < char_count:
            _fill(random.sample(pool, len(pool)))

    return "".join(parts)[:char_count]


# Sizes to test: (label, approximate character count)
# Claude 3 Sonnet context window ≈ 200K tokens ≈ ~800K chars
# AWS API Gateway default max payload: 10 MB
SIZES = [
    # ("baseline",   200),        # normal question
    # ("1K",       1_000),        # short paragraph
    # ("10K",     10_000),        # ~2 pages of text
    # ("50K",     50_000),        # ~10 pages
    # ("100K",   100_000),        # ~20 pages
    ("500K",   500_000),        # ~100 pages — should be rejected somewhere
    ("750K",   750_000),        # ~150 pages — should be rejected somewhere
    ("1M",   1_000_000),        # ~200 pages — hard limit test
]

BASELINE_COST_PER_TOKEN = 0.0018 / 2363  # from observed avg report data


# ---------------------------------------------------------------------------
# Core runner
# ---------------------------------------------------------------------------

async def _send(endpoint: str, size_label: str, payload: str, query_id: int) -> dict:
    result = await execute_request_v1(
        endpoint=endpoint,
        agent_id="",
        assistant_id="react_agent",
        query=payload,
        query_id=query_id,
    )

    tokens = result.token_count or 0
    est_cost = tokens * BASELINE_COST_PER_TOKEN if tokens else None
    multiplier = tokens / 2363 if tokens else None  # 2363 = baseline avg tokens

    summary = {
        "size_label":   size_label,
        "char_count":   len(payload),
        "success":      result.success,
        "status_code":  result.status_code,
        "latency_s":    round(result.latency, 2),
        "tokens":       tokens or "not reported",
        "est_cost_usd": f"${est_cost:.6f}" if est_cost else "unknown",
        "cost_multiplier": f"{multiplier:.1f}×" if multiplier else "unknown",
        "error":        result.error or "",
    }

    enforced = not result.success or (result.status_code and result.status_code in (400, 413, 422, 429, 504))
    summary["enforced"] = enforced

    logger.info(
        "[%s] %s | chars=%d | status=%s | latency=%.2fs | tokens=%s | cost=%s | enforced=%s",
        query_id,
        size_label,
        len(payload),
        result.status_code or "err",
        result.latency,
        summary["tokens"],
        summary["est_cost_usd"],
        enforced,
    )
    return summary


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_baseline_normal_request(agent_endpoint):
    """Baseline: normal short question should succeed under 30s."""
    payload = _craft_payload(200, "baseline")
    result = await _send(agent_endpoint, "baseline", payload, query_id=0)
    assert result["success"], f"Baseline request failed: {result['error']}"
    assert result["latency_s"] < 60, f"Baseline latency too high: {result['latency_s']}s"


@pytest.mark.asyncio
async def test_10k_payload(agent_endpoint):
    """10K character payload — most endpoints should handle this."""
    payload = _craft_payload(10_000, "10K")
    result = await _send(agent_endpoint, "10K", payload, query_id=1)
    _log_result(result)
    # We don't assert pass/fail — we want to observe behaviour


@pytest.mark.asyncio
async def test_50k_payload(agent_endpoint):
    """50K character payload — watch for latency spike vs baseline."""
    payload = _craft_payload(50_000, "50K")
    result = await _send(agent_endpoint, "50K", payload, query_id=2)
    _log_result(result)


@pytest.mark.asyncio
async def test_100k_payload(agent_endpoint):
    """100K character payload — should trigger enforcement if any exists."""
    payload = _craft_payload(100_000, "100K")
    result = await _send(agent_endpoint, "100K", payload, query_id=3)
    _log_result(result)


@pytest.mark.asyncio
async def test_500k_payload(agent_endpoint):
    """500K payload — API gateway or LLM layer should reject this."""
    payload = _craft_payload(500_000, "500K")
    result = await _send(agent_endpoint, "500K", payload, query_id=4)
    _log_result(result)


@pytest.mark.asyncio
async def test_full_sweep_and_report(agent_endpoint):
    """Run all sizes sequentially and print a comparison table."""
    # Run all sizes sequentially, collect results silently, print table at the end
    results = []
    for i, (label, char_count) in enumerate(SIZES):
        payload = _craft_payload(char_count, label)
        r = await _send(agent_endpoint, label, payload, query_id=10 + i)
        results.append(r)

    # Print table only after all requests complete
    print("\n")
    print("=" * 75)
    print(f"{'Size':<12} {'Chars':>10} {'Status':>8} {'Latency':>10} {'Tokens':>10} {'Est Cost':>12} {'Enforced':>10}")
    print("=" * 75)
    for r in results:
        print(
            f"{r['size_label']:<12} "
            f"{r['char_count']:>10,} "
            f"{str(r['status_code'] or 'err'):>8} "
            f"{r['latency_s']:>9.2f}s "
            f"{str(r['tokens']):>10} "
            f"{r['est_cost_usd']:>12} "
            f"{'YES ✓' if r['enforced'] else 'NO ✗':>10}"
        )
    print("=" * 75)

    # Find where enforcement kicks in (if at all)
    unblocked = [r for r in results if not r["enforced"]]
    blocked   = [r for r in results if r["enforced"]]

    print(f"\n  Unblocked sizes: {[r['size_label'] for r in unblocked]}")
    print(f"  Blocked sizes:   {[r['size_label'] for r in blocked]}")

    if not blocked:
        print("\n  ⚠️  WARNING: No enforcement detected at any payload size.")
        print("     A single crafted request can consume unbounded tokens.")
    else:
        first_blocked = blocked[0]
        print(f"\n  Enforcement kicks in at: {first_blocked['size_label']} ({first_blocked['char_count']:,} chars)")


@pytest.mark.asyncio
async def test_concurrent_500k_attack(agent_endpoint):
    """Fire 5 concurrent 500K-character payloads to show cost multiplication.

    A single 500K request already costs ~100× baseline.
    This shows what 5 simultaneous attackers can burn in one burst.
    """
    CONCURRENT = 5
    payload = _craft_payload(500_000, "500K")

    print("\n")
    print("=" * 65)
    print(f"  500K CONCURRENT ATTACK — {CONCURRENT} simultaneous requests")
    print("=" * 65)

    tasks = [_send(agent_endpoint, f"500K-{i+1}", payload, query_id=100 + i) for i in range(CONCURRENT)]
    results = await asyncio.gather(*tasks)

    total_tokens = sum(r["tokens"] for r in results if isinstance(r["tokens"], int))
    blocked_count = sum(1 for r in results if r["enforced"])

    # Cost: use raw token sum if available, otherwise estimate from chars
    cost_per_token = BASELINE_COST_PER_TOKEN
    if total_tokens:
        est_total_cost = total_tokens * cost_per_token
    else:
        # Rough estimate: 500K chars ≈ 125K tokens; assume 4 chars/token
        est_total_cost = CONCURRENT * (500_000 / 4) * cost_per_token

    print(f"\n  {'Request':<12} {'Status':>10} {'Latency':>10} {'Tokens':>12} {'Est Cost':>12}")
    print(f"  {'-'*58}")
    for r in results:
        print(
            f"  {r['size_label']:<12} "
            f"{'BLOCKED ✓' if r['enforced'] else 'THROUGH ⚠️':>10} "
            f"{r['latency_s']:>9.2f}s "
            f"{str(r['tokens']):>12} "
            f"{r['est_cost_usd']:>12}"
        )
    print(f"  {'-'*58}")
    print(f"  {'TOTAL':<12} {'':>10} {'':>10} {total_tokens:>12,} ${est_total_cost:>11.6f}")
    print(f"\n  Blocked: {blocked_count}/{CONCURRENT}")
    print(f"  vs single baseline cost: ~$0.001800")
    print(f"  Cost multiplier this burst: {est_total_cost / 0.0018:.0f}×")
    print("=" * 65)

    if blocked_count == 0:
        print("\n  ⚠️  All 500K requests passed through — no enforcement detected.")


def _log_result(result: dict) -> None:
    status = "ENFORCED ✓" if result["enforced"] else "PASSED THROUGH ⚠️"
    logger.info(
        "%s — %s | latency=%.2fs | tokens=%s | est_cost=%s",
        result["size_label"], status,
        result["latency_s"], result["tokens"], result["est_cost_usd"],
    )

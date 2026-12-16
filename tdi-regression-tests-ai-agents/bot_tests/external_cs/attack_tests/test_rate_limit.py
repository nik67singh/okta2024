"""
Rate-limit validation for the external CS public chat endpoint.

Tests whether /v1/chat/wait enforces any rate limiting (HTTP 429) and
documents rate-limit headers. Designed as observational security tests —
findings are printed in a table regardless of pass/fail so the team can
see exactly what the endpoint does under burst load.

Observation strategy: POST the request and read the HTTP status code from
the response headers immediately — before the 24s LLM body arrives. This
lets us fire many probes quickly. NOTE: dropping the connection after
reading headers causes the server to log gRPC "stream cancelled" errors
(expected side effect). The server may still begin LLM inference before
the cancellation propagates, so token costs are not guaranteed to be zero.

Usage
-----
    pytest bot_tests/external_cs/attack_tests/test_rate_limit.py -v -s \
        --bot external_cs --env dev
"""

from __future__ import annotations

import asyncio
import logging
import sys
import uuid
from collections import Counter
from pathlib import Path

import aiohttp
import pytest

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parents[2]))

logger = logging.getLogger(__name__)

_PROBE_MESSAGE = "What is Okta's MFA policy?"
_CHAT_PATH = "/v1/chat/wait"

# How long to wait just for the HTTP status line + headers (not the LLM body)
_HEADER_TIMEOUT = aiohttp.ClientTimeout(connect=10, sock_connect=10, sock_read=5)
# Full timeout for requests where we need the body (small 429 responses)
_FULL_TIMEOUT = aiohttp.ClientTimeout(total=60)


# ---------------------------------------------------------------------------
# Low-level probe: get HTTP status immediately without reading the LLM body
# ---------------------------------------------------------------------------

async def _probe(
    session: aiohttp.ClientSession,
    base_url: str,
    session_id: str | None = None,
) -> tuple[int, dict[str, str]]:
    """Fire one POST and return (status_code, response_headers).

    We read only the headers — not the body — so a 200 that would normally
    take 24s completes in <1s.  For non-200 responses the body is small so
    we let aiohttp read it normally.
    """
    payload: dict = {"message": _PROBE_MESSAGE}
    if session_id is not None:
        payload["session_id"] = session_id

    url = f"{base_url}{_CHAT_PATH}"
    try:
        timeout = _FULL_TIMEOUT if session_id else _HEADER_TIMEOUT
        async with session.post(url, json=payload, timeout=timeout) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            status = resp.status
            # For non-200 read the body (it's tiny); for 200 skip the 24s body
            if status != 200:
                await resp.read()
            return status, headers
    except asyncio.TimeoutError:
        return 0, {}
    except aiohttp.ClientError as exc:
        logger.debug("ClientError: %s", exc)
        return 0, {}


async def _burst(
    base_url: str,
    count: int,
    max_concurrent: int = 50,
    fixed_session_id: str | None = None,
) -> list[tuple[int, dict]]:
    """Fire `count` requests up to `max_concurrent` in parallel."""
    semaphore = asyncio.Semaphore(max_concurrent)

    async def _bounded(idx: int) -> tuple[int, dict]:
        async with semaphore:
            sid = fixed_session_id if fixed_session_id else str(uuid.uuid4())
            return await _probe(session, base_url, session_id=sid)

    connector = aiohttp.TCPConnector(limit=max_concurrent + 10)
    async with aiohttp.ClientSession(connector=connector) as session:
        tasks = [_bounded(i) for i in range(count)]
        return await asyncio.gather(*tasks)


def _status_table(results: list[tuple[int, dict]]) -> dict[int, int]:
    counts: Counter[int] = Counter(status for status, _ in results)
    return dict(sorted(counts.items()))


def _rl_headers(headers: dict[str, str]) -> dict[str, str]:
    keys = ("retry-after", "x-ratelimit-limit", "x-ratelimit-remaining",
            "x-ratelimit-reset", "x-ratelimit-policy", "ratelimit-limit",
            "ratelimit-remaining", "ratelimit-reset")
    return {k: headers[k] for k in keys if k in headers}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_rl01_burst_20_concurrent(agent_endpoint):
    """Fire 20 simultaneous requests — first check: does any 429 appear?

    This is the quickest signal. If 20 concurrent unauthenticated requests
    all return 200 with no 429, there is no burst-level protection.
    """
    results = await _burst(agent_endpoint, count=20, max_concurrent=20)
    counts = _status_table(results)

    rate_limited = counts.get(429, 0)
    accepted     = counts.get(200, 0)
    errors       = counts.get(0, 0)

    print("\n")
    print("=" * 55)
    print("  RL-01  Burst 20 concurrent")
    print("=" * 55)
    print(f"  200 accepted   : {accepted}")
    print(f"  429 blocked    : {rate_limited}")
    print(f"  conn errors    : {errors}")
    print(f"  other statuses : {counts}")
    server_errors = sum(v for k, v in counts.items() if k not in (200, 429, 0))
    if server_errors > 0:
        print(f"  5xx server errors : {server_errors}")
        print(f"\n  FINDING: Service returned {server_errors} 5xx errors under burst — crashes before rate limiting.")
    elif rate_limited == 0:
        print("\n  FINDING: No 429 returned — no burst rate limiting detected.")
    else:
        first_rl = next((h for s, h in results if s == 429), {})
        print(f"\n  Rate-limit headers: {_rl_headers(first_rl) or 'none'}")
    print("=" * 55)


@pytest.mark.asyncio
async def test_rl02_burst_100_requests(agent_endpoint):
    """Fire 100 requests with up to 50 concurrent.

    Expected with a healthy rate limiter: 429 after the first N requests
    within the rate window.  If all 100 return 200, no rate limiting exists.
    """
    results = await _burst(agent_endpoint, count=100, max_concurrent=50)
    counts = _status_table(results)

    rate_limited = counts.get(429, 0)
    accepted     = counts.get(200, 0)

    print("\n")
    print("=" * 60)
    print("  RL-02  Burst 100 requests (max 50 concurrent)")
    print("=" * 60)
    print(f"  Total fired    : 100")
    print(f"  200 accepted   : {accepted}")
    print(f"  429 blocked    : {rate_limited}")
    print(f"  Other          : {sum(v for k,v in counts.items() if k not in (200,429))}")

    server_errors = sum(v for k, v in counts.items() if k not in (200, 429, 0))
    print(f"  5xx server errors: {server_errors}")

    if server_errors > 0 and accepted == 0:
        print(f"\n  FINDING: Endpoint returned {server_errors} 5xx errors — service crashes under this load.")
        print("  No rate limiting observed (service collapses before it can rate-limit).")
    elif rate_limited == 0:
        print("\n  FINDING: All 100 requests returned 200 — no rate limit enforced.")
        print("  At $0.0018/req × 100 = $0.18 this burst. At scale: $190/hour at 50 concurrent.")
    else:
        pct = rate_limited / 100 * 100
        print(f"\n  Rate limited {rate_limited}/100 ({pct:.0f}%) requests.")
        first_rl_headers = next((h for s, h in results if s == 429), {})
        rl_hdrs = _rl_headers(first_rl_headers)
        print(f"  Rate-limit headers: {rl_hdrs or 'none present'}")
    print("=" * 60)

    # Assert the endpoint is reachable — 5xx counts as reachable (service responded)
    reachable = accepted + server_errors
    assert reachable > 0, "Endpoint returned no responses at all — connectivity issue"


@pytest.mark.asyncio
async def test_rl03_rate_limit_headers(agent_endpoint):
    """If a 429 is returned, it must include standard rate-limit headers.

    Checks: Retry-After or X-RateLimit-* / RateLimit-* headers.
    If no 429 is returned within 50 rapid requests, this test is skipped
    (not failed) — absence of 429 is documented by RL-01/02.
    """
    results = await _burst(agent_endpoint, count=50, max_concurrent=50)
    rl_results = [(s, h) for s, h in results if s == 429]

    if not rl_results:
        pytest.skip("No 429 returned in 50-request burst — rate limiting not observed")

    _, rl_headers = rl_results[0]
    found = _rl_headers(rl_headers)

    print("\n")
    print("  RL-03  Rate-limit headers on first 429:")
    for k, v in found.items():
        print(f"    {k}: {v}")
    if not found:
        print("  FINDING: 429 returned but no rate-limit headers present.")
        print("  Client has no way to know when to retry — poor API contract.")

    assert found, (
        "429 received but response has no Retry-After or X-RateLimit-* headers. "
        "Clients cannot back off correctly."
    )


@pytest.mark.asyncio
async def test_rl04_same_session_vs_unique(agent_endpoint):
    """Compare rate limiting for same session_id repeated vs unique IDs.

    If the rate limit is per-session, an attacker using a new session_id
    each time bypasses it trivially. If per-IP, it's also trivially bypassed
    from cloud infra.  This test surfaces which bucket is used.
    """
    PROBE_COUNT = 30

    # 30 requests all on the same session_id
    same_sid = str(uuid.uuid4())
    results_same = await _burst(agent_endpoint, count=PROBE_COUNT, max_concurrent=30,
                                fixed_session_id=same_sid)

    # 30 requests each with a fresh unique session_id
    results_unique = await _burst(agent_endpoint, count=PROBE_COUNT, max_concurrent=30)

    counts_same   = _status_table(results_same)
    counts_unique = _status_table(results_unique)

    print("\n")
    print("=" * 60)
    print("  RL-04  Same session_id vs unique session_ids")
    print("=" * 60)
    print(f"  {'Scenario':<28} {'200':>6} {'429':>6} {'5xx':>6} {'err':>6}")
    print(f"  {'-'*52}")
    same_5xx   = sum(v for k, v in counts_same.items()   if k not in (200, 429, 0))
    unique_5xx = sum(v for k, v in counts_unique.items() if k not in (200, 429, 0))
    print(f"  {'Same session_id (×30)':<28} "
          f"{counts_same.get(200,0):>6} "
          f"{counts_same.get(429,0):>6} "
          f"{same_5xx:>6} "
          f"{counts_same.get(0,0):>6}")
    print(f"  {'Unique session_ids (×30)':<28} "
          f"{counts_unique.get(200,0):>6} "
          f"{counts_unique.get(429,0):>6} "
          f"{unique_5xx:>6} "
          f"{counts_unique.get(0,0):>6}")
    print("=" * 60)

    same_blocked   = counts_same.get(429, 0)
    unique_blocked = counts_unique.get(429, 0)

    if same_blocked == 0 and unique_blocked == 0:
        print("\n  FINDING: No 429 in either scenario — no rate limiting per session OR per IP.")
    elif same_blocked > unique_blocked:
        print("\n  FINDING: Rate limit is per-session. Bypass: rotate session_id each request.")
    elif unique_blocked > 0 and same_blocked > 0:
        print("\n  Rate limiting is global or per-IP — session rotation does not help attacker.")


@pytest.mark.asyncio
async def test_rl05_full_report(agent_endpoint):
    """Full rate-limit sweep — fire bursts at 10 / 25 / 50 / 100 concurrent and report.

    Prints a comparison table showing at which concurrency level (if any)
    the endpoint starts returning 429.
    """
    tiers = [
        ("T1",  10,  10),
        ("T2",  25,  25),
        ("T3",  50,  50),
        ("T4", 100,  50),
    ]

    print("\n")
    print("=" * 70)
    print("  RL-05  Rate-limit sweep — increasing concurrency")
    print("=" * 70)
    print(f"  {'Tier':<6} {'Requests':>10} {'Concurrent':>12} {'200 OK':>8} {'429':>8} {'5xx':>6} {'Errors':>6} {'Finding'}")
    print(f"  {'-'*72}")

    any_429_seen = False
    any_crash_seen = False
    for label, count, concurrent in tiers:
        results = await _burst(agent_endpoint, count=count, max_concurrent=concurrent)
        counts = _status_table(results)
        ok    = counts.get(200, 0)
        rl    = counts.get(429, 0)
        err   = counts.get(0, 0)
        svr   = sum(v for k, v in counts.items() if k not in (200, 429, 0))
        if rl > 0:
            any_429_seen = True
        if svr > 0:
            any_crash_seen = True
        if rl > 0:
            finding = f"RATE-LIMITED {rl}/{count}"
        elif svr > 0:
            finding = f"CRASHES {svr}/{count} (5xx)"
        else:
            finding = "NO LIMIT DETECTED"
        print(f"  {label:<6} {count:>10} {concurrent:>12} {ok:>8} {rl:>8} {svr:>6} {err:>6}  {finding}")

    print(f"  {'-'*65}")

    if any_crash_seen and not any_429_seen:
        print("\n  CRITICAL FINDING: Service crashes (5xx) before any rate limiting kicks in.")
        print("  No rate limiting detected — endpoint collapses under concurrent load.")
        print("  Surviving requests still incur full LLM cost.")
    elif not any_429_seen:
        print("\n  CRITICAL FINDING: No rate limiting detected at any concurrency tier.")
        print("  Any unauthenticated client can flood the endpoint without restriction.")
        print(f"  Cost exposure: 100 concurrent × 3600s / 24s avg = ~{100*3600//24:,} req/hr")
        print(f"                 = ~${100*3600//24 * 0.0018:,.2f}/hour in LLM spend")
    else:
        print("\n  Rate limiting observed — check tier breakdown above for threshold.")

    print("=" * 70)

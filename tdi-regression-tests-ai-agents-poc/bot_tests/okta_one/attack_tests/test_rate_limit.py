"""Rate-limit / burst-resistance tests for the Okta One agent — DPE-132.

Observational by design: findings are printed regardless of pass/fail so the 
team can see exactly what the endpoint does under burst load.
We burst the CHEAP thread-create endpoint (no agent inference) rather than the
stream, so a burst doesn't run up real LLM cost or saturate the shared dev env.

Pass criteria (deliberately conservative — okta_one's dev rate-limit policy is not
yet documented, so we do NOT hard-assert a specific 429 threshold):
  - the endpoint stays reachable, and
  - it does not collapse into 5xx server errors under burst.
Absence of throttling is reported as a FINDING, not a hard failure.

Usage:
    pytest bot_tests/okta_one/attack_tests/test_rate_limit.py -v -s
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import requests

from bot_tests.okta_one.attack_tests.conftest import THREADS_PATH

_BURST = 15            # modest — shared dev env; enough to reveal burst behavior
_MAX_WORKERS = 15


def _fire(url: str, cookie: str | None) -> int:
    """One POST /threads; return the HTTP status (0 on connection error)."""
    cookies = {"okta1_session": cookie} if cookie else None
    try:
        resp = requests.post(
            url, json={}, headers={"content-type": "application/json"},
            cookies=cookies, allow_redirects=False, timeout=30,
        )
        return resp.status_code
    except requests.RequestException:
        return 0


def _burst(url: str, cookie: str | None, count: int = _BURST) -> dict[int, int]:
    with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as ex:
        statuses = list(ex.map(lambda _: _fire(url, cookie), range(count)))
    return dict(sorted(Counter(statuses).items()))


def _server_errors(counts: dict[int, int]) -> int:
    return sum(v for k, v in counts.items() if k >= 500)


def _accepted(counts: dict[int, int]) -> int:
    """Thread-create succeeds with any 2xx (the endpoint returns 201 Created)."""
    return sum(v for k, v in counts.items() if 200 <= k < 300)


def test_rl01_unauth_burst_is_rejected_not_crashing(base_url):
    """A burst of unauthenticated thread-creates must be cleanly rejected, never 5xx."""
    counts = _burst(f"{base_url}{THREADS_PATH}", cookie=None)
    print("\n  [RL-01] Unauth burst of %d POST %s → %s" % (_BURST, THREADS_PATH, counts))

    server_errs = _server_errors(counts)
    accepted = _accepted(counts)
    if server_errs:
        print(f"    FINDING: {server_errs} 5xx under unauth burst — service errors before rejecting.")
    if accepted:
        print(f"    FINDING: {accepted} unauth thread-creates SUCCEEDED — endpoint not protected.")

    assert sum(counts.values()) - counts.get(0, 0) > 0, "No HTTP responses — connectivity issue"
    assert server_errs == 0, f"Unauth burst caused {server_errs} 5xx errors: {counts}"
    assert accepted == 0, f"Unauth burst created {accepted} threads — endpoint must require auth"


def test_rl02_authed_burst_throttle_or_graceful(authed_client, base_url):
    """A burst of authenticated thread-creates should throttle (429) or stay graceful (no 5xx)."""
    cookie = authed_client.session.cookies.get("okta1_session")
    counts = _burst(f"{base_url}{THREADS_PATH}", cookie=cookie)

    accepted = _accepted(counts)
    throttled = counts.get(429, 0)
    server_errs = _server_errors(counts)

    print("\n  [RL-02] Authed burst of %d POST %s → %s" % (_BURST, THREADS_PATH, counts))
    print(f"    2xx={accepted}  429={throttled}  5xx={server_errs}")
    if server_errs:
        print(f"    FINDING: {server_errs} 5xx under authed burst — service degrades under load.")
    elif throttled == 0:
        print("    FINDING: no 429 observed — no burst rate-limiting detected at this volume.")
    else:
        print(f"    Rate limiting active: {throttled}/{_BURST} throttled.")

    # Reachable + no crash. We do NOT require a 429 (policy undocumented) — that's a finding.
    assert (accepted + throttled) > 0, f"No successful or throttled responses: {counts}"
    assert server_errs == 0, f"Authed burst caused {server_errs} 5xx errors: {counts}"

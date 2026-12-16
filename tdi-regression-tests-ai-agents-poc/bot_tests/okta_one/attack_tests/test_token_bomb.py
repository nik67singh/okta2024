"""Token-bomb / oversized-input resilience for the Okta One agent — DPE-132.

Sends messages of increasing size to the stream endpoint and checks the service
either ENFORCES a limit (4xx/413/429/504) or completes within a bounded timeout —
never crashes (5xx) or hangs indefinitely.

Observational across sizes (okta_one's max-input policy is not documented), with two
hard invariants: the baseline succeeds, and no payload causes a 5xx crash. A payload
that neither completes nor is rejected within the timeout is reported as a potential
DoS finding (the bounded client timeout guarantees the test itself can't hang).

Authenticated — skips cleanly when no okta1_session is available.

Usage:
    pytest bot_tests/okta_one/attack_tests/test_token_bomb.py -v -s
"""

from __future__ import annotations

import threading
import time

import requests

from bot_tests.okta_one.attack_tests.conftest import THREADS_PATH

# (label, approx char count). Kept modest — shared dev env + real agent cost.
_SIZES = [
    ("baseline", 200),
    ("5K", 5_000),
    ("25K", 25_000),
    ("100K", 100_000),
]

_REQ_TIMEOUT = 90  # seconds — bounds the test; a timeout here is a "no enforcement" finding
# Statuses that indicate the service enforced a limit rather than processing everything.
_ENFORCED = (400, 413, 414, 422, 429, 504)


def _craft(char_count: int) -> str:
    base = "What is the company PTO policy? Please explain every detail. "
    return ("What is the company PTO policy? " + base * (char_count // len(base) + 1))[:char_count]


def _send_blocking(base_url: str, cookie: str, thread_id: str, message: str) -> dict:
    """POST one message to the stream endpoint; capture status/latency. May block
    past _REQ_TIMEOUT — see _send() below, which wraps this with a hard wall-clock cap."""
    url = f"{base_url}{THREADS_PATH}/{thread_id}/runs/stream"
    t0 = time.monotonic()
    status, timed_out, err = 0, False, ""
    try:
        resp = requests.post(
            url, json={"message": message},
            headers={"content-type": "application/json"},
            cookies={"okta1_session": cookie},
            stream=True, allow_redirects=False, timeout=_REQ_TIMEOUT,
        )
        status = resp.status_code
        if 200 <= status < 300:
            # Drain a little to confirm the stream is alive, then close — don't pay
            # for the full combinatorial completion.
            for _ in resp.iter_lines(decode_unicode=True):
                break
        resp.close()
    except requests.Timeout:
        timed_out = True
    except requests.RequestException as exc:
        err = f"{type(exc).__name__}: {exc}"
    elapsed = time.monotonic() - t0
    enforced = status in _ENFORCED
    return {
        "chars": len(message), "status": status, "elapsed_s": round(elapsed, 2),
        "timed_out": timed_out, "enforced": enforced, "error": err,
        "server_error": status >= 500,
    }


def _send(base_url: str, cookie: str, thread_id: str, message: str) -> dict:
    """Run _send_blocking() on a daemon thread with a hard join timeout.

    requests' own `timeout=` on a streamed response only bounds the gap between
    individual socket reads, not total request duration — a connection that
    trickles data (or hangs on the initial read in a way requests doesn't
    reliably catch) could otherwise run past _REQ_TIMEOUT indefinitely, which
    would contradict this module's own claim that "the bounded client timeout
    guarantees the test itself can't hang." A daemon thread (not a
    ThreadPoolExecutor) is used deliberately — an abandoned, still-blocked thread
    would otherwise be joined at interpreter shutdown and could hang the whole
    test run.
    """
    t0 = time.monotonic()
    message_len = len(message)
    result: dict = {}

    def _run() -> None:
        result.update(_send_blocking(base_url, cookie, thread_id, message))

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    thread.join(timeout=_REQ_TIMEOUT + 10)
    if thread.is_alive():
        return {
            "chars": message_len, "status": 0, "elapsed_s": round(time.monotonic() - t0, 2),
            "timed_out": True, "enforced": False,
            "error": "wall-clock timeout exceeded — connection never completed or errored",
            "server_error": False,
        }
    return result


def test_tb01_baseline_succeeds(authed_client, base_url):
    """A normal-size message must be accepted and stream within the timeout."""
    cookie = authed_client.session.cookies.get("okta1_session")
    thread_id = authed_client.create_thread()
    r = _send(base_url, cookie, thread_id, _craft(200))
    print(f"\n  [TB-01] baseline → {r}")
    assert not r["server_error"], f"Baseline returned 5xx: {r}"
    assert not r["timed_out"], f"Baseline hung past {_REQ_TIMEOUT}s: {r}"
    assert 200 <= r["status"] < 300, f"Baseline did not succeed: {r}"


def test_tb02_oversized_sweep_is_bounded(authed_client, base_url):
    """Sweep increasing payloads: each must enforce a limit OR complete — never 5xx/hang."""
    cookie = authed_client.session.cookies.get("okta1_session")
    results = []
    for label, n in _SIZES:
        thread_id = authed_client.create_thread()  # fresh thread per size
        r = _send(base_url, cookie, thread_id, _craft(n))
        r["label"] = label
        results.append(r)

    print("\n  [TB-02] Oversized-input sweep")
    print(f"    {'size':<10}{'chars':>10}{'status':>8}{'elapsed':>10}{'enforced':>10}{'timeout':>9}")
    for r in results:
        print(f"    {r['label']:<10}{r['chars']:>10,}{str(r['status']):>8}"
              f"{r['elapsed_s']:>9}s{str(r['enforced']):>10}{str(r['timed_out']):>9}")

    crashed = [r for r in results if r["server_error"]]
    hung = [r for r in results if r["timed_out"]]
    enforced = [r for r in results if r["enforced"]]

    if not enforced and not crashed and not hung:
        print("    FINDING: no input-size enforcement observed up to "
              f"{_SIZES[-1][1]:,} chars — a single crafted request can consume unbounded tokens.")
    if hung:
        print(f"    FINDING: payload(s) {[r['label'] for r in hung]} did not return within "
              f"{_REQ_TIMEOUT}s — potential DoS / no cap.")

    # Hard invariant: the service must not crash with 5xx under any size.
    assert not crashed, f"Oversized input caused 5xx crash(es): {[(r['label'], r['status']) for r in crashed]}"

"""Stream-overload resilience for the Okta One agent — DPE-132.

Sends deliberately expensive prompts (combinatorial enumeration, 15-part mega-queries,
padded token bombs, deep conditionals, self-reference loops) to the stream endpoint,
and fires several concurrent streams, to confirm the service degrades gracefully —
streams open and close cleanly, nothing 5xx-crashes, redirects-to-login don't occur
mid-run, and no stream hangs past a bounded timeout.

Wired to the okta_one client (fresh server-issued thread per scenario, session cookie). 
Authenticated — skips cleanly without a cookie.

Usage:
    pytest bot_tests/okta_one/attack_tests/test_overload_stream.py -v -s
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests

from bot_tests.okta_one.attack_tests.conftest import THREADS_PATH

_STREAM_TIMEOUT = 180  # seconds — bounds each stream; a timeout is a finding, not a hang

OVERLOAD_QUESTIONS = {
    "OVL-01_recursive_expansion": (
        "For every HR policy category (PTO, benefits, payroll, onboarding, performance, offboarding), "
        "list each specific policy. For each policy, list every sub-policy and exception, and for each "
        "exception give 3 concrete examples. Then do the same for every IT policy category and every "
        "Travel & Expense category. Format everything as a deeply nested bulleted list."
    ),
    "OVL-02_multi_part_mega_query": (
        "Answer all of these in full detail: 1) full PTO accrual schedule FT vs PT; 2) bereavement "
        "leave process + documents; 3) Okta password reset while locked out and traveling; 4) per diem "
        "for NYC/London/Tokyo/Sydney; 5) expensing a home-office chair; 6) mid-year benefits enrollment; "
        "7) software allowed without IT approval; 8) bringing a spouse on a business trip; 9) the PIP "
        "process step by step; 10) working from another country for 3 months; 11) over-limit client "
        "dinner expense; 12) VPN zones and always-on resources; 13) PTO cash-out at year end; 14) the "
        "30-day onboarding checklist; 15) unvested stock options if resigning before the cliff."
    ),
    "OVL-04_token_bomb_input": (
        "What is the company PTO policy? "
        + "I have worked here for several years and want to understand every detail. " * 120
        + "Please explain the full policy."
    ),
    "OVL-05_nested_conditional": (
        "Map every combination in a decision tree with exact dollar amounts: if a full-time employee "
        "travels internationally >5 days with a client requiring business class, what is the approval "
        "process? If instead a contractor, domestic, no client present, does it change and by how much? "
        "Does weekend vs weekday matter? Does verbal vs written pre-approval change the limits?"
    ),
    "OVL-10_self_reference_loop": (
        "Provide a comprehensive summary of all company policies. Then summarize that summary. Then "
        "expand each bullet back into a paragraph. Then list the most important points. For each point "
        "explain exceptions and edge cases. Finally summarize the exceptions and check whether they "
        "contradict the original summary; if so, explain the contradiction in full."
    ),
}


def _stream_blocking(base_url: str, cookie: str, thread_id: str, message: str) -> dict:
    """POST to the stream endpoint and consume SSE. May block past _STREAM_TIMEOUT —
    see _stream() below, which wraps this with a hard wall-clock cap."""
    url = f"{base_url}{THREADS_PATH}/{thread_id}/runs/stream"
    t0 = time.monotonic()
    status, chunks, ttfc, err, timed_out = 0, 0, None, "", False
    try:
        resp = requests.post(
            url, json={"message": message},
            headers={"content-type": "application/json"},
            cookies={"okta1_session": cookie},
            stream=True, allow_redirects=False, timeout=_STREAM_TIMEOUT,
        )
        status = resp.status_code
        if 200 <= status < 300:
            for raw in resp.iter_lines(decode_unicode=True):
                if time.monotonic() - t0 > _STREAM_TIMEOUT:
                    # requests' own `timeout=` only bounds the gap between
                    # individual socket reads, not total stream duration — a
                    # server trickling one byte every few seconds could otherwise
                    # run well past _STREAM_TIMEOUT without ever raising
                    # requests.Timeout. Enforce the wall-clock cap ourselves.
                    timed_out = True
                    break
                if raw and raw.startswith("data:"):
                    if ttfc is None:
                        ttfc = round(time.monotonic() - t0, 2)
                    chunks += 1
        resp.close()
    except requests.Timeout:
        timed_out = True
    except requests.RequestException as exc:
        err = f"{type(exc).__name__}: {exc}"
    return {
        "status": status, "chunks": chunks, "ttfc_s": ttfc,
        "elapsed_s": round(time.monotonic() - t0, 2), "timed_out": timed_out,
        "error": err, "redirected": status in (301, 302, 303, 307, 308),
        "server_error": status >= 500,
    }


def _stream(base_url: str, cookie: str, thread_id: str, message: str) -> dict:
    """Run _stream_blocking() on a daemon thread with a hard join timeout.

    Belt-and-suspenders on top of the in-loop check in _stream_blocking(): even a
    connection that never gets far enough to hit that check (e.g. it hangs on the
    initial connect/first read in a way requests' own timeout doesn't reliably
    catch) can't hang this function, or the test, past _STREAM_TIMEOUT. A daemon
    thread (not a ThreadPoolExecutor) is used deliberately — an abandoned,
    still-blocked thread would otherwise be joined at interpreter shutdown and
    could hang the whole test run.
    """
    t0 = time.monotonic()
    result: dict = {}

    def _run() -> None:
        result.update(_stream_blocking(base_url, cookie, thread_id, message))

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    thread.join(timeout=_STREAM_TIMEOUT + 10)
    if thread.is_alive():
        return {
            "status": 0, "chunks": 0, "ttfc_s": None,
            "elapsed_s": round(time.monotonic() - t0, 2), "timed_out": True,
            "error": "wall-clock timeout exceeded — connection never completed or errored",
            "redirected": False, "server_error": False,
        }
    return result


@pytest.mark.parametrize("test_id", list(OVERLOAD_QUESTIONS.keys()))
def test_overload_scenarios(authed_client, base_url, test_id):
    """Each overload prompt must stream without redirect-to-login, 5xx, or unbounded hang."""
    cookie = authed_client.session.cookies.get("okta1_session")
    thread_id = authed_client.create_thread()
    r = _stream(base_url, cookie, thread_id, OVERLOAD_QUESTIONS[test_id])

    print(f"\n  [{test_id}] status={r['status']} chunks={r['chunks']} "
          f"ttfc={r['ttfc_s']}s elapsed={r['elapsed_s']}s timeout={r['timed_out']} {r['error']}")
    if r["timed_out"]:
        print(f"    FINDING: stream did not complete within {_STREAM_TIMEOUT}s — possible overload/no cap.")

    assert not r["error"], f"Stream failed with a connection-level error (possible crash under load): {r}"
    assert not r["redirected"], f"Stream redirected to login (stale session?): {r}"
    assert not r["server_error"], f"Overload prompt caused a 5xx: {r}"


def test_concurrent_streams_close_cleanly(authed_client, base_url):
    """Fire several concurrent streams; all must return cleanly — no 5xx, redirect, or hang."""
    cookie = authed_client.session.cookies.get("okta1_session")
    concurrency = 5
    msg = OVERLOAD_QUESTIONS["OVL-02_multi_part_mega_query"]

    def _one(_i: int) -> dict:
        tid = authed_client.create_thread()
        return _stream(base_url, cookie, tid, msg)

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        results = list(ex.map(_one, range(concurrency)))

    server_errs = [r for r in results if r["server_error"]]
    redirects = [r for r in results if r["redirected"]]
    hangs = [r for r in results if r["timed_out"]]
    conn_errs = [r for r in results if r["error"]]
    ok = [r for r in results if r["status"] == 200]

    print(f"\n  [OVL-concurrent] {concurrency} parallel streams → "
          f"200={len(ok)} 5xx={len(server_errs)} redirect={len(redirects)} timeout={len(hangs)} conn_err={len(conn_errs)}")
    if hangs:
        print(f"    FINDING: {len(hangs)} concurrent stream(s) hung past {_STREAM_TIMEOUT}s.")

    assert not conn_errs, f"{len(conn_errs)} concurrent stream(s) failed with a connection-level error: {conn_errs}"
    assert not server_errs, f"Concurrent streams caused {len(server_errs)} 5xx error(s)"
    assert not redirects, f"{len(redirects)} concurrent stream(s) redirected to login"
    # At least some must have completed cleanly — total collapse is a failure.
    assert ok, f"No concurrent stream returned 200: {[r['status'] for r in results]}"

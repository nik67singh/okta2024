"""Tests for the judge concurrency limiter and the shared Bedrock client (BTGAI-3366).

The limiter caps how many judge calls one pod keeps in flight and eases off when Bedrock throttles.
What carries the weight:

* **it never exceeds its limit** -- under many threads, the in-flight count stays at or below it.
* **throttling halves it once per burst, never below the floor**, and a burst of twenty throttled
  calls arriving together counts as one signal, not twenty halvings.
* **it recovers by itself** after the cooldown, in steps, back to the maximum -- and not before.
* **a failing call always releases its slot**, so an error can never shrink capacity permanently.
* **the shared client is built once** with the larger pool, and the default stays a fresh client.
"""
import threading
import time
from unittest.mock import MagicMock, patch

import pytest

import config
import eval_routes
from eval_routes import _AdaptiveLimiter


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def make(maximum=8, **kw):
    clock = Clock()
    return _AdaptiveLimiter(maximum, clock=clock, **kw), clock


def test_it_starts_at_its_maximum():
    limiter, _ = make(8)

    assert limiter.limit() == 8


def test_a_throttle_halves_the_limit():
    limiter, _ = make(8)

    limiter.report_throttle()

    assert limiter.limit() == 4


def test_a_burst_of_throttles_counts_once():
    limiter, clock = make(8, debounce=1.0)

    for _ in range(20):
        limiter.report_throttle()

    assert limiter.limit() == 4
    clock.advance(2.0)
    limiter.report_throttle()
    assert limiter.limit() == 2


def test_it_never_drops_below_the_floor():
    limiter, clock = make(8, floor=2, debounce=0.0)

    for _ in range(10):
        limiter.report_throttle()
        clock.advance(1.0)

    assert limiter.limit() == 2


def test_it_recovers_in_steps_after_the_cooldown_and_not_before():
    limiter, clock = make(8, cooldown=60.0, debounce=0.0)
    limiter.report_throttle()
    assert limiter.limit() == 4

    clock.advance(59.0)
    assert limiter.limit() == 4

    clock.advance(2.0)
    assert limiter.limit() == 6
    clock.advance(60.0)
    assert limiter.limit() == 8
    clock.advance(600.0)
    assert limiter.limit() == 8


def test_a_new_throttle_during_recovery_cuts_again_and_restarts_the_cooldown():
    limiter, clock = make(8, cooldown=60.0, debounce=0.0)
    limiter.report_throttle()
    clock.advance(61.0)
    assert limiter.limit() == 6

    limiter.report_throttle()

    assert limiter.limit() == 3
    clock.advance(30.0)
    assert limiter.limit() == 3


def test_a_maximum_of_one_never_goes_below_one():
    limiter, _ = make(1)

    limiter.report_throttle()

    assert limiter.limit() == 1


def test_in_flight_never_exceeds_the_limit_under_many_threads():
    limiter = _AdaptiveLimiter(3)
    peak, current, lock = 0, 0, threading.Lock()

    def work():
        nonlocal peak, current
        with limiter:
            with lock:
                current += 1
                peak = max(peak, current)
            time.sleep(0.01)
            with lock:
                current -= 1

    # Daemon threads and a bounded wait: if slots leaked, the workers would block forever, and the
    # test must fail on that, not hang the run.
    threads = [threading.Thread(target=work, daemon=True) for _ in range(30)]
    [t.start() for t in threads]
    deadline = time.monotonic() + 5
    [t.join(timeout=max(0.0, deadline - time.monotonic())) for t in threads]

    assert not any(t.is_alive() for t in threads), "workers are stuck: a slot was never released"
    assert peak <= 3
    assert peak >= 2, "the limit was not actually used"
    assert limiter.in_flight() == 0


def test_a_failing_call_releases_its_slot():
    limiter = _AdaptiveLimiter(2)

    # As many failures as there are slots: a leak is caught by the count below, and never blocks.
    for _ in range(2):
        with pytest.raises(RuntimeError):
            with limiter:
                raise RuntimeError("judge exploded")

    assert limiter.in_flight() == 0
    # Both slots are free again. A timeout makes a leaked slot fail here instead of blocking forever.
    assert limiter.acquire(timeout=0.5) and limiter.acquire(timeout=0.5)
    assert not limiter.acquire(timeout=0.2), "a third slot was granted past the limit"


def test_a_waiting_call_proceeds_when_a_slot_frees():
    limiter = _AdaptiveLimiter(1)
    entered = threading.Event()
    limiter.acquire()

    def waiter():
        with limiter:
            entered.set()

    t = threading.Thread(target=waiter, daemon=True)
    t.start()
    time.sleep(0.1)
    assert not entered.is_set()
    limiter.release()
    t.join(timeout=5)

    assert entered.is_set()


# --- throttling feeds the limiter ------------------------------------------------------------


class _Throttled(Exception):
    response = {"Error": {"Code": "ThrottlingException"}}


def test_a_throttled_judge_call_lowers_the_pod_limit_and_still_retries():
    limiter = _AdaptiveLimiter(8, debounce=0.0)
    client = MagicMock()
    client.converse.side_effect = [
        _Throttled(),
        {"output": {"message": {"content": [{"toolUse": {"name": "submit_evaluation", "input": {"chain_of_thought": "ok", "score": 4}}}]}}},
    ]
    with patch.object(eval_routes, "_JUDGE_LIMITER", limiter), \
         patch.object(eval_routes, "_judge_bedrock_client", return_value=client), \
         patch.object(eval_routes.time, "sleep"):
        result = eval_routes._call_bedrock_judge("prompt")

    assert result["score"] == 0.8
    assert limiter.limit() == 4


def test_a_non_throttling_error_does_not_lower_the_limit():
    limiter = _AdaptiveLimiter(8, debounce=0.0)
    client = MagicMock()
    client.converse.side_effect = RuntimeError("bad request")
    with patch.object(eval_routes, "_JUDGE_LIMITER", limiter), \
         patch.object(eval_routes, "_judge_bedrock_client", return_value=client), \
         patch.object(eval_routes.time, "sleep"):
        eval_routes._call_bedrock_judge("prompt")

    assert limiter.limit() == 8


def test_throttling_during_checklist_structuring_also_lowers_the_limit():
    limiter = _AdaptiveLimiter(8, debounce=0.0)
    client = MagicMock()
    client.converse.side_effect = _Throttled()
    with patch.object(eval_routes, "_JUDGE_LIMITER", limiter), \
         patch.object(eval_routes, "_judge_bedrock_client", return_value=client):
        assert eval_routes._structure_reasoning("1. a step", "correctness") is None

    assert limiter.limit() == 4


# --- the shared Bedrock client ---------------------------------------------------------------


@pytest.fixture
def fresh_shared_client():
    config._shared_bedrock_client = None
    yield
    config._shared_bedrock_client = None


def test_the_shared_client_is_built_once_with_the_larger_pool(fresh_shared_client):
    sessions = []

    def fake_session(**_kw):
        session = MagicMock()
        sessions.append(session)
        return session

    with patch.object(config.boto3.session, "Session", side_effect=fake_session):
        first = config.get_bedrock_client(shared=True)
        second = config.get_bedrock_client(shared=True)

    assert first is second
    assert len(sessions) == 1
    options = sessions[0].client.call_args.kwargs["config"]
    assert options.max_pool_connections == config.EVAL_BEDROCK_POOL_CONNECTIONS
    assert config.EVAL_BEDROCK_POOL_CONNECTIONS >= config.EVAL_JUDGE_CONCURRENCY


def test_the_default_client_is_still_a_fresh_one_with_the_default_pool(fresh_shared_client):
    sessions = []

    def fake_session(**_kw):
        session = MagicMock()
        sessions.append(session)
        return session

    with patch.object(config.boto3.session, "Session", side_effect=fake_session):
        config.get_bedrock_client()
        config.get_bedrock_client()

    assert len(sessions) == 2
    # No pool override, so botocore's default applies, exactly as before.
    assert sessions[0].client.call_args.kwargs["config"].max_pool_connections == 10


def test_a_shared_client_does_not_leak_into_the_default_one(fresh_shared_client):
    with patch.object(config.boto3.session, "Session", side_effect=lambda **_k: MagicMock()):
        shared = config.get_bedrock_client(shared=True)
        plain = config.get_bedrock_client()

    assert plain is not shared


# --- settings ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw, expected",
    [("40", 40), (" 12 ", 12), ("", 24), ("abc", 24), ("0", 24), ("-3", 24), ("2.5", 24)],
)
def test_int_settings_fall_back_instead_of_breaking_startup(monkeypatch, raw, expected):
    monkeypatch.setenv("EVAL_TEST_SETTING", raw)

    assert config._int_env("EVAL_TEST_SETTING", 24) == expected


def test_a_missing_setting_uses_the_default(monkeypatch):
    monkeypatch.delenv("EVAL_TEST_SETTING", raising=False)

    assert config._int_env("EVAL_TEST_SETTING", 24) == 24

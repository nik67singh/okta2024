import time

import pytest
from prometheus_client import REGISTRY

from okta.tdi.external.common.metrics import (
    CounterMetric,
    GaugeMetric,
    HistogramMetric,
    counter,
    gauge,
    get_gauge,
    histogram,
)

# ── Helpers ───────────────────────────────────────────────────────────────────

_G = GaugeMetric("test_gauge_metric", "test gauge")
_C = CounterMetric("test_counter_metric", "test counter")
_H = HistogramMetric("test_histogram_metric", "test histogram", buckets=(0.1, 0.5, 1.0, float("inf")))


def _gauge_value() -> float:
    return REGISTRY.get_sample_value("test_gauge_metric") or 0.0


def _counter_value() -> float:
    return REGISTRY.get_sample_value("test_counter_metric_total") or 0.0


def _histogram_count() -> float:
    return REGISTRY.get_sample_value("test_histogram_metric_count") or 0.0


@pytest.fixture(autouse=True)
def reset_gauge():
    if g := get_gauge(_G):
        g.set(0)
    yield
    if g := get_gauge(_G):
        g.set(0)


# ── gauge decorator ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_gauge_increments_and_decrements():
    observed = []

    @gauge(_G)
    async def fn():
        observed.append(_gauge_value())

    await fn()
    assert observed == [1.0]
    assert _gauge_value() == 0.0


@pytest.mark.asyncio
async def test_gauge_decrements_on_exception():
    @gauge(_G)
    async def fn():
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        await fn()

    assert _gauge_value() == 0.0


@pytest.mark.asyncio
async def test_gauge_held_across_stream_chunks():
    observed = []

    @gauge(_G)
    async def fn():
        yield 1
        yield 2

    async for _ in fn():
        observed.append(_gauge_value())

    assert observed == [1.0, 1.0]
    assert _gauge_value() == 0.0


@pytest.mark.asyncio
async def test_gauge_decrements_on_stream_exception():
    @gauge(_G)
    async def fn():
        yield 1
        raise RuntimeError("stream error")

    with pytest.raises(RuntimeError):
        async for _ in fn():
            pass

    assert _gauge_value() == 0.0


# ── Safety contract: decorator must never cause a failure ─────────────────────

@pytest.mark.asyncio
async def test_on_enter_error_does_not_prevent_function_call():
    """If on_enter raises, the wrapped function must still be called."""
    from okta.tdi.external.common.metrics import _wrap_async

    called = []

    async def fn():
        called.append(True)
        return "result"

    wrapped = _wrap_async(fn,
                          on_enter=lambda: (_ for _ in ()).throw(RuntimeError("on_enter exploded")),
                          on_exit=lambda _: None)

    result = await wrapped()
    assert called == [True]
    assert result == "result"


@pytest.mark.asyncio
async def test_on_exit_error_is_swallowed():
    """If on_exit raises, the error must not propagate to the caller."""
    from okta.tdi.external.common.metrics import _wrap_async

    async def fn():
        return "ok"

    wrapped = _wrap_async(fn,
                          on_enter=lambda: None,
                          on_exit=lambda _: (_ for _ in ()).throw(RuntimeError("on_exit exploded")))

    result = await wrapped()
    assert result == "ok"


@pytest.mark.asyncio
async def test_function_exception_propagates_even_when_on_exit_raises():
    """Function errors must propagate regardless of on_exit errors."""
    from okta.tdi.external.common.metrics import _wrap_async

    async def fn():
        raise ValueError("real error")

    wrapped = _wrap_async(fn,
                          on_enter=lambda: None,
                          on_exit=lambda _: (_ for _ in ()).throw(RuntimeError("on_exit exploded")))

    with pytest.raises(ValueError, match="real error"):
        await wrapped()


@pytest.mark.asyncio
async def test_on_enter_error_is_swallowed_for_async_gen():
    """on_enter error must be swallowed for async generators too."""
    called = []

    async def gen():
        called.append(True)
        yield 1

    from okta.tdi.external.common.metrics import _wrap_async
    wrapped = _wrap_async(gen,
                          on_enter=lambda: (_ for _ in ()).throw(RuntimeError("on_enter exploded")),
                          on_exit=lambda _: None)

    results = [x async for x in wrapped()]
    assert called == [True]
    assert results == [1]


@pytest.mark.asyncio
async def test_on_exit_error_swallowed_for_async_gen():
    """on_exit error must be swallowed for async generators."""
    async def gen():
        yield 1

    from okta.tdi.external.common.metrics import _wrap_async
    wrapped = _wrap_async(gen,
                          on_enter=lambda: None,
                          on_exit=lambda _: (_ for _ in ()).throw(RuntimeError("on_exit exploded")))

    results = [x async for x in wrapped()]
    assert results == [1]


# ── counter decorator ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_counter_increments_on_completion():
    @counter(_C)
    async def fn():
        return "done"

    before = _counter_value()
    await fn()
    assert _counter_value() == before + 1.0


@pytest.mark.asyncio
async def test_counter_increments_on_exception():
    """counter uses finally so it counts every call, including failed ones."""
    @counter(_C)
    async def fn():
        raise RuntimeError("fail")

    before = _counter_value()
    with pytest.raises(RuntimeError):
        await fn()

    assert _counter_value() == before + 1.0


# ── histogram decorator ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_histogram_records_observation():
    @histogram(_H)
    async def fn():
        return "done"

    before = _histogram_count()
    await fn()
    assert _histogram_count() == before + 1.0


@pytest.mark.asyncio
async def test_histogram_records_duration_in_correct_bucket():
    @histogram(_H)
    async def fn():
        time.sleep(0.05)

    await fn()
    # 0.05s should land in the 0.1s bucket (le=0.1), not the 0.5s or higher
    in_01 = REGISTRY.get_sample_value("test_histogram_metric_bucket", {"le": "0.1"}) or 0.0
    assert in_01 >= 1.0


# ── registry deduplication ────────────────────────────────────────────────────

def test_gauge_decorator_applied_twice_does_not_raise():
    """Applying gauge to two functions with the same metric must not raise duplicate registration."""
    @gauge(_G)
    async def fn1():
        pass

    @gauge(_G)
    async def fn2():
        pass

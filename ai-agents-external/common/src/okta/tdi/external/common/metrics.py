import inspect
import time
from dataclasses import dataclass, field
from functools import wraps
from typing import Callable

from prometheus_client import Counter, Gauge, Histogram

# ── Metric definitions ────────────────────────────────────────────────────────

@dataclass(frozen=True)
class GaugeMetric:
    name: str
    description: str


@dataclass(frozen=True)
class CounterMetric:
    name: str
    description: str


@dataclass(frozen=True)
class HistogramMetric:
    name: str
    description: str
    buckets: tuple = field(default_factory=lambda: Histogram.DEFAULT_BUCKETS)


# ── Metric catalogs ───────────────────────────────────────────────────────────

class GaugeMetrics:
    active_backend_calls = GaugeMetric(
        "api_active_backend_calls",
        "Number of in-flight requests to the LangGraph backend from this pod",
    )


class CounterMetrics:
    pass  # add entries as needed


class HistogramMetrics:
    pass  # add entries as needed


# ── Internal registry ─────────────────────────────────────────────────────────

_gauges: dict[str, Gauge] = {}
_counters: dict[str, Counter] = {}
_histograms: dict[str, Histogram] = {}


def get_gauge(metric: GaugeMetric | str) -> Gauge | None:
    name = metric.name if isinstance(metric, GaugeMetric) else metric
    return _gauges.get(name)


# ── Shared async wrapper ──────────────────────────────────────────────────────

def _wrap_async(func, on_enter: Callable, on_exit: Callable):
    """Wraps an async function or async generator with enter/exit callbacks.

    on_enter() is called before the function; its return value is passed to on_exit(ctx).
    Errors in on_enter/on_exit are swallowed — the wrapped function always runs and
    its exceptions propagate normally.
    """
    if inspect.isasyncgenfunction(func):
        @wraps(func)
        async def async_gen_wrapper(*args, **kwargs):
            ctx = None
            try:
                ctx = on_enter()
            except Exception:
                pass
            try:
                async for item in func(*args, **kwargs):
                    yield item
            finally:
                try:
                    on_exit(ctx)
                except Exception:
                    pass
        return async_gen_wrapper

    @wraps(func)
    async def wrapper(*args, **kwargs):
        ctx = None
        try:
            ctx = on_enter()
        except Exception:
            pass
        try:
            return await func(*args, **kwargs)
        finally:
            try:
                on_exit(ctx)
            except Exception:
                pass
    return wrapper


# ── Public decorators (one per prometheus type) ───────────────────────────────

def gauge(metric: GaugeMetric):
    """Tracks in-flight calls: increments on enter, decrements on exit."""
    if metric.name not in _gauges:
        _gauges[metric.name] = Gauge(metric.name, metric.description)
    g = _gauges[metric.name]

    def decorator(func):
        return _wrap_async(func, lambda: g.inc(), lambda _: g.dec())
    return decorator


def counter(metric: CounterMetric):
    """Increments a counter each time the decorated function completes."""
    if metric.name not in _counters:
        _counters[metric.name] = Counter(metric.name, metric.description)
    c = _counters[metric.name]

    def decorator(func):
        return _wrap_async(func, lambda: None, lambda _: c.inc())
    return decorator


def histogram(metric: HistogramMetric):
    """Records the wall-clock duration of each call in seconds."""
    if metric.name not in _histograms:
        _histograms[metric.name] = Histogram(metric.name, metric.description, buckets=metric.buckets)
    h = _histograms[metric.name]

    def decorator(func):
        return _wrap_async(func, lambda: time.monotonic(), lambda start: h.observe(time.monotonic() - start) if start is not None else None)
    return decorator

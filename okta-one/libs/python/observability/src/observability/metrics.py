"""
CloudWatch Embedded Metric Format (EMF) utility.

Emits metrics as structured JSON logs with the ``_aws`` metadata block.
CloudWatch automatically extracts these as custom metrics without needing
a separate PutMetricData API call.

Usage::

    from observability import emit_metric

    emit_metric(
        "MCPCallLatency",
        latency_ms,
        unit="Milliseconds",
        dimensions={"mcp_name": tool_name, "domain": domain},
    )

All EMF logs are written through the structlog pipeline so they inherit
the same JSON formatter, request context, and stdout destination configured
by ``configure_logging()``.

Reference: https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch_Embedded_Metric_Format_Specification.html
"""

from __future__ import annotations

import time
from typing import Optional

import structlog

logger = structlog.get_logger("observability.metrics")

_NAMESPACE: str | None = None


def _set_namespace(ns: str) -> None:
    """Called by configure_logging() to set the EMF namespace."""
    global _NAMESPACE
    _NAMESPACE = ns


def _get_namespace() -> str:
    """Return the configured namespace, raising if not set."""
    if _NAMESPACE is None:
        raise RuntimeError(
            "EMF metric namespace not configured. "
            "Pass emf_namespace to configure_logging() or set "
            "EMF_METRIC_NAMESPACE env var."
        )
    return _NAMESPACE


def emit_metric(
    metric_name: str,
    value: float | int,
    *,
    unit: str = "None",
    dimensions: Optional[dict[str, str]] = None,
    namespace: Optional[str] = None,
    extra_fields: Optional[dict] = None,
) -> None:
    """Emit a single CloudWatch EMF metric via the structured logger.

    Parameters
    ----------
    metric_name:
        The CloudWatch metric name (e.g. ``MCPCallLatency``).
    value:
        The numeric metric value.
    unit:
        CloudWatch unit.  Common values: ``Milliseconds``, ``Count``,
        ``Percent``, ``None``.
    dimensions:
        Key/value pairs that become CloudWatch metric dimensions.
        Keep cardinality low — high-cardinality dimensions increase cost.
    namespace:
        Override the default EMF namespace.
    extra_fields:
        Additional fields to include in the log record (for Splunk search).
        These do NOT become CloudWatch dimensions.
    """
    dims = dict(dimensions) if dimensions else {}
    fields = dict(extra_fields) if extra_fields else {}

    # thread_id is too high-cardinality to ever become a CloudWatch dimension.
    # Demote it to a plain (searchable, non-dimension) field regardless of
    # whether it arrived via dimensions, extra_fields, or the bound request
    # context — so metrics stay correlatable with their logs without any
    # call site being able to accidentally inflate metric cardinality/cost.
    if "thread_id" in dims:
        fields.setdefault("thread_id", dims.pop("thread_id"))
    elif "thread_id" not in fields:
        thread_id = structlog.contextvars.get_contextvars().get("thread_id")
        if thread_id:
            fields["thread_id"] = thread_id

    ns = namespace or _get_namespace()

    # Build the _aws EMF metadata block
    emf_block: dict = {
        "_aws": {
            "Timestamp": time.time_ns() // 1_000_000,  # epoch ms
            "CloudWatchMetrics": [
                {
                    "Namespace": ns,
                    "Dimensions": [list(dims.keys())] if dims else [[]],
                    "Metrics": [
                        {"Name": metric_name, "Unit": unit},
                    ],
                }
            ],
        },
        # The metric value — key must match the Metrics[].Name
        metric_name: value,
    }

    # Dimension values must appear as top-level keys
    emf_block.update(dims)

    # Merge any extra fields for Splunk enrichment
    if fields:
        emf_block.update(fields)

    logger.info(f"emf:{metric_name}", **emf_block)


def emit_counter(
    metric_name: str,
    *,
    dimensions: Optional[dict[str, str]] = None,
    namespace: Optional[str] = None,
    extra_fields: Optional[dict] = None,
) -> None:
    """Convenience: emit a Count=1 metric."""
    emit_metric(
        metric_name,
        1,
        unit="Count",
        dimensions=dimensions,
        namespace=namespace,
        extra_fields=extra_fields,
    )

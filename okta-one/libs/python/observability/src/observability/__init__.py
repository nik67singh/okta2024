"""
observability — shared structured logging and CloudWatch EMF metrics.

Public API::

    from observability import (
        # Logging
        configure_logging,
        get_logger,
        flush_debug_buffer,
        get_diagnostic_buffer,
        refresh_env_secrets,
        LogDepthExceededError,
        # Context
        set_request_context,
        set_skill_context,
        ensure_request_context,
        clear_context,
        bind_context,
        get_context_value,
        # Client / traffic tagging
        CLIENT_HEADER,
        CLIENT_SLACK,
        TRAFFIC_HEADER,
        DEFAULT_CLIENT,
        DEFAULT_TRAFFIC,
        CLIENTS,
        TRAFFIC_TYPES,
        normalize_client,
        normalize_traffic,
        # Metrics
        emit_metric,
        emit_counter,
    )
"""

from observability.client_context import (
    CLIENT_HEADER,
    CLIENT_SLACK,
    CLIENTS,
    DEFAULT_CLIENT,
    DEFAULT_TRAFFIC,
    TRAFFIC_HEADER,
    TRAFFIC_TYPES,
    normalize_client,
    normalize_traffic,
)
from observability.context import (
    bind_context,
    clear_context,
    ensure_request_context,
    get_context_value,
    set_request_context,
    set_skill_context,
)
from observability.logging_config import (
    DiagnosticBufferHandler,
    LogDepthExceededError,
    configure_logging,
    flush_debug_buffer,
    get_diagnostic_buffer,
    refresh_env_secrets,
)
from observability.metrics import emit_counter, emit_metric

import structlog


def get_logger(*args, **initial_values) -> structlog.stdlib.BoundLogger:
    """Return a structlog logger. Wrapper so consumers don't need to import structlog."""
    return structlog.get_logger(*args, **initial_values)

__all__ = [
    "configure_logging",
    "get_logger",
    "flush_debug_buffer",
    "get_diagnostic_buffer",
    "refresh_env_secrets",
    "LogDepthExceededError",
    "DiagnosticBufferHandler",
    "set_request_context",
    "set_skill_context",
    "ensure_request_context",
    "clear_context",
    "bind_context",
    "get_context_value",
    "CLIENT_HEADER",
    "CLIENT_SLACK",
    "TRAFFIC_HEADER",
    "DEFAULT_CLIENT",
    "DEFAULT_TRAFFIC",
    "CLIENTS",
    "TRAFFIC_TYPES",
    "normalize_client",
    "normalize_traffic",
    "emit_metric",
    "emit_counter",
]

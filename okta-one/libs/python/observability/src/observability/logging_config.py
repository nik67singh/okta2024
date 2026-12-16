"""
Structured JSON logging via structlog.

Call ``configure_logging()`` **once** at startup before any services are
instantiated.  Every ``structlog.get_logger(__name__)`` call throughout the
codebase will automatically emit single-line JSON to stdout enriched with
deployment metadata, request context, and skill context.

Design highlights
-----------------
* structlog processor pipeline — consistent JSON output, dev console mode.
* Contextvars (not threading.local) — propagates through asyncio/await.
* DiagnosticBufferHandler silently captures DEBUG records; they are flushed
  to stdout only when an ERROR (or higher) record arrives.
* Static deployment fields injected via a custom processor.
"""

from __future__ import annotations

import logging
import os
import re
import sys
from collections import deque
from typing import Optional

import structlog

from observability.client_context import normalize_client, normalize_traffic

# ---------------------------------------------------------------------------
# A.  Static deployment fields (read once at startup)
# ---------------------------------------------------------------------------

_static_fields: dict = {}


def _resolve_static_fields(
    service_name: Optional[str] = None,
    environment: Optional[str] = None,
    product: Optional[str] = None,
) -> dict:
    """Build the static deployment metadata dict.

    Values can be passed explicitly (API-style) or read from env vars
    (agent-style).  Raises if neither source provides a value.
    """
    svc = service_name or os.environ.get("SERVICE_NAME")
    if not svc:
        raise EnvironmentError(
            "service_name argument or SERVICE_NAME env var is required. "
            "Set it to a logical service name, e.g. 'my-agent'."
        )
    env = environment or os.environ.get("ENVIRONMENT")
    if not env:
        raise EnvironmentError(
            "environment argument or ENVIRONMENT env var is required. "
            "Set it to the deployment tier, e.g. 'dev', 'staging', or 'prod'."
        )
    prod = product or os.environ.get("PRODUCT")
    if not prod:
        raise EnvironmentError(
            "product argument or PRODUCT env var is required. "
            "Set it to the product name, e.g. 'okta-one'."
        )
    fields = {
        "product": prod,
        "service": svc,
        "environment": env,
        "aws_region": os.environ.get("AWS_REGION", "us-west-2"),
    }
    langsmith = os.environ.get("LANGSMITH_PROJECT") or os.environ.get("LANGCHAIN_PROJECT")
    if langsmith:
        fields["langsmith_project"] = langsmith
    return fields


# ---------------------------------------------------------------------------
# B.  Custom structlog processors
# ---------------------------------------------------------------------------

def _inject_static_fields(
    logger: logging.Logger,  # noqa: ARG001
    method_name: str,  # noqa: ARG001
    event_dict: dict,
) -> dict:
    """Inject static deployment fields into every event dict."""
    for k, v in _static_fields.items():
        event_dict.setdefault(k, v)
    return event_dict


def _ensure_client_tags(
    logger: logging.Logger,  # noqa: ARG001
    method_name: str,  # noqa: ARG001
    event_dict: dict,
) -> dict:
    """Guarantee every line carries valid ``client`` and ``traffic_type`` tags.

    Missing values get the defaults (``unknown`` / ``organic``); values outside
    the registry (bound or passed inline) collapse to the defaults too, so the
    raw value is never logged and routing can always match on these fields.
    """
    event_dict["client"] = normalize_client(event_dict.get("client"))
    event_dict["traffic_type"] = normalize_traffic(event_dict.get("traffic_type"))
    return event_dict


def _rename_event_to_message(
    logger: logging.Logger,  # noqa: ARG001
    method_name: str,  # noqa: ARG001
    event_dict: dict,
) -> dict:
    """Rename structlog's ``event`` key to ``message`` for JSON output.

    Preserves compatibility with the original JSON schema (which used
    ``message``, not ``event``).
    """
    if "event" in event_dict:
        event_dict["message"] = event_dict.pop("event")
    return event_dict


# ---------------------------------------------------------------------------
# C.  Secret redaction
# ---------------------------------------------------------------------------
#
# Exact-match keys plus substrings, not a single naive substring check —
# a bare "token" substring would also catch max_tokens/total_tokens/
# input_tokens/token_count, which are logged constantly as legitimate LLM
# usage telemetry.
_SENSITIVE_KEY_EXACT = frozenset({
    "token", "auth_token", "access_token", "refresh_token", "id_token",
    "bearer_token", "session_token", "csrf_token", "api_token",
    "authorization", "auth", "cookie", "set_cookie", "ssn", "x_api_key",
})
_SENSITIVE_KEY_SUBSTRINGS = (
    "password", "passwd", "pwd", "secret", "api_key", "apikey",
    "access_key", "private_key", "client_secret", "credential",
    "connection_string",
)

# Value-shape patterns. Deliberately no generic high-entropy heuristic —
# this codebase logs plenty of legitimate long opaque IDs (thread_id,
# run_id, doc IDs) that would false-positive. AWS *secret* keys aren't
# shape-matchable; rely on the "secret" key substring for those instead.
_BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9\-_.]+", re.IGNORECASE)
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_AWS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")
_URL_CRED_RE = re.compile(r"://[^/\s:@]+:[^/\s:@]+@")

_MAX_REDACT_DEPTH = 6

# Values of any currently-set env var whose *name* looks credential-bearing
# get redacted wherever they show up in a log line, regardless of what field
# name a call site logs them under. This catches secrets the static key/
# shape lists above miss as new call sites and secret types are added —
# the deny-lists only need to describe env-var naming conventions (fairly
# stable: PASSWORD, API_KEY, SECRET, ...), not every application field name.
# Snapshotted once in configure_logging(); call refresh_env_secrets() if a
# service injects new secrets into the environment after startup.
#
# Env var names additionally match on a bare "token" substring, which
# _is_sensitive_key() omits to avoid clobbering max_tokens/total_tokens LLM
# usage fields. That collision risk doesn't apply here: over-matching an
# env var name only pulls its *value* into the redaction set, it never
# masks a field in-place, so a false positive here just means one more
# string gets scanned for, not a real field getting dropped. Given the
# choice, favor catching GITHUB_TOKEN/SLACK_BOT_TOKEN/etc. over staying
# narrow.
_MIN_ENV_SECRET_LEN = 6
_env_secret_values: tuple[str, ...] = ()


def _is_sensitive_key(key: str) -> bool:
    normalized = key.strip().lower().replace("-", "_")
    return normalized in _SENSITIVE_KEY_EXACT or any(
        s in normalized for s in _SENSITIVE_KEY_SUBSTRINGS
    )


def _is_sensitive_env_key(key: str) -> bool:
    normalized = key.strip().lower().replace("-", "_")
    return _is_sensitive_key(key) or "token" in normalized


def _collect_env_secret_values() -> tuple[str, ...]:
    values = {
        v for k, v in os.environ.items()
        if v and len(v) >= _MIN_ENV_SECRET_LEN and _is_sensitive_env_key(k)
    }
    # Longest first so a secret that's a substring of another (e.g. a key
    # rotation leaving both old/new values with a shared prefix) doesn't
    # get partially masked by the shorter match first.
    return tuple(sorted(values, key=len, reverse=True))


def refresh_env_secrets() -> None:
    """Re-snapshot credential-bearing env var values for redaction.

    Call this if secrets are injected into the process environment after
    ``configure_logging()`` has already run (e.g. fetched from a secrets
    manager and exported to ``os.environ`` later in startup).
    """
    global _env_secret_values
    _env_secret_values = _collect_env_secret_values()


def _scan_value_shape(value: str) -> str:
    for secret in _env_secret_values:
        if secret in value:
            value = value.replace(secret, "[REDACTED]")
    value = _BEARER_RE.sub("Bearer [REDACTED]", value)
    value = _JWT_RE.sub("[REDACTED-JWT]", value)
    value = _AWS_KEY_RE.sub("[REDACTED-AWS-KEY]", value)
    value = _URL_CRED_RE.sub("://[REDACTED]:[REDACTED]@", value)
    return value


class LogDepthExceededError(Exception):
    """Raised when a logged value nests containers past ``_MAX_REDACT_DEPTH``.

    Deliberately propagates out of the ``logger.*()`` call that triggered
    it (for structlog-native calls) rather than being swallowed — a value
    nested this deeply can't be safely scanned for secrets, so the call
    site needs to know and fix it, not have the log silently altered or
    dropped.
    """


def _redact_value(key: str, value, depth: int = 0):
    if _is_sensitive_key(key):
        return "[REDACTED]"
    # Only containers need a depth cap — recursing into them is what's
    # unbounded/costly. Leaf scalars (str) are always scanned regardless
    # of depth — scanning one is O(1), there's nothing further to recurse
    # into, so there's no reason to skip it.
    if isinstance(value, dict):
        if depth >= _MAX_REDACT_DEPTH:
            raise LogDepthExceededError(
                f"log field {key!r} nests more than {_MAX_REDACT_DEPTH} levels deep"
            )
        return {k: _redact_value(k, v, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        if depth >= _MAX_REDACT_DEPTH:
            raise LogDepthExceededError(
                f"log field {key!r} nests more than {_MAX_REDACT_DEPTH} levels deep"
            )
        redacted = (_redact_value(key, item, depth + 1) for item in value)
        return type(value)(redacted)
    if isinstance(value, str):
        return _scan_value_shape(value)
    return value


# CloudWatch EMF's "_aws" metadata block (see metrics.py) is a fixed
# envelope — namespace/metric-name/dimension-*name* strings plus a
# timestamp, always the same shape, built entirely by our own trusted
# code, with no secret-leakage risk: caller-supplied dimension *values*
# and extra fields are placed as separate, flat top-level keys (see
# emit_metric()) and still go through normal redaction below. Exempted
# from the depth cap regardless of its current depth (4 levels, within
# today's _MAX_REDACT_DEPTH) so a future EMF spec revision that nests
# deeper can't silently start raising on every metric emission.
_DEPTH_EXEMPT_TOP_LEVEL_KEYS = frozenset({"_aws"})


def _redact_secrets(
    logger: logging.Logger,  # noqa: ARG001
    method_name: str,  # noqa: ARG001
    event_dict: dict,
) -> dict:
    """Mask credential-bearing keys and credential-shaped values.

    Runs last in ``shared_processors`` so it sees the fully-built event
    dict (including rendered exception text) before it's ever rendered
    or buffered.
    """
    for k in list(event_dict.keys()):
        if k in _DEPTH_EXEMPT_TOP_LEVEL_KEYS:
            continue
        event_dict[k] = _redact_value(k, event_dict[k])
    return event_dict


# ---------------------------------------------------------------------------
# D.  DiagnosticBufferHandler
# ---------------------------------------------------------------------------

class DiagnosticBufferHandler(logging.Handler):
    """Silent circular ring-buffer for DEBUG records.

    Records are stored but never emitted unless ``emit_buffer()`` is called
    (typically triggered by an ERROR-level record).
    """

    def __init__(
        self,
        target: logging.Handler,
        capacity: int = 200,
        flush_level: int = logging.ERROR,
    ) -> None:
        super().__init__(level=logging.DEBUG)
        self._target = target
        self._capacity = capacity
        self._flush_level = flush_level
        self._buffer: deque[logging.LogRecord] = deque(maxlen=capacity)

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno == logging.DEBUG:
            self._buffer.append(record)

    def shouldFlush(self, record: logging.LogRecord) -> bool:  # noqa: N802
        return record.levelno >= self._flush_level and len(self._buffer) > 0

    def flush(self) -> None:
        """Called by logging.shutdown() at exit — discard buffer silently."""
        self._buffer.clear()

    def emit_buffer(self, trigger_reason: str = "ERROR") -> None:
        """Emit all buffered DEBUG records to stdout, annotated."""
        for rec in self._buffer:
            rec.debug_buffer_flush = True  # type: ignore[attr-defined]
            rec.flushed_at_level = trigger_reason  # type: ignore[attr-defined]
            self._target.handle(rec)
        self._buffer.clear()

    def clear(self) -> None:
        self._buffer.clear()


# ---------------------------------------------------------------------------
# E.  Module-level handle to the diagnostic buffer
# ---------------------------------------------------------------------------

_diagnostic_buffer: Optional[DiagnosticBufferHandler] = None


def get_diagnostic_buffer() -> Optional[DiagnosticBufferHandler]:
    """Return the active diagnostic buffer, or ``None`` if not configured."""
    return _diagnostic_buffer


def flush_debug_buffer(reason: str = "manual") -> None:
    """Manually flush the diagnostic buffer (e.g. from an error handler)."""
    if _diagnostic_buffer is not None and len(_diagnostic_buffer._buffer) > 0:
        _diagnostic_buffer.emit_buffer(reason)


# ---------------------------------------------------------------------------
# F.  configure_logging — call ONCE at startup
# ---------------------------------------------------------------------------

_DEFAULT_NOISY_LOGGERS = [
    "botocore", "boto3", "urllib3", "httpx", "httpcore",
    "langsmith", "langchain_core", "langchain_aws",
    "mcp", "openai",
]


def configure_logging(
    *,
    service_name: Optional[str] = None,
    environment: Optional[str] = None,
    product: Optional[str] = None,
    emf_namespace: Optional[str] = None,
    log_json: bool = True,
    log_level: Optional[str] = None,
    buffer_capacity: int = 200,
    noisy_loggers: Optional[list[str]] = None,
) -> None:
    """Set up structured logging.  Call once before any service init.

    Parameters
    ----------
    service_name:
        Logical service name (e.g. ``"okta-one-api"``).  Falls back to
        the ``SERVICE_NAME`` environment variable.
    environment:
        Deployment tier (e.g. ``"dev"``, ``"staging"``, ``"prod"``).  Falls
        back to the ``ENVIRONMENT`` environment variable.
    product:
        Product name (e.g. ``"okta-one"``).  Falls back to the ``PRODUCT``
        environment variable.
    emf_namespace:
        CloudWatch EMF metric namespace (e.g. ``"OktaOne/Agent"``).  Falls
        back to the ``EMF_METRIC_NAMESPACE`` environment variable.  Required
        if you use ``emit_metric()`` or ``emit_counter()``.
    log_json:
        ``True`` → JSON renderer (production).
        ``False`` → coloured console renderer (local dev).
    log_level:
        Root log level as a string (``"DEBUG"``, ``"INFO"``, etc.).
        Defaults to the ``LOG_LEVEL`` env var, or ``"INFO"``.
    buffer_capacity:
        Max DEBUG records held in the diagnostic ring buffer.
    noisy_loggers:
        Logger names to silence to WARNING.  Defaults to a built-in list
        of noisy third-party libraries.
    """
    global _diagnostic_buffer, _static_fields

    # 1. Resolve log level
    level_name = (log_level or os.environ.get("LOG_LEVEL", "INFO")).upper()
    level = getattr(logging, level_name, logging.INFO)

    # 2. Static deployment fields
    _static_fields = _resolve_static_fields(service_name, environment, product)

    # 2a. Snapshot credential-bearing env var values for redaction
    refresh_env_secrets()

    # 2b. EMF metric namespace
    ns = emf_namespace or os.environ.get("EMF_METRIC_NAMESPACE")
    if ns:
        from observability.metrics import _set_namespace
        _set_namespace(ns)

    # 3. Build structlog processor chains
    shared_processors: list = [
        structlog.contextvars.merge_contextvars,
        _ensure_client_tags,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso", key="timestamp"),
        structlog.processors.StackInfoRenderer(),
        _inject_static_fields,
        structlog.processors.ExceptionRenderer(),
        _redact_secrets,
    ]

    renderer: structlog.types.Processor
    if log_json:
        renderer = structlog.processors.JSONRenderer(default=str)
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=True)

    # 4. Configure structlog
    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )

    # 5. Build stdlib ProcessorFormatter (handles foreign stdlib loggers too)
    final_processors: list = [
        structlog.stdlib.ProcessorFormatter.remove_processors_meta,
    ]
    if log_json:
        final_processors.append(_rename_event_to_message)
    final_processors.append(renderer)

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=final_processors,
    )

    # 6. Direct handler — configured level+ to stdout
    direct_handler = logging.StreamHandler(sys.stdout)
    direct_handler.setLevel(level)
    direct_handler.setFormatter(formatter)

    # 7. Flush-target handler — DEBUG level (receives flushed buffer records)
    flush_target = logging.StreamHandler(sys.stdout)
    flush_target.setLevel(logging.DEBUG)
    flush_target.setFormatter(formatter)

    # 8. Diagnostic buffer handler
    _diagnostic_buffer = DiagnosticBufferHandler(
        target=flush_target,
        capacity=buffer_capacity,
        flush_level=logging.ERROR,
    )

    # 9. Root logger setup
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.handlers.clear()
    root.addHandler(direct_handler)
    root.addHandler(_diagnostic_buffer)

    # 10. Monkey-patch callHandlers so diagnostic buffer flushes on ERROR.
    #     Guard against re-patching on repeated configure_logging() calls
    #     (e.g. during test runs) — stacking patches causes duplicate handler
    #     invocations and double buffer flushes.
    if not getattr(root.callHandlers, "_is_diagnostic_patched", False):
        _original_callHandlers = root.callHandlers

        def _patched_callHandlers(record: logging.LogRecord) -> None:
            _original_callHandlers(record)
            if _diagnostic_buffer is not None and _diagnostic_buffer.shouldFlush(record):
                _diagnostic_buffer.emit_buffer(record.levelname)

        _patched_callHandlers._is_diagnostic_patched = True  # type: ignore[attr-defined]
        root.callHandlers = _patched_callHandlers  # type: ignore[method-assign]

    # 11. Silence noisy third-party loggers
    for name in (noisy_loggers if noisy_loggers is not None else _DEFAULT_NOISY_LOGGERS):
        logging.getLogger(name).setLevel(logging.WARNING)

    # Emit startup confirmation
    structlog.get_logger("observability").info(
        "Structured logging configured",
        log_level=level_name,
        buffer_capacity=buffer_capacity,
        renderer="json" if log_json else "console",
    )

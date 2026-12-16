"""
Minimal error-code taxonomy + exception base class for backend/agent.

Purpose: every app-level error raised or logged should carry a stable,
grep-able `error_code` so CloudWatch triage doesn't rely on parsing
free-text messages or bare `type(e).__name__`.

Not a framework: no serialization, no HTTP-status mapping, no registry.
Add new ErrorCode members as new failure classes are identified; add new
AgentError subclasses only where a distinct raise-site benefits from a
typed exception (e.g. to short-circuit specific handling upstream).
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional


class ErrorCode(str, Enum):
    # MCP / tool-calling
    MCP_NOT_CONNECTED = "MCP_NOT_CONNECTED"
    MCP_LOAD_FAILED = "MCP_LOAD_FAILED"
    MCP_CALL_FAILED = "MCP_CALL_FAILED"
    MCP_TOOL_NOT_FOUND = "MCP_TOOL_NOT_FOUND"
    MCP_AUTH_FAILED = "MCP_AUTH_FAILED"
    MCP_TOOL_REJECTED = "MCP_TOOL_REJECTED"
    MCP_UNSAFE_URL = "MCP_UNSAFE_URL"

    # A2A
    A2A_AUTH_REQUIRED_UNSUPPORTED = "A2A_AUTH_REQUIRED_UNSUPPORTED"

    # LLM
    LLM_INVOCATION_FAILED = "LLM_INVOCATION_FAILED"

    # Database
    DB_POOL_EXHAUSTED = "DB_POOL_EXHAUSTED"
    DB_QUERY_FAILED = "DB_QUERY_FAILED"

    # Request auth (backend/agent/auth.py)
    AUTH_TOKEN_INVALID = "AUTH_TOKEN_INVALID"
    AUTH_UNEXPECTED = "AUTH_UNEXPECTED"

    # Skills
    SKILL_NOT_FOUND = "SKILL_NOT_FOUND"
    SKILL_ROUTING_FAILED = "SKILL_ROUTING_FAILED"
    PINNED_SCOPE_INVALID = "PINNED_SCOPE_INVALID"

    # PII / guardrails
    PII_DETECTION_FAILED = "PII_DETECTION_FAILED"

    # Embeddings / retrieval
    EMBEDDING_FAILED = "EMBEDDING_FAILED"
    RETRIEVAL_FAILED = "RETRIEVAL_FAILED"

    # Secrets / external token exchange
    SECRET_FETCH_FAILED = "SECRET_FETCH_FAILED"
    TOKEN_EXCHANGE_FAILED = "TOKEN_EXCHANGE_FAILED"
    CATEGORY_AGENT_UNAVAILABLE = "CATEGORY_AGENT_UNAVAILABLE"

    # Prompts / LangSmith
    PROMPT_FETCH_FAILED = "PROMPT_FETCH_FAILED"

    # Feedback
    FEEDBACK_SUBMIT_FAILED = "FEEDBACK_SUBMIT_FAILED"

    # Catch-all for unclassified exceptions
    UNCLASSIFIED = "UNCLASSIFIED"


class AgentError(Exception):
    """Base class for classified app-level errors.

    Carries a stable `error_code` plus optional structured `context` and
    `cause`, so any log site can uniformly extract triage fields via
    `error_log_fields()` regardless of which subsystem raised it.
    """

    def __init__(
        self,
        message: str,
        *,
        error_code: ErrorCode = ErrorCode.UNCLASSIFIED,
        context: Optional[dict[str, Any]] = None,
        cause: Optional[BaseException] = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.context = {} if context is None else context
        self.cause = cause
        if cause is not None:
            self.__cause__ = cause


def error_log_fields(
    exc: BaseException, *, default_code: ErrorCode = ErrorCode.UNCLASSIFIED
) -> dict[str, Any]:
    """Build consistent structlog kwargs for any exception.

    Use at every `except Exception as e:` catch-all so the log line always
    carries `error_code` — the real code if `exc` is an AgentError,
    otherwise `default_code` for the subsystem doing the catching.

    Usage:
        except Exception as e:
            logger.exception("MCP tool call failed", **error_log_fields(e, default_code=ErrorCode.MCP_CALL_FAILED), ...)
    """
    if isinstance(exc, AgentError):
        return {
            "error_code": exc.error_code.value,
            "error_class": type(exc).__name__,
            "error": str(exc),
            **exc.context,
        }
    return {
        "error_code": default_code.value,
        "error_class": type(exc).__name__,
        "error": str(exc),
    }

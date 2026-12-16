"""Shared error-handling for Workday MCP tools.

The `handle_tool_errors` decorator translates exceptions into a structured
`ToolErrorResponse` the agent can render.
"""
from __future__ import annotations

from functools import wraps

import structlog
from pydantic import BaseModel, Field

from app.services import WorkdayAPIError

logger = structlog.get_logger(__name__)


class ToolErrorResponse(BaseModel):
    """Structured error response returned by a Workday tool when a call fails.

    Tools return their typed success model OR this — the agent discriminates on
    the `status` field.
    """

    status: str = Field(
        default="error",
        description="Always 'error' — discriminator that distinguishes this from a success response.",
    )
    error: str = Field(
        description="Human-readable reason the tool call failed. Safe to surface to the end user.",
    )


def handle_tool_errors(fn):
    """Decorator that converts tool exceptions into a `ToolErrorResponse`.
    """

    @wraps(fn)
    def wrapper(self, *args, **kwargs):
        try:
            return fn(self, *args, **kwargs)
        except WorkdayAPIError as e:
            logger.warning("workday_tool_failed", tool=fn.__name__, error=str(e))
            return ToolErrorResponse(error=str(e))
        except ValueError as e:
            logger.warning("workday_tool_input_error", tool=fn.__name__, error=str(e))
            return ToolErrorResponse(error=str(e))
        except Exception as e:  # intentional broad catch
            logger.exception("workday_tool_unexpected", tool=fn.__name__)
            return ToolErrorResponse(error=f"Unexpected error: {type(e).__name__}")

    return wrapper
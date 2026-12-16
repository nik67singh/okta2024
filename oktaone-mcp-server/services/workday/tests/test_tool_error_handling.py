"""Tests for the @handle_tool_errors decorator (`app/tools/_errors.py`).

Verifies all three branches via ChangeBusinessTitleTool — the decorator is
applied uniformly across the 8 tools, so one tool's behavior covers the rest.
"""

from unittest.mock import MagicMock

from app.services import WorkdayAPIError
from app.tools._errors import ToolErrorResponse, handle_tool_errors
from app.tools.change_business_title import (
    ChangeBusinessTitleParams,
    ChangeBusinessTitleResponse,
    ChangeBusinessTitleTool,
)


def _client_that_raises(exc: Exception) -> MagicMock:
    client = MagicMock()
    client.execute.side_effect = exc
    return client


# ── Branch 1: WorkdayAPIError ────────────────────────────────────────────────

def test_workday_api_error_returns_structured_error(caller):
    client = _client_that_raises(WorkdayAPIError("Worker reference is invalid"))
    tool = ChangeBusinessTitleTool(client)

    result = tool.change_business_title(
        ChangeBusinessTitleParams(proposed_title="Staff Engineer")
    )

    assert isinstance(result, ToolErrorResponse)
    assert result.status == "error"
    assert "Worker reference is invalid" in result.error


def test_workday_api_error_with_soap_fault_passes_through(caller):
    # WorkdayClient already wraps SOAP Fault text into the WorkdayAPIError.
    fault_msg = "Validation Error: Effective_Date cannot be in the past"
    client = _client_that_raises(WorkdayAPIError(fault_msg))
    tool = ChangeBusinessTitleTool(client)

    result = tool.change_business_title(
        ChangeBusinessTitleParams(proposed_title="Director")
    )

    assert isinstance(result, ToolErrorResponse)
    assert result.error == fault_msg


# ── Branch 2: ValueError (caller resolution / param checks) ─────────────────

def test_value_error_returns_structured_error():
    # No `caller` fixture → resolve_caller() raises ValueError because
    # request_auth is not set. This tests the input-error branch end-to-end.
    client = MagicMock()
    tool = ChangeBusinessTitleTool(client)

    result = tool.change_business_title(
        ChangeBusinessTitleParams(proposed_title="Staff Engineer")
    )

    assert isinstance(result, ToolErrorResponse)
    assert result.status == "error"
    # resolve_caller's error message about missing auth context
    assert result.error  # non-empty
    # client.execute should never have been called — we failed before reaching it
    client.execute.assert_not_called()


# ── Branch 3: Unexpected exception → message is sanitized ───────────────────

def test_unexpected_exception_message_is_sanitized(caller):
    sensitive = "DB_PASSWORD=hunter2 connection string redacted"
    client = _client_that_raises(RuntimeError(sensitive))
    tool = ChangeBusinessTitleTool(client)

    result = tool.change_business_title(
        ChangeBusinessTitleParams(proposed_title="Staff Engineer")
    )

    assert isinstance(result, ToolErrorResponse)
    assert result.status == "error"
    assert result.error == "Unexpected error: RuntimeError"
    # Critical: the original sensitive text must NOT leak to the agent
    assert "hunter2" not in result.error
    assert "DB_PASSWORD" not in result.error


# ── Success path is untouched ────────────────────────────────────────────────

def test_success_returns_typed_response_not_error(caller):
    client = MagicMock()
    client.execute.return_value = {"event_wid": "wid-ok", "event_id": "BPE-1"}
    tool = ChangeBusinessTitleTool(client)

    result = tool.change_business_title(
        ChangeBusinessTitleParams(proposed_title="Staff Engineer")
    )

    assert isinstance(result, ChangeBusinessTitleResponse)
    assert not isinstance(result, ToolErrorResponse)
    assert result.status == "success"
    assert result.new_title == "Staff Engineer"


# ── Decorator preserves identity (FastMCP relies on __name__) ───────────────

def test_decorator_preserves_function_metadata():
    @handle_tool_errors
    def sample_tool(self, x):
        """sample docstring."""
        return x

    assert sample_tool.__name__ == "sample_tool"
    assert sample_tool.__doc__ == "sample docstring."
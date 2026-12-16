"""Generic REST + MCP assertion helpers — no product-specific checks here.

Each function raises ``AssertionError`` with a message describing what was
expected vs. what was seen, so a failure is legible on its own in a pytest
report without needing to re-read the test body.
"""

from __future__ import annotations

from typing import Any, Iterable

import requests


# ─────────────────────────── REST assertions ───────────────────────────── #

def assert_status_ok(response: requests.Response, expected: int = 200) -> None:
    assert response.status_code == expected, (
        f"Expected status {expected}, got {response.status_code}. Body: {response.text!r}"
    )


def assert_json_has_keys(data: dict, keys: Iterable[str]) -> None:
    missing = [k for k in keys if k not in data]
    assert not missing, f"Response JSON is missing expected keys: {missing}. Got keys: {list(data.keys())}"


def assert_latency_within(elapsed_s: float, budget_s: float) -> None:
    assert elapsed_s <= budget_s, (
        f"Latency {elapsed_s:.3f}s exceeded budget of {budget_s:.3f}s"
    )


# ──────────────────────────── MCP assertions ───────────────────────────── #

def assert_tool_call_ok(result: Any) -> None:
    """Assert an MCP ``CallToolResult`` did not report a tool-level error."""
    assert not result.isError, f"Tool call reported an error: {result.content!r}"


def assert_tool_available(list_tools_result: Any, name: str) -> None:
    """Assert ``name`` is present in an MCP ``ListToolsResult``."""
    available = [tool.name for tool in list_tools_result.tools]
    assert name in available, f"Tool '{name}' not available. Found: {available}"

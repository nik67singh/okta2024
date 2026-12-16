"""Unit tests for tdi_ai_testing.services.assertions — no network access."""

from types import SimpleNamespace

import pytest
import requests

from tdi_ai_testing.services.assertions import (
    assert_json_has_keys,
    assert_latency_within,
    assert_status_ok,
    assert_tool_available,
    assert_tool_call_ok,
)


def _response(status_code=200, text=""):
    resp = requests.Response()
    resp.status_code = status_code
    resp._content = text.encode("utf-8")
    return resp


def test_assert_status_ok_passes_on_match():
    assert_status_ok(_response(200), expected=200)


def test_assert_status_ok_fails_on_mismatch():
    with pytest.raises(AssertionError, match="Expected status 200, got 500"):
        assert_status_ok(_response(500, text="boom"), expected=200)


def test_assert_json_has_keys_passes_when_present():
    assert_json_has_keys({"a": 1, "b": 2}, ["a", "b"])


def test_assert_json_has_keys_fails_when_missing():
    with pytest.raises(AssertionError, match="missing expected keys"):
        assert_json_has_keys({"a": 1}, ["a", "b"])


def test_assert_latency_within_passes_under_budget():
    assert_latency_within(0.5, budget_s=1.0)


def test_assert_latency_within_fails_over_budget():
    with pytest.raises(AssertionError, match="exceeded budget"):
        assert_latency_within(2.0, budget_s=1.0)


def test_assert_tool_call_ok_passes_when_not_error():
    result = SimpleNamespace(isError=False, content=[])
    assert_tool_call_ok(result)


def test_assert_tool_call_ok_fails_when_error():
    result = SimpleNamespace(isError=True, content=["boom"])
    with pytest.raises(AssertionError, match="reported an error"):
        assert_tool_call_ok(result)


def test_assert_tool_available_passes_when_present():
    list_result = SimpleNamespace(tools=[SimpleNamespace(name="search"), SimpleNamespace(name="fetch")])
    assert_tool_available(list_result, "search")


def test_assert_tool_available_fails_when_missing():
    list_result = SimpleNamespace(tools=[SimpleNamespace(name="search")])
    with pytest.raises(AssertionError, match="not available"):
        assert_tool_available(list_result, "fetch")

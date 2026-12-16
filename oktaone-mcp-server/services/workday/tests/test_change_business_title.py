"""Tests for ChangeBusinessTitleTool — change_business_title."""

from datetime import date
from unittest.mock import MagicMock

import pytest

from app.soap import ChangeBusinessTitle
from app.tools.change_business_title import (
    ChangeBusinessTitleParams,
    ChangeBusinessTitleResponse,
    ChangeBusinessTitleTool,
)


def _make_client(execute_result: dict | None = None) -> MagicMock:
    client = MagicMock()
    client.execute.return_value = execute_result if execute_result is not None else {
        "event_wid": "wid-123",
        "event_id": "BPE-001",
    }
    return client


def test_change_business_title_builds_correct_op(caller):
    client = _make_client()
    tool = ChangeBusinessTitleTool(client)
    params = ChangeBusinessTitleParams(
        proposed_title="Staff Engineer",
        effective_date=date(2026, 7, 1),
    )

    result = tool.change_business_title(params)

    client.execute.assert_called_once()
    op = client.execute.call_args[0][0]
    assert isinstance(op, ChangeBusinessTitle)
    assert op.employee_id == "E100001"
    assert op.proposed_title == "Staff Engineer"
    assert op.event_effective_date == date(2026, 7, 1)

    assert isinstance(result, ChangeBusinessTitleResponse)
    assert result.new_title == "Staff Engineer"
    assert result.changed_for_email == "alice@example.com"
    assert result.event_wid == "wid-123"
    assert result.event_id == "BPE-001"


def test_change_business_title_handles_partial_response(caller):
    # Real tenant returns only WID — verify response builds with event_id=None
    client = _make_client(execute_result={"event_wid": "wid-only", "event_id": None})
    tool = ChangeBusinessTitleTool(client)
    params = ChangeBusinessTitleParams(proposed_title="Director")

    result = tool.change_business_title(params)

    assert result.event_wid == "wid-only"
    assert result.event_id is None


def test_change_business_title_defaults_effective_date_to_today(caller):
    client = _make_client()
    tool = ChangeBusinessTitleTool(client)
    params = ChangeBusinessTitleParams(proposed_title="Architect")

    tool.change_business_title(params)

    op = client.execute.call_args[0][0]
    assert op.event_effective_date == date.today()


def test_change_business_title_validates_empty_title():
    with pytest.raises(ValueError):
        ChangeBusinessTitleParams(proposed_title="")

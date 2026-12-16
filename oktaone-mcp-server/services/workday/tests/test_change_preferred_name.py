"""Tests for ChangePreferredNameTool — change_preferred_name."""

from unittest.mock import MagicMock

import pytest

from app.soap import ChangePreferredName
from app.tools.change_preferred_name import (
    ChangePreferredNameParams,
    ChangePreferredNameResponse,
    ChangePreferredNameTool,
)


def _make_client(execute_result: dict | None = None) -> MagicMock:
    client = MagicMock()
    client.execute.return_value = execute_result if execute_result is not None else {
        "event_wid": "wid-123",
        "event_id": "BPE-001",
    }
    return client


def test_change_preferred_name_builds_correct_op(caller):
    client = _make_client()
    tool = ChangePreferredNameTool(client)
    params = ChangePreferredNameParams(
        first_name="Vanihba",
        last_name="Ramuk",
        country_code="PL",
        middle_name="Anne",
    )

    result = tool.change_preferred_name(params)

    client.execute.assert_called_once()
    op = client.execute.call_args[0][0]
    assert isinstance(op, ChangePreferredName)
    assert op.employee_id == "E100001"
    assert op.first_name == "Vanihba"
    assert op.last_name == "Ramuk"
    assert op.middle_name == "Anne"
    assert op.country_code == "PL"

    assert isinstance(result, ChangePreferredNameResponse)
    assert result.new_first_name == "Vanihba"
    assert result.new_last_name == "Ramuk"
    assert result.new_middle_name == "Anne"
    assert result.changed_for_email == "alice@example.com"
    assert result.event_wid == "wid-123"
    assert result.event_id == "BPE-001"


def test_change_preferred_name_omits_middle_when_unset(caller):
    client = _make_client()
    tool = ChangePreferredNameTool(client)
    params = ChangePreferredNameParams(
        first_name="Alice",
        last_name="Smith",
        country_code="us",  # lowercase to verify uppercasing
    )

    tool.change_preferred_name(params)

    op = client.execute.call_args[0][0]
    assert op.middle_name is None
    assert op.country_code == "US"


def test_change_preferred_name_handles_partial_response(caller):
    client = _make_client(execute_result={"event_wid": "wid-only", "event_id": None})
    tool = ChangePreferredNameTool(client)
    params = ChangePreferredNameParams(
        first_name="Alice", last_name="Smith", country_code="US"
    )

    result = tool.change_preferred_name(params)

    assert result.event_wid == "wid-only"
    assert result.event_id is None


def test_change_preferred_name_validates_empty_first_name():
    with pytest.raises(ValueError):
        ChangePreferredNameParams(first_name="", last_name="Smith", country_code="US")


def test_change_preferred_name_validates_country_code_length():
    with pytest.raises(ValueError):
        ChangePreferredNameParams(first_name="Alice", last_name="Smith", country_code="USA")

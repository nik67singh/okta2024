"""Tests for ChangeHomeAddressTool — change_home_address."""

from datetime import date
from unittest.mock import MagicMock

import pytest

from app.soap import ChangeHomeContactInformation
from app.tools.change_home_address import (
    ChangeHomeAddressParams,
    ChangeHomeAddressResponse,
    ChangeHomeAddressTool,
)


def _make_client(execute_result: dict | None = None) -> MagicMock:
    client = MagicMock()
    client.execute.return_value = execute_result if execute_result is not None else {
        "event_wid": "wid-123",
        "event_id": "BPE-001",
    }
    return client


def test_change_home_address_builds_correct_op(caller):
    client = _make_client()
    tool = ChangeHomeAddressTool(client)
    params = ChangeHomeAddressParams(
        country_code="US",
        address_line_1="1 Market St",
        municipality="San Francisco",
        postal_code="94105",
        region="USA-CA",
        effective_date=date(2026, 6, 1),
    )

    result = tool.change_home_address(params)

    client.execute.assert_called_once()
    op = client.execute.call_args[0][0]
    assert isinstance(op, ChangeHomeContactInformation)
    assert op.employee_id == "E100001"
    assert op.country_code == "US"
    assert op.address_line_1 == "1 Market St"
    assert op.municipality == "San Francisco"
    assert op.postal_code == "94105"
    assert op.region == "USA-CA"
    assert op.event_effective_date == date(2026, 6, 1)

    assert isinstance(result, ChangeHomeAddressResponse)
    assert result.changed_for_email == "alice@example.com"
    assert result.event_wid == "wid-123"
    assert result.event_id == "BPE-001"


def test_change_home_address_passes_none_region_when_not_supplied(caller):
    client = _make_client()
    tool = ChangeHomeAddressTool(client)
    params = ChangeHomeAddressParams(
        country_code="PL",
        address_line_1="ul. Marszalkowska 1",
        municipality="Warsaw",
        postal_code="00-001",
    )

    tool.change_home_address(params)

    op = client.execute.call_args[0][0]
    assert op.region is None


def test_change_home_address_validates_country_code_length():
    with pytest.raises(ValueError):
        ChangeHomeAddressParams(
            country_code="USA",
            address_line_1="x",
            municipality="x",
            postal_code="x",
        )


def test_change_home_address_defaults_effective_date_to_today(caller):
    client = _make_client()
    tool = ChangeHomeAddressTool(client)
    params = ChangeHomeAddressParams(
        country_code="US",
        address_line_1="1 Main St",
        municipality="Springfield",
        postal_code="00000",
    )

    tool.change_home_address(params)

    op = client.execute.call_args[0][0]
    assert op.event_effective_date == date.today()

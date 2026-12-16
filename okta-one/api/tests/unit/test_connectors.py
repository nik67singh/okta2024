"""Unit tests for connector implementations and the ConnectorRegistry."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.connectors.base import (
    ConnectorStatus,
    ConnectorTokenRejectedError,
    ConnectorUpstreamError,
)
from app.connectors.registry import ConnectorRegistry
from app.connectors.servicenow import ServiceNowConnector
from app.connectors.workday import WorkdayConnector

# ---------------------------------------------------------------------------
# ConnectorRegistry
# ---------------------------------------------------------------------------

class _FakeConnector:
    """Minimal concrete connector for registry tests."""
    def __init__(self, cid: str) -> None:
        self._id = cid

    @property
    def id(self) -> str:
        return self._id

    @property
    def name(self) -> str:
        return self._id.title()

    @property
    def icon(self) -> str:
        return "🔧"

    @property
    def description(self) -> str:
        return ""

    @property
    def resource_indicator(self) -> str:
        return ""

    @property
    def scopes(self) -> list[str]:
        return []

    @property
    def base_url(self) -> str:
        return ""

    async def test_token(self, token: str) -> ConnectorStatus:
        return ConnectorStatus(connected=True)

    def get_connect_message(self) -> str:
        return ""


def test_registry_register_and_get() -> None:
    reg = ConnectorRegistry()
    c = _FakeConnector("test")
    reg.register(c)
    assert reg.get("test") is c


def test_registry_get_missing_returns_none() -> None:
    assert ConnectorRegistry().get("nonexistent") is None


def test_registry_ids() -> None:
    reg = ConnectorRegistry()
    reg.register(_FakeConnector("a"))
    reg.register(_FakeConnector("b"))
    assert set(reg.ids()) == {"a", "b"}


def test_registry_all() -> None:
    reg = ConnectorRegistry()
    c1, c2 = _FakeConnector("x"), _FakeConnector("y")
    reg.register(c1)
    reg.register(c2)
    assert set(reg.all()) == {c1, c2}


def test_registry_len() -> None:
    reg = ConnectorRegistry()
    assert len(reg) == 0
    reg.register(_FakeConnector("z"))
    assert len(reg) == 1


def test_registry_duplicate_raises() -> None:
    reg = ConnectorRegistry()
    reg.register(_FakeConnector("dup"))
    with pytest.raises(ValueError, match="already registered"):
        reg.register(_FakeConnector("dup"))


def test_registry_iter() -> None:
    reg = ConnectorRegistry()
    reg.register(_FakeConnector("p"))
    reg.register(_FakeConnector("q"))
    ids = {c.id for c in reg}
    assert ids == {"p", "q"}


# ---------------------------------------------------------------------------
# ServiceNowConnector — properties
# ---------------------------------------------------------------------------

def test_servicenow_id() -> None:
    c = ServiceNowConnector("instance.service-now.com", "orn:test")
    assert c.id == "servicenow"


def test_servicenow_name() -> None:
    c = ServiceNowConnector("instance.service-now.com", "orn:test")
    assert c.name == "ServiceNow"


def test_servicenow_resource_indicator() -> None:
    c = ServiceNowConnector("inst", "orn:example")
    assert c.resource_indicator == "orn:example"


def test_servicenow_base_url() -> None:
    c = ServiceNowConnector("myinstance.service-now.com")
    assert c.base_url == "https://myinstance.service-now.com"


# ---------------------------------------------------------------------------
# ServiceNowConnector.test_token — happy path
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_servicenow_test_token_success() -> None:
    """A 200 response with user data → connected=True with user_info."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "result": {
            "user_display_name": "Test User",
            "user_name": "test.user@example.com",
        }
    }

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value = mock_client

        result = await connector.test_token("valid-token")

    assert result.connected is True
    assert result.user_info["name"] == "Test User"
    assert result.user_info["username"] == "test.user@example.com"
    assert result.error is None


# ---------------------------------------------------------------------------
# ServiceNowConnector.test_token — non-200 response
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_servicenow_test_token_non_200() -> None:
    """A non-200 response → connected=False with error containing status code."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    mock_resp = MagicMock()
    mock_resp.status_code = 401

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value = mock_client

        result = await connector.test_token("expired-token")

    assert result.connected is False
    assert "401" in result.error


@pytest.mark.asyncio
async def test_servicenow_test_token_forbidden() -> None:
    """403 → connected=False."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    mock_resp = MagicMock()
    mock_resp.status_code = 403

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value = mock_client

        result = await connector.test_token("token")

    assert result.connected is False
    assert "403" in result.error


# ---------------------------------------------------------------------------
# ServiceNowConnector.test_token — network errors
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_servicenow_test_token_connect_error() -> None:
    """httpx.ConnectError (subclass of RequestError) → connected=False with error."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(
            side_effect=httpx.ConnectError("Connection refused")
        )
        mock_client_cls.return_value = mock_client

        result = await connector.test_token("token")

    assert result.connected is False
    assert "Connection error" in result.error


@pytest.mark.asyncio
async def test_servicenow_test_token_timeout() -> None:
    """httpx.TimeoutException → connected=False with error."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(
            side_effect=httpx.TimeoutException("timed out")
        )
        mock_client_cls.return_value = mock_client

        result = await connector.test_token("token")

    assert result.connected is False
    assert result.error is not None


# ---------------------------------------------------------------------------
# ServiceNowConnector.test_token — empty token
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_servicenow_test_token_empty_token() -> None:
    """Empty token must return connected=False immediately without making an HTTP call."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    with patch("httpx.AsyncClient") as mock_client_cls:
        result = await connector.test_token("")

    assert result.connected is False
    assert result.error == "No token available"
    mock_client_cls.assert_not_called()


# ---------------------------------------------------------------------------
# ServiceNowConnector.get_tickets
# ---------------------------------------------------------------------------

def _mock_get_client(mock_resp: MagicMock) -> MagicMock:
    """Build a patched httpx.AsyncClient whose .get returns ``mock_resp`` for every call."""
    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.get = AsyncMock(return_value=mock_resp)
    return mock_client


def _ticket_resp(status_code: int, payload: dict | None = None) -> MagicMock:
    """A stand-in httpx.Response with ``status_code`` and ``.json()`` payload."""
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload if payload is not None else {"result": []}
    return resp


def _mock_multi_client(resp_by_table: dict[str, MagicMock]) -> MagicMock:
    """Patched AsyncClient whose .get returns a response chosen by table name in the URL."""
    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    def _pick(url: str, **_kwargs: object) -> MagicMock:
        for table, resp in resp_by_table.items():
            if url.endswith(f"/api/now/table/{table}"):
                return resp
        raise AssertionError(f"unexpected URL: {url}")

    mock_client.get = AsyncMock(side_effect=_pick)
    return mock_client


@pytest.mark.asyncio
async def test_servicenow_get_tickets_success() -> None:
    """200 across IT/HR/T&E tables → normalized, domain-tagged, merged newest-first, deduped."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    incident_resp = _ticket_resp(
        200,
        {
            "result": [
                {
                    "number": "INC0010001",
                    "short_description": "Laptop won't boot",
                    "description": "full detail",
                    "state": "In Progress",
                    "sys_created_on": "2026-06-01 10:00:00",
                    "sys_id": "abc123",
                },
                # Duplicate (matched both caller_id and opened_by OR-groups) — deduped.
                {
                    "number": "INC0010001",
                    "short_description": "Laptop won't boot",
                    "description": "full detail",
                    "state": "In Progress",
                    "sys_created_on": "2026-06-01 10:00:00",
                    "sys_id": "abc123",
                },
                {
                    "number": "INC0010002",
                    "short_description": "VPN access request",
                    "description": "",
                    "state": "Resolved",
                    "sys_created_on": "2026-05-20 09:30:00",
                    "sys_id": "def456",
                },
            ]
        },
    )
    hr_resp = _ticket_resp(
        200,
        {
            "result": [
                {
                    "number": "HRC0001",
                    "short_description": "Update home address",
                    "description": "",
                    "state": "Open",
                    "sys_created_on": "2026-06-15 08:00:00",
                    "sys_id": "hr789",
                }
            ]
        },
    )
    tne_resp = _ticket_resp(
        200,
        {
            "result": [
                {
                    "number": "CS0001",
                    "short_description": "Flight refund",
                    "description": "",
                    "state": "New",
                    "sys_created_on": "2026-05-01 12:00:00",
                    "sys_id": "tne999",
                }
            ]
        },
    )

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = _mock_multi_client(
            {
                "incident": incident_resp,
                "sn_hr_core_case": hr_resp,
                "sn_customerservice_case": tne_resp,
            }
        )
        mock_client_cls.return_value = mock_client

        tickets = await connector.get_tickets("valid-token")

    # Merged across tables, newest-first, deduped by number.
    assert [t["number"] for t in tickets] == ["HRC0001", "INC0010001", "INC0010002", "CS0001"]

    by_number = {t["number"]: t for t in tickets}
    # Domain is tagged from the source table.
    assert by_number["INC0010001"]["domain"] == "IT"
    assert by_number["HRC0001"]["domain"] == "HR"
    assert by_number["CS0001"]["domain"] == "T&E"
    # Full normalized shape, incl. deep link built from the source table.
    assert by_number["HRC0001"] == {
        "number": "HRC0001",
        "short_description": "Update home address",
        "description": "",
        "status": "Open",
        "created_at": "2026-06-15 08:00:00",
        "url": "https://inst.service-now.com/people?id=hrm_ticket_page&table=sn_hr_core_case&sys_id=hr789",
        "domain": "HR",
    }
    # T&E deep link uses the lighthouse ticket page with the ``view=sp`` param.
    assert (
        by_number["CS0001"]["url"]
        == "https://inst.service-now.com/lighthouse?id=ticket&table=sn_customerservice_case&sys_id=tne999&view=sp"
    )

    # One request per table.
    params_by_table = {
        call.args[0].rsplit("/", 1)[-1]: call.kwargs["params"] for call in mock_client.get.await_args_list
    }
    assert set(params_by_table) == {"incident", "sn_hr_core_case", "sn_customerservice_case"}

    # Per-table ownership groups.
    inc_q = params_by_table["incident"]["sysparm_query"]
    assert "caller_id=javascript:gs.getUserID()" in inc_q
    assert "^NQopened_by=javascript:gs.getUserID()" in inc_q
    hr_q = params_by_table["sn_hr_core_case"]["sysparm_query"]
    assert "opened_for=javascript:gs.getUserID()" in hr_q
    assert "^NQopened_by=javascript:gs.getUserID()" in hr_q
    tne_q = params_by_table["sn_customerservice_case"]["sysparm_query"]
    assert tne_q.startswith("opened_by=javascript:gs.getUserID()")
    assert "^NQ" not in tne_q  # single owner field → no OR-group

    # Common invariants across every table: date window, NO status filter,
    # ordering, fields, display values.
    for params in params_by_table.values():
        query = params["sysparm_query"]
        assert "sys_created_on>=" in query  # boundary computed on our side
        assert "javascript:gs.daysAgoStart" not in query
        assert "stateIN" not in query and "^state" not in query  # all statuses
        assert query.endswith("^ORDERBYDESCsys_created_on")
        assert params["sysparm_fields"] == "number,short_description,description,state,sys_created_on,sys_id"
        assert params["sysparm_display_value"] == "true"


@pytest.mark.asyncio
async def test_servicenow_get_tickets_blank_short_description_falls_back_to_description() -> None:
    """A T&E case (or any source) with a blank ``short_description`` — e.g. a
    catalog record producer whose fields don't map onto it — falls back to a
    truncated ``description`` instead of surfacing a blank title."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    tne_resp = _ticket_resp(
        200,
        {
            "result": [
                {
                    "number": "CS0002",
                    "short_description": "",
                    "description": "Reimbursement request for flight to client site in Austin",
                    "state": "New",
                    "sys_created_on": "2026-05-02 12:00:00",
                    "sys_id": "tne1000",
                }
            ]
        },
    )
    empty_resp = _ticket_resp(200, {"result": []})

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client_cls.return_value = _mock_multi_client(
            {
                "incident": empty_resp,
                "sn_hr_core_case": empty_resp,
                "sn_customerservice_case": tne_resp,
            }
        )
        tickets = await connector.get_tickets("valid-token")

    assert len(tickets) == 1
    assert tickets[0]["short_description"] == (
        "Reimbursement request for flight to client site in Austin"
    )


@pytest.mark.asyncio
async def test_servicenow_get_tickets_blank_short_description_and_description_stays_blank() -> None:
    """When both title fields are blank there is nothing to fall back to."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    tne_resp = _ticket_resp(
        200,
        {
            "result": [
                {
                    "number": "CS0003",
                    "short_description": "",
                    "description": "",
                    "state": "New",
                    "sys_created_on": "2026-05-03 12:00:00",
                    "sys_id": "tne1001",
                }
            ]
        },
    )
    empty_resp = _ticket_resp(200, {"result": []})

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client_cls.return_value = _mock_multi_client(
            {
                "incident": empty_resp,
                "sn_hr_core_case": empty_resp,
                "sn_customerservice_case": tne_resp,
            }
        )
        tickets = await connector.get_tickets("valid-token")

    assert tickets[0]["short_description"] == ""


@pytest.mark.asyncio
async def test_servicenow_get_tickets_long_description_fallback_truncated() -> None:
    """The description fallback is truncated to match the escalation-tool convention."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    long_description = "x" * 200
    tne_resp = _ticket_resp(
        200,
        {
            "result": [
                {
                    "number": "CS0004",
                    "short_description": "",
                    "description": long_description,
                    "state": "New",
                    "sys_created_on": "2026-05-04 12:00:00",
                    "sys_id": "tne1002",
                }
            ]
        },
    )
    empty_resp = _ticket_resp(200, {"result": []})

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client_cls.return_value = _mock_multi_client(
            {
                "incident": empty_resp,
                "sn_hr_core_case": empty_resp,
                "sn_customerservice_case": tne_resp,
            }
        )
        tickets = await connector.get_tickets("valid-token")

    title = tickets[0]["short_description"]
    assert len(title) == 160
    assert title.endswith("...")


@pytest.mark.asyncio
async def test_servicenow_get_tickets_partial_source_failure() -> None:
    """A single failing table is skipped; the others still return (token is valid)."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    incident_resp = _ticket_resp(
        200,
        {
            "result": [
                {
                    "number": "INC1",
                    "short_description": "x",
                    "description": "",
                    "state": "New",
                    "sys_created_on": "2026-06-01 10:00:00",
                    "sys_id": "i1",
                }
            ]
        },
    )
    tne_resp = _ticket_resp(
        200,
        {
            "result": [
                {
                    "number": "CS1",
                    "short_description": "y",
                    "description": "",
                    "state": "New",
                    "sys_created_on": "2026-05-01 10:00:00",
                    "sys_id": "t1",
                }
            ]
        },
    )
    hr_resp = _ticket_resp(500)  # HR table errors — should be skipped, not fatal.

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client_cls.return_value = _mock_multi_client(
            {
                "incident": incident_resp,
                "sn_hr_core_case": hr_resp,
                "sn_customerservice_case": tne_resp,
            }
        )
        tickets = await connector.get_tickets("valid-token")

    assert [t["number"] for t in tickets] == ["INC1", "CS1"]
    assert {t["domain"] for t in tickets} == {"IT", "T&E"}


@pytest.mark.asyncio
async def test_servicenow_get_tickets_empty_result() -> None:
    """200 with no rows → empty list (not an error)."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"result": []}

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client_cls.return_value = _mock_get_client(mock_resp)
        tickets = await connector.get_tickets("valid-token")

    assert tickets == []


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [401, 403])
async def test_servicenow_get_tickets_auth_error(status_code: int) -> None:
    """401/403 → ConnectorTokenRejectedError so the router can re-exchange the token."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    mock_resp = MagicMock()
    mock_resp.status_code = status_code

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client_cls.return_value = _mock_get_client(mock_resp)
        with pytest.raises(ConnectorTokenRejectedError):
            await connector.get_tickets("stale-token")


@pytest.mark.asyncio
async def test_servicenow_get_tickets_server_error() -> None:
    """Non-auth non-200 → ConnectorUpstreamError."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    mock_resp = MagicMock()
    mock_resp.status_code = 500

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client_cls.return_value = _mock_get_client(mock_resp)
        with pytest.raises(ConnectorUpstreamError):
            await connector.get_tickets("valid-token")


@pytest.mark.asyncio
async def test_servicenow_get_tickets_network_error() -> None:
    """httpx.RequestError → ConnectorUpstreamError."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(side_effect=httpx.ConnectError("Connection refused"))
        mock_client_cls.return_value = mock_client

        with pytest.raises(ConnectorUpstreamError):
            await connector.get_tickets("valid-token")


@pytest.mark.asyncio
async def test_servicenow_get_tickets_empty_token() -> None:
    """Empty token → ConnectorTokenRejectedError without any HTTP call."""
    connector = ServiceNowConnector("inst.service-now.com", "orn:test")

    with patch("httpx.AsyncClient") as mock_client_cls, pytest.raises(ConnectorTokenRejectedError):
        await connector.get_tickets("")
    mock_client_cls.assert_not_called()


# ---------------------------------------------------------------------------
# WorkdayConnector — properties
# ---------------------------------------------------------------------------

def test_workday_id() -> None:
    c = WorkdayConnector("orn:test")
    assert c.id == "workday"


def test_workday_name() -> None:
    c = WorkdayConnector("orn:test")
    assert c.name == "Workday"


def test_workday_resource_indicator() -> None:
    c = WorkdayConnector("orn:example")
    assert c.resource_indicator == "orn:example"


@pytest.mark.asyncio
async def test_workday_uses_default_token_status_without_http() -> None:
    """A successful STS token is considered connected without a Workday probe."""
    connector = WorkdayConnector("orn:test")

    with patch("httpx.AsyncClient") as mock_client_cls:
        result = await connector.test_token("some-token")

    assert result.connected is True
    assert result.user_info is None
    mock_client_cls.assert_not_called()

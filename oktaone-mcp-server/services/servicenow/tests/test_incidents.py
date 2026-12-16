import pytest
from unittest.mock import MagicMock
from app.auth.context import RequestAuth, request_auth
from app.tools.incidents import (
    IncidentParams,
    IncidentUpdateParams,
    IncidentResponse,
    GetIncidentResponse,
    IncidentTicketStates,
    IncidentTools,
)


# Fake JWT token with sub claim (base64url-encoded payload)
import base64, json

def _make_fake_jwt(sub="testuser@example.com"):
    header = base64.urlsafe_b64encode(json.dumps({"alg": "RS256", "kid": "test"}).encode()).rstrip(b"=").decode()
    payload = base64.urlsafe_b64encode(json.dumps({"sub": sub, "iss": "test"}).encode()).rstrip(b"=").decode()
    sig = "fakesig"
    return f"{header}.{payload}.{sig}"


def make_client(create_result=None, update_result=None, retrieve_result=None):
    client = MagicMock()
    client.config.instance = "dev12345"
    client.create_record.return_value = create_result or {
        "result": {"sys_id": "abc123", "number": "INC0012345"}
    }
    client.update_record.return_value = update_result or {
        "result": {"sys_id": "abc123", "number": "INC0012345"}
    }
    client.retrieve_records.return_value = retrieve_result or {
        "result": [
            {
                "number": "INC0012345",
                "sys_id": "abc123",
                "short_description": "Test issue",
                "incident_state": {"value": "-3", "display_value": "In Progress"},
                "priority": {"value": "2", "display_value": "2 - High"},
                "assigned_to": {"value": "usr123", "display_value": "Jane Smith"},
                "assignment_group": {"value": "grp456", "display_value": "IT Support"},
            }
        ]
    }
    return client


def test_incident_params_to_dict_excludes_none():
    params = IncidentParams(
        short_description="Issue",
        description="Full desc",
        assignment_group="grp1",
        category="software",
        contact_type="email",
        impact="2",
    )
    d = params.to_dict()
    assert "subcategory" not in d
    assert "cmdb_ci" not in d
    assert d["short_description"] == "Issue"


def test_incident_update_params_to_dict_excludes_none():
    params = IncidentUpdateParams(comments="hello")
    d = params.to_dict()
    assert "incident_state" not in d
    assert d["comments"] == "hello"


def test_create_incident_returns_response_with_lighthouse_url():
    # Set up a client that returns a user record for the lookup, then creates the incident
    client = MagicMock()
    client.config.instance = "dev12345"
    client.retrieve_records.return_value = {
        "result": [{"sys_id": "usr1", "email": "testuser@example.com", "name": "Test User"}]
    }
    client.create_record.return_value = {
        "result": {"sys_id": "abc123", "number": "INC0012345"}
    }
    tools = IncidentTools(client)
    params = IncidentParams(
        short_description="Issue",
        description="Desc",
        assignment_group="grp1",
        category="software",
        contact_type="email",
        impact="2",
    )

    # Set auth context (required by create_incident to extract user email)
    fake_token = _make_fake_jwt("testuser@example.com")
    token_reset = request_auth.set(RequestAuth(app_token="sn_token_123", okta_token=fake_token))
    try:
        result = tools.create_incident(params)
    finally:
        request_auth.reset(token_reset)

    assert isinstance(result, IncidentResponse)
    assert result.number == "INC0012345"
    assert result.sys_id == "abc123"
    assert "dev12345" in result.lighthouse_url
    assert "abc123" in result.lighthouse_url


def test_update_incident_returns_response():
    tools = IncidentTools(make_client())
    params = IncidentUpdateParams(comments="Adding a note")
    result = tools.update_incident("abc123", params)

    assert isinstance(result, IncidentResponse)
    assert result.number == "INC0012345"


def test_get_incident_returns_get_response():
    tools = IncidentTools(make_client())
    result = tools.get_incident("INC0012345")

    assert isinstance(result, GetIncidentResponse)
    assert result.number == "INC0012345"
    assert result.state == "In Progress"
    assert result.assigned_to == "Jane Smith"
    assert "dev12345" in result.lighthouse_url


def test_get_incident_not_found_raises():
    client = make_client(retrieve_result={"result": []})
    tools = IncidentTools(client)

    with pytest.raises(ValueError, match="INC9999999"):
        tools.get_incident("INC9999999")


def test_incident_ticket_states_values():
    assert IncidentTicketStates.OPEN.value == "-5"
    assert IncidentTicketStates.RESOLVED.value == "6"

import pytest
from unittest.mock import MagicMock
from app.tools.users import UserResponse, UserTools


def make_client(result=None):
    client = MagicMock()
    client.retrieve_records.return_value = result or {
        "result": [
            {
                "sys_id": "usr123",
                "email": "jane@example.com",
                "name": "Jane Smith",
            }
        ]
    }
    return client


def test_lookup_user_by_email_returns_user_response():
    tools = UserTools(make_client())
    result = tools.lookup_user_by_email("jane@example.com")

    assert isinstance(result, UserResponse)
    assert result.sys_id == "usr123"
    assert result.email == "jane@example.com"
    assert result.display_name == "Jane Smith"


def test_lookup_user_queries_correct_table():
    client = make_client()
    tools = UserTools(client)
    tools.lookup_user_by_email("jane@example.com")

    client.retrieve_records.assert_called_once()
    call_args = client.retrieve_records.call_args
    assert call_args[0][0] == "sys_user"
    assert "jane@example.com" in call_args[0][1]["sysparm_query"]


def test_lookup_user_not_found_raises():
    client = make_client(result={"result": []})
    tools = UserTools(client)

    with pytest.raises(ValueError, match="jane@example.com"):
        tools.lookup_user_by_email("jane@example.com")

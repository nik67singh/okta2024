from agent_core.core.errors import AgentError, ErrorCode, error_log_fields


def test_agent_error_carries_code_and_context():
    err = AgentError(
        "boom",
        error_code=ErrorCode.MCP_CALL_FAILED,
        context={"tool_name": "get_weather"},
    )

    assert err.error_code == ErrorCode.MCP_CALL_FAILED
    assert err.context == {"tool_name": "get_weather"}
    assert str(err) == "boom"


def test_agent_error_defaults_to_unclassified():
    err = AgentError("boom")

    assert err.error_code == ErrorCode.UNCLASSIFIED
    assert err.context == {}
    assert err.cause is None


def test_agent_error_sets_dunder_cause_when_cause_provided():
    original = ValueError("root cause")
    err = AgentError("boom", cause=original)

    assert err.cause is original
    assert err.__cause__ is original


def test_error_log_fields_classifies_agent_error():
    err = AgentError(
        "not connected",
        error_code=ErrorCode.MCP_NOT_CONNECTED,
        context={"connector_id": "workday"},
    )

    fields = error_log_fields(err, default_code=ErrorCode.MCP_CALL_FAILED)

    assert fields == {
        "error_code": "MCP_NOT_CONNECTED",
        "error_class": "AgentError",
        "error": "not connected",
        "connector_id": "workday",
    }


def test_error_log_fields_falls_back_to_default_code_for_plain_exception():
    err = ValueError("something broke")

    fields = error_log_fields(err, default_code=ErrorCode.MCP_CALL_FAILED)

    assert fields == {
        "error_code": "MCP_CALL_FAILED",
        "error_class": "ValueError",
        "error": "something broke",
    }

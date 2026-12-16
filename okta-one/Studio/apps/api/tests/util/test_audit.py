"""Unit tests for the generalized `audit()` helper (util/audit.py).

`audit()` now goes through the shared `observability` structlog logger
(get_logger("main")), the same one `middleware.rbac` and `rag.audit` already
use. Before structlog's processor chain renders a record, caplog captures
the un-rendered `LogRecord`, whose `.msg` is the raw event dict — exactly
the pattern `tests/test_rbac_evals.py` and `tests/test_rbac_enforcement.py`
already use for `r.msg.get(...)` assertions on other structlog loggers in
this codebase — rather than the old stdlib logfmt-string/`extra=` pattern.
"""
import structlog

from util.audit import audit


def test_audit_defaults_result_and_carries_fields(caplog):
    with caplog.at_level("INFO", logger="main"):
        audit(
            "data_source.create",
            "user@okta.com",
            target_type="data_source",
            target_id="abc-123",
        )

    event = caplog.records[-1].msg
    assert event["action"] == "data_source.create"
    assert event["actor"] == "user@okta.com"
    assert event["result"] == "success"
    assert event["target_type"] == "data_source"
    assert event["target_id"] == "abc-123"


def test_audit_allows_result_override(caplog):
    with caplog.at_level("INFO", logger="main"):
        audit("data_source.transition", "user@okta.com", result="denied")

    event = caplog.records[-1].msg
    assert event["result"] == "denied"


def test_audit_has_no_service_param_so_the_static_deployment_service_field_survives():
    """`observability.configure_logging()` stamps every log line — audit events
    included — with the deployment's static `service` field. A per-call `service=`
    override here would shadow it (event_dict.setdefault is a no-op once the key
    already exists), so `audit()` deliberately has no such parameter."""
    import inspect

    assert "service" not in inspect.signature(audit).parameters


def test_audit_with_no_extra_fields_does_not_crash(caplog):
    with caplog.at_level("INFO", logger="main"):
        audit("data_source.archive", "user@okta.com")

    event = caplog.records[-1].msg
    assert event["action"] == "data_source.archive"
    assert event["actor"] == "user@okta.com"
    assert event["result"] == "success"


def test_audit_field_named_action_or_actor_in_a_spread_dict_does_not_crash(caplog):
    """The real-world shape of this collision: a caller builds a diff dict from a
    domain entity's own column names (e.g. a row that happens to have an "action"
    or "actor" column) and spreads it into audit()'s **fields. Making action/actor
    positional-only stops that dict from colliding with them at the outer call —
    but the values then land inside **fields with nothing to bind to, so they still
    have to be quarantined before this function's own logger.info(..., action=action,
    actor=actor, ...) call, or that call crashes on the very same duplicate-keyword
    error one layer in."""
    diff = {"action": "field-value-not-the-real-action", "actor": "field-value-not-the-real-actor"}

    with caplog.at_level("INFO", logger="main"):
        audit("data_source.update", "user@okta.com", **diff)

    event = caplog.records[-1].msg
    assert event["action"] == "data_source.update"
    assert event["actor"] == "user@okta.com"
    assert event["field_action"] == "field-value-not-the-real-action"
    assert event["field_actor"] == "field-value-not-the-real-actor"
    assert set(event["audit_field_conflicts"]) == {"action", "actor"}


def test_audit_rejects_action_or_actor_passed_explicitly_by_keyword():
    """Unlike a spread **fields dict (see above), a caller writing the keyword
    explicitly is a programming error `audit()` should reject outright rather than
    silently coerce — the positional-only signature does exactly that."""
    import pytest

    with pytest.raises(TypeError):
        audit(action="data_source.update", actor="user@okta.com")


def test_audit_field_named_result_binds_to_the_real_parameter_not_fields(caplog):
    """A "result" key in a caller's **fields (e.g. from a diff dict) binds to the
    `result` parameter the same way an intentional override does — there is no
    separate collision path for it, since a value that binds to a named parameter
    can never also land in **fields."""
    with caplog.at_level("INFO", logger="main"):
        audit("data_source.update", "user@okta.com", **{"result": "denied", "target_id": "abc"})

    event = caplog.records[-1].msg
    assert event["result"] == "denied"
    assert event["target_id"] == "abc"
    assert "audit_field_conflicts" not in event


def test_audit_field_named_service_does_not_shadow_the_static_deployment_field(caplog):
    with caplog.at_level("INFO", logger="main"):
        audit("data_source.update", "user@okta.com", service="not the real service")

    event = caplog.records[-1].msg
    assert event["field_service"] == "not the real service"
    assert event["audit_field_conflicts"] == ["service"]


def test_audit_with_no_reserved_field_names_is_unaffected(caplog):
    with caplog.at_level("INFO", logger="main"):
        audit("data_source.update", "user@okta.com", target_id="abc", before="x", after="y")

    event = caplog.records[-1].msg
    assert event["target_id"] == "abc"
    assert event["before"] == "x"
    assert event["after"] == "y"
    assert "audit_field_conflicts" not in event


def test_audit_rendered_output_escapes_crlf_so_log_injection_cannot_forge_lines():
    """The property that matters is what lands in the shipped log line, not the
    intermediate LogRecord — so this renders through structlog's own JSON
    processor (what actually reaches stdout in production) rather than
    inspecting the pre-render event dict caplog captures."""
    rendered = structlog.processors.JSONRenderer(default=str)(
        None,
        "info",
        {
            "event": "audit",
            "action": "data_source.create",
            "actor": "user@okta.com\r\ninjected=true",
            "result": "success",
            "target_id": "abc",
        },
    )
    assert "\r\n" not in rendered
    assert "\\r\\n" in rendered

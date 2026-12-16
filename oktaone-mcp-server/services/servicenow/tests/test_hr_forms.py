from unittest.mock import MagicMock

import pytest

from app.schema import FormField, FormSchema
from app.tools.hr_forms import (
    FieldError,
    HrFormTools,
    SubmitResult,
    _to_error,
    _to_success,
    validate_submission,
)


# A real submit_producer result captured live from oktadev (General Inquiry producer).
LIVE_RESULT = {
    "sys_id": "aab516dffb8d47d00060f88265efdc83",
    "number": "HRC0483489",
    "table": "sn_hr_core_case",
}


def _schema(fields):
    return FormSchema(form_id="CAT001", name="Badge Access Request", short_description="b", fields=fields)


def test_submit_result_validation_error_shape():
    result = SubmitResult(
        status="validation_error",
        errors=[FieldError(field="start_date", message="x")],
    )
    assert result.status == "validation_error"
    assert result.errors[0].field == "start_date"
    assert result.case_number is None


def test_validate_submission_flags_missing_required():
    schema = _schema([FormField(name="building", label="Building", type="string", mandatory=True)])
    errors, normalized = validate_submission(schema, {})
    assert normalized == {}
    assert [e.field for e in errors] == ["building"]
    assert "required" in errors[0].message.lower()


def test_validate_submission_flags_invalid_type():
    schema = _schema([FormField(name="flag", label="Flag", type="boolean", mandatory=True)])
    errors, normalized = validate_submission(schema, {"flag": "maybe"})
    assert "flag" not in normalized
    assert [e.field for e in errors] == ["flag"]


def test_validate_submission_passes_and_normalizes():
    schema = _schema([
        FormField(name="building", label="Building", type="string", mandatory=True),
        FormField(name="flag", label="Flag", type="boolean", mandatory=False),
    ])
    errors, normalized = validate_submission(schema, {"building": "Building B", "flag": "yes"})
    assert errors == []
    assert normalized == {"building": "Building B", "flag": True}


def test_to_success_maps_fields():
    result = _to_success("Badge Access Request", LIVE_RESULT)
    assert result.status == "submitted"
    assert result.case_number == "HRC0483489"
    assert result.case_id == "aab516dffb8d47d00060f88265efdc83"
    assert result.form_name == "Badge Access Request"
    assert result.message == "Your Badge Access Request has been submitted successfully."
    assert result.ticket_url is None


def test_to_success_unknown_service_env_raises():
    from app.auth.config import ServerConfig
    cfg = ServerConfig(instance="oktadev", service_env="STAGING")
    with pytest.raises(ValueError, match="SERVICE_ENV"):
        cfg.hr_ticket_url("abc123")


def test_to_success_includes_ticket_url():
    url = "https://oktatest.service-now.com/people?id=hrm_ticket_page&table=sn_hr_core_case&sys_id=aab516dffb8d47d00060f88265efdc83"
    result = _to_success("Badge Access Request", LIVE_RESULT, ticket_url=url)
    assert result.ticket_url == url


def test_to_error_parses_servicenow_status_code():
    result = _to_error(Exception("ServiceNow API error: 500 — Internal error"))
    assert result.status == "error"
    assert result.error_code == "SN_500"
    assert "500" in result.details


def test_to_error_defaults_when_no_status_code():
    result = _to_error(Exception("connection reset"))
    assert result.status == "error"
    assert result.error_code == "SN_ERROR"


class _FakeSchemaCache:
    def __init__(self, schema):
        self._schema = schema
        self.calls = []

    def get(self, form_id):
        self.calls.append(form_id)
        return self._schema


def _client(result=None, error=None):
    client = MagicMock()
    if error is not None:
        client.submit_record_producer.side_effect = error
    else:
        client.submit_record_producer.return_value = {"result": result or {}}
    return client


def _tools(schema, client):
    return HrFormTools(client=client, schema_cache=_FakeSchemaCache(schema))


def test_submit_hr_case_success():
    schema = _schema([FormField(name="building", label="Building", type="string", mandatory=True)])
    client = _client(result=LIVE_RESULT)
    tools = _tools(schema, client)

    result = tools.submit_hr_case("CAT001", {"building": "Building B"})

    assert result.status == "submitted"
    assert result.case_number == "HRC0483489"
    assert result.form_name == "Badge Access Request"
    assert result.ticket_url is None
    # normalized data is what gets POSTed
    client.submit_record_producer.assert_called_once_with("CAT001", {"building": "Building B"})


def test_submit_hr_case_success_with_ticket_url():
    schema = _schema([FormField(name="building", label="Building", type="string", mandatory=True)])
    client = _client(result=LIVE_RESULT)
    tools = HrFormTools(
        client=client,
        schema_cache=_FakeSchemaCache(schema),
        ticket_url_fn=lambda sys_id: f"https://oktatest.service-now.com/people?id=hrm_ticket_page&table=sn_hr_core_case&sys_id={sys_id}",
    )

    result = tools.submit_hr_case("CAT001", {"building": "Building B"})

    assert result.status == "submitted"
    assert result.ticket_url == "https://oktatest.service-now.com/people?id=hrm_ticket_page&table=sn_hr_core_case&sys_id=aab516dffb8d47d00060f88265efdc83"


def test_submit_hr_case_validation_error_does_not_submit():
    schema = _schema([FormField(name="building", label="Building", type="string", mandatory=True)])
    client = _client(result=LIVE_RESULT)
    tools = _tools(schema, client)

    result = tools.submit_hr_case("CAT001", {})

    assert result.status == "validation_error"
    assert [e.field for e in result.errors] == ["building"]
    client.submit_record_producer.assert_not_called()


def test_submit_hr_case_servicenow_error():
    schema = _schema([FormField(name="building", label="Building", type="string", mandatory=True)])
    client = _client(error=Exception("ServiceNow API error: 500 — boom"))
    tools = _tools(schema, client)

    result = tools.submit_hr_case("CAT001", {"building": "Building B"})

    assert result.status == "error"
    assert result.error_code == "SN_500"


def test_submit_hr_case_blank_form_id_raises():
    tools = _tools(_schema([]), _client(result=LIVE_RESULT))
    with pytest.raises(ValueError, match="form_id"):
        tools.submit_hr_case("   ", {"building": "B"})

import pytest
from unittest.mock import MagicMock

from app.tools.hr_cases import (
    HrCaseTools,
    HrCasesResponse,
    HR_CASE_TABLES,
)


def _case_row(number, sys_id, klass, desc="A case", state="Open"):
    """A row shaped like sysparm_display_value=all output."""
    return {
        "number": {"value": number, "display_value": number},
        "sys_id": {"value": sys_id, "display_value": sys_id},
        "short_description": {"value": desc, "display_value": desc},
        "state": {"value": "1", "display_value": state},
        "sys_class_name": {"value": klass, "display_value": klass},
    }


def make_client(user_sys_id="usr1", per_table=None):
    """per_table: dict mapping table name -> list of case rows (or an Exception to raise)."""
    per_table = per_table or {}
    client = MagicMock()

    def retrieve(table, params):
        if table == "sys_user":
            return {"result": [{"sys_id": user_sys_id, "email": "x@y.com", "name": "X"}]}
        value = per_table.get(table, [])
        if isinstance(value, Exception):
            raise value
        return {"result": value}

    client.retrieve_records.side_effect = retrieve
    return client


def test_returns_empty_when_no_cases():
    tools = HrCaseTools(make_client())
    result = tools.get_user_open_hr_cases(email="x@y.com")

    assert isinstance(result, HrCasesResponse)
    assert result.user_sys_id == "usr1"
    assert result.count == 0
    assert result.cases == []
    assert result.errors == []


def test_merges_cases_across_tables():
    per_table = {
        "sn_hr_core_case": [_case_row("HRC0001", "a1", "sn_hr_core_case")],
        "sn_hr_le_case": [_case_row("LE0001", "b1", "sn_hr_le_case", state="Work in Progress")],
    }
    tools = HrCaseTools(make_client(per_table=per_table))
    result = tools.get_user_open_hr_cases(email="x@y.com")

    assert result.count == 2
    numbers = {case.number for case in result.cases}
    assert numbers == {"HRC0001", "LE0001"}
    lifecycle_case = next(case for case in result.cases if case.number == "LE0001")
    assert lifecycle_case.table == "sn_hr_le_case"
    assert lifecycle_case.state == "Work in Progress"


def test_dedups_case_returned_by_base_and_child_table():
    # Same sys_id surfaces via the base table (as its child class) and via the
    # child table itself — table inheritance. It must appear only once.
    shared = _case_row("HRC0500", "dup1", "sn_hr_core_case_payroll")
    per_table = {
        "sn_hr_core_case": [shared],
        "sn_hr_core_case_payroll": [shared],
    }
    tools = HrCaseTools(make_client(per_table=per_table))
    result = tools.get_user_open_hr_cases(email="x@y.com")

    assert result.count == 1
    assert result.cases[0].sys_id == "dup1"


def test_query_uses_subject_person_and_active():
    client = make_client()
    tools = HrCaseTools(client)
    tools.get_user_open_hr_cases(email="x@y.com")

    hr_core_calls = [
        call for call in client.retrieve_records.call_args_list
        if call.args[0] == "sn_hr_core_case"
    ]
    assert hr_core_calls, "expected a query against sn_hr_core_case"
    query = hr_core_calls[0].args[1]["sysparm_query"]
    assert query == "subject_person=usr1^active=true"


def test_failing_table_is_recorded_not_raised():
    per_table = {
        "sn_hr_core_case": [_case_row("HRC0001", "a1", "sn_hr_core_case")],
        "sn_hr_er_case": Exception("ACL: no read on sn_hr_er_case"),
    }
    tools = HrCaseTools(make_client(per_table=per_table))
    result = tools.get_user_open_hr_cases(email="x@y.com")

    assert result.count == 1
    assert any("sn_hr_er_case" in e for e in result.errors)


def test_sweeps_every_registered_table():
    client = make_client()
    tools = HrCaseTools(client)
    tools.get_user_open_hr_cases(email="x@y.com")

    queried = {call.args[0] for call in client.retrieve_records.call_args_list}
    for hr_table in HR_CASE_TABLES:
        assert hr_table.table in queried


def test_no_user_found_raises():
    client = MagicMock()
    client.retrieve_records.return_value = {"result": []}
    tools = HrCaseTools(client)

    with pytest.raises(ValueError, match="No ServiceNow user found"):
        tools.get_user_open_hr_cases(email="missing@y.com")

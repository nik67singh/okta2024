"""SkillStatus / ToolStatus (BTGAI-3257): the status vocabulary of Expert Agents and Tools.

The frontend generates its status types from the OpenAPI components these enums produce, and
the skill_status_check / agent_tools_status_check CHECK constraints pin the same values in the
database. So these tests pin the exact member values and the schema names, and that request
bodies carrying an unknown status are refused with a 422 rather than written. Which moves
between skill statuses are legal is skills/status.py's concern, tested in
test_skill_status_transitions.py.
"""
import pytest
from pydantic import ValidationError

import main
from enums import SKILL_STATUS_DEACTIVATED, ToolStatus
from skills.status import SkillStatus
from schemas import CreateSkillRequest, SkillResponse, UpdateSkillRequest, UpdateToolRequest


def test_skill_status_values_match_the_skill_status_check_constraint():
    assert [s.value for s in SkillStatus] == [
        "draft",
        "staging",
        "pending",
        "active",
        "deactivated",
        "failed",
    ]


def test_tool_status_values_match_the_agent_tools_status_check_constraint():
    assert [s.value for s in ToolStatus] == ["active", "pending", "disabled"]


def test_the_deactivated_alias_is_the_enum_member():
    assert SKILL_STATUS_DEACTIVATED is SkillStatus.Deactivated
    # Raw values read back from the database still compare equal.
    assert "deactivated" == SKILL_STATUS_DEACTIVATED
    assert f"{SKILL_STATUS_DEACTIVATED}" == "deactivated"


@pytest.mark.parametrize("retired", ["ready", "approved", "deprecated", "archived", "disabled"])
def test_create_and_update_refuse_a_retired_skill_status(retired):
    with pytest.raises(ValidationError):
        CreateSkillRequest(
            skill_name="IT support",
            skill_description="Help employees",
            category_id="00000000-0000-4000-8000-000000000001",
            status=retired,
        )
    with pytest.raises(ValidationError):
        UpdateSkillRequest(status=retired)


def test_status_values_are_normalized_like_parse_skill_status():
    assert UpdateSkillRequest(status=" Staging ").status is SkillStatus.Staging


def test_create_defaults_to_draft():
    request = CreateSkillRequest(
        skill_name="IT support",
        skill_description="Help employees",
        category_id="00000000-0000-4000-8000-000000000001",
    )
    assert request.status is SkillStatus.Draft


@pytest.mark.parametrize("unknown", ["draft", "inactive", "archived"])
def test_tool_update_refuses_an_unknown_status(unknown):
    with pytest.raises(ValidationError):
        UpdateToolRequest(status=unknown)


def test_a_skill_response_serializes_the_plain_value():
    response = SkillResponse(
        skill_id="1",
        skill_name="IT support",
        skill_description="Help employees",
        status="staging",
        created_at="2026-10-26T00:00:00",
        updated_at="2026-10-26T00:00:00",
    )
    assert response.model_dump(mode="json")["status"] == "staging"


# ── OpenAPI contract ────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def schemas():
    return main.app.openapi()["components"]["schemas"]


def _status_ref(field):
    """The $ref a status field points at, whether it is required, defaulted or nullable."""
    if "$ref" in field:
        return field["$ref"]
    return next(option["$ref"] for option in field["anyOf"] if "$ref" in option)


def test_openapi_exposes_both_enums(schemas):
    assert schemas["SkillStatus"]["enum"] == [s.value for s in SkillStatus]
    assert schemas["ToolStatus"]["enum"] == [s.value for s in ToolStatus]


@pytest.mark.parametrize(
    ("schema", "component"),
    [
        ("SkillResponse", "SkillStatus"),
        ("CreateSkillRequest", "SkillStatus"),
        ("UpdateSkillRequest", "SkillStatus"),
        ("ToolListResponse", "ToolStatus"),
        ("ToolResponse", "ToolStatus"),
        ("UpdateToolRequest", "ToolStatus"),
    ],
)
def test_status_fields_reference_the_enum(schemas, schema, component):
    field = schemas[schema]["properties"]["status"]
    assert _status_ref(field) == f"#/components/schemas/{component}"


async def test_create_with_a_valid_non_draft_status_is_still_main_s_409():
    """The enum-typed field must not bypass skills/routes.py's create-is-draft rule."""
    from unittest.mock import AsyncMock

    from fastapi import HTTPException

    import skills.routes as routes

    db = AsyncMock()
    request = CreateSkillRequest(
        skill_name="IT support",
        skill_description="Help employees",
        category_id="00000000-0000-4000-8000-000000000001",
        status="staging",
    )
    with pytest.raises(HTTPException) as exc:
        await routes.create_skill(request, db=db, authorization=None, principal=None)

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "SKILL_STATUS_TRANSITION_FORBIDDEN"
    db.commit.assert_not_awaited()

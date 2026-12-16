"""Validation for optional skill and category pin request fields."""

import pytest
from pydantic import ValidationError

from app.api.v1.schemas import ChatRequest, CreateThreadRequest, StreamRunRequest

VALID_SKILL_ID = "11111111-1111-1111-1111-111111111111"
VALID_CATEGORY_ID = "22222222-2222-2222-2222-222222222222"


@pytest.mark.parametrize(
    "schema",
    [
        ChatRequest(message="hello"),
        CreateThreadRequest(),
        StreamRunRequest(message="hello"),
    ],
)
def test_pin_fields_are_optional(
    schema: ChatRequest | CreateThreadRequest | StreamRunRequest,
) -> None:
    assert schema.pinned_skill_ids is None
    assert schema.pinned_category_ids is None


@pytest.mark.parametrize("field", ["pinned_skill_ids", "pinned_category_ids"])
def test_pin_fields_reject_non_uuid_values(field: str) -> None:
    with pytest.raises(ValidationError, match="must be a valid UUID"):
        ChatRequest(message="hello", **{field: ["not-a-uuid"]})


@pytest.mark.parametrize(
    "schema_instance",
    [
        ChatRequest(message="hello", pinned_skill_ids=[VALID_SKILL_ID] * 21),
        CreateThreadRequest(pinned_skill_ids=[VALID_SKILL_ID] * 21),
        StreamRunRequest(message="hello", pinned_skill_ids=[VALID_SKILL_ID] * 21),
    ],
)
def test_skill_pins_accept_more_than_20_items(
    schema_instance: ChatRequest | CreateThreadRequest | StreamRunRequest,
) -> None:
    assert schema_instance.pinned_skill_ids == [VALID_SKILL_ID] * 21


def test_category_pins_remain_bounded() -> None:
    with pytest.raises(ValidationError, match="at most 20 items"):
        ChatRequest(message="hello", pinned_category_ids=[VALID_CATEGORY_ID] * 21)


def test_pin_fields_remain_json_strings() -> None:
    request = ChatRequest(
        message="hello",
        pinned_skill_ids=[VALID_SKILL_ID],
        pinned_category_ids=[VALID_CATEGORY_ID],
    )

    assert request.pinned_skill_ids == [VALID_SKILL_ID]
    assert request.pinned_category_ids == [VALID_CATEGORY_ID]

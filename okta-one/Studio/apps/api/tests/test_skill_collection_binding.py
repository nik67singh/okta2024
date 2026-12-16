"""Tests for the skill-side wiring of `collection_source` in skills/routes.py.

Rag-module helpers are covered in `tests/rag/test_bindings.py`.
"""
import uuid

import pytest
from pydantic import ValidationError

from enums import CollectionSource
from skills.routes import _skill_binding_dirty
from schemas import CreateSkillRequest, UpdateSkillRequest


@pytest.mark.parametrize("value", ["Kendra", "UDP"])
def test_create_accepts_valid_sources(value):
    req = CreateSkillRequest(
        skill_name="s", skill_description="d", category_id="cat-1", collection_source=value
    )
    assert req.collection_source == CollectionSource(value)


@pytest.mark.parametrize("value", ["kendra", "Other", "udp", ""])
def test_create_rejects_invalid_source(value):
    with pytest.raises(ValidationError):
        CreateSkillRequest(skill_name="s", skill_description="d", collection_source=value)


def test_update_accepts_none_source():
    req = UpdateSkillRequest(collection_source=None)
    assert req.collection_source is None


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({"skill_name": "renamed"}, False),
        ({"collection_source": CollectionSource.UDP}, True),
        ({"collection_id": str(uuid.uuid4())}, True),
        ({"collection_id": None}, True),
        ({"collection_source": None}, True),
    ],
)
def test_skill_binding_dirty(kwargs, expected):
    assert _skill_binding_dirty(UpdateSkillRequest(**kwargs)) is expected

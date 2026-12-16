"""Tests for the skill status lifecycle guard (BTGAI-2320)."""

import pytest
from fastapi import HTTPException

from skills.status import (
    ALLOWED_TRANSITIONS,
    SkillStatus,
    assert_transition_allowed,
    parse_skill_status,
)


@pytest.mark.parametrize(
    "current,target",
    [
        ("draft", "staging"),
        ("staging", "pending"),
        ("staging", "draft"),
        ("pending", "active"),
        ("pending", "draft"),
        (None, "staging"),
        ("  Draft ", "staging"),
    ],
)
def test_allowed_user_transitions(current, target):
    assert_transition_allowed(current, target)


@pytest.mark.parametrize(
    "current,target",
    [
        ("draft", "pending"),
        ("draft", "active"),
        ("staging", "active"),
        ("active", "draft"),
        ("failed", "draft"),
        ("deactivated", "active"),
    ],
)
def test_illegal_transitions_are_409(current, target):
    with pytest.raises(HTTPException) as exc:
        assert_transition_allowed(current, target)
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "SKILL_STATUS_TRANSITION_FORBIDDEN"


@pytest.mark.parametrize("target", ["failed", "deactivated"])
def test_system_only_targets_rejected_for_users_allowed_for_system(target):
    with pytest.raises(HTTPException) as exc:
        assert_transition_allowed("pending", target)
    assert exc.value.status_code == 409
    # Failed is reachable from Pending by the system; Deactivated is not in the table, so it
    # stays illegal even for system callers unless the transition map allows it.
    if SkillStatus(target) in ALLOWED_TRANSITIONS[SkillStatus.Pending]:
        assert_transition_allowed("pending", target, system=True)
    else:
        with pytest.raises(HTTPException):
            assert_transition_allowed("pending", target, system=True)


def test_same_status_is_a_noop():
    for status in SkillStatus:
        assert_transition_allowed(status.value, status.value)


def test_terminal_statuses_have_no_exits():
    for status in (SkillStatus.Active, SkillStatus.Deactivated, SkillStatus.Failed):
        assert ALLOWED_TRANSITIONS[status] == frozenset()


def test_unknown_status_is_422():
    with pytest.raises(HTTPException) as exc:
        parse_skill_status("archived")
    assert exc.value.status_code == 422
    assert exc.value.detail["code"] == "SKILL_STATUS_INVALID"
    with pytest.raises(HTTPException) as exc:
        assert_transition_allowed("draft", "ready")
    assert exc.value.status_code == 422


def test_missing_status_defaults_to_draft():
    assert parse_skill_status(None) == SkillStatus.Draft
    assert parse_skill_status("") == SkillStatus.Draft

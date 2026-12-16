from enum import Enum

from fastapi import HTTPException


class SkillStatus(str, Enum):
    """Mirror of the `skill_status_check` constraint on skill.status."""

    Draft = "draft"
    Staging = "staging"
    Pending = "pending"
    Active = "active"
    Deactivated = "deactivated"
    Failed = "failed"

    def __str__(self) -> str:
        return self.value

    @classmethod
    def _missing_(cls, value):
        # Same leniency as parse_skill_status, so a request body carrying " Active " still
        # validates when Pydantic coerces it into this enum.
        if isinstance(value, str):
            normalized = value.strip().lower()
            for member in cls:
                if member.value == normalized:
                    return member
        return None


# Failed and Deactivated are terminal: a Failed agent is acted on only by cloning (the clone
# starts at Draft), and Deactivated is entered only by the clone-merge flow.
ALLOWED_TRANSITIONS: dict[SkillStatus, frozenset[SkillStatus]] = {
    SkillStatus.Draft: frozenset({SkillStatus.Staging}),
    SkillStatus.Staging: frozenset({SkillStatus.Pending, SkillStatus.Draft}),
    SkillStatus.Pending: frozenset({SkillStatus.Active, SkillStatus.Failed, SkillStatus.Draft}),
    SkillStatus.Active: frozenset(),
    SkillStatus.Deactivated: frozenset(),
    SkillStatus.Failed: frozenset(),
}

# Only reachable through internal flows, never through a user-driven status change:
# Failed is set by the Admin review outcome, Deactivated by merging a clone over an Active original.
SYSTEM_ONLY_TARGETS = frozenset({SkillStatus.Failed, SkillStatus.Deactivated})


def parse_skill_status(value: str | None) -> SkillStatus:
    try:
        return SkillStatus(str(value or "draft").strip().lower())
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail={"code": "SKILL_STATUS_INVALID", "message": f"Unknown agent status: {value!r}"},
        )


def assert_transition_allowed(current: str | None, target: str, *, system: bool = False) -> None:
    """Raise 409 unless current -> target is a legal lifecycle move. `system=True` for internal flows."""
    source = parse_skill_status(current)
    destination = parse_skill_status(target)
    if source == destination:
        return
    if destination in SYSTEM_ONLY_TARGETS and not system:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SKILL_STATUS_TRANSITION_FORBIDDEN",
                "message": f"Agent status {destination} cannot be set directly.",
            },
        )
    if destination not in ALLOWED_TRANSITIONS[source]:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SKILL_STATUS_TRANSITION_FORBIDDEN",
                "message": f"Cannot move an agent from {source} to {destination}.",
            },
        )

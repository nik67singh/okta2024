"""DB-backed skill audit trail (BTGAI-3870).

``record_skill_change`` stages one ``skill_audit_log`` row on the caller's session. It does not
commit: the caller adds it before committing the skill change, so the row and the change land in
the same transaction and a rolled-back change leaves no audit row behind.

The structlog ``audit`` event (skills.routes._audit) is still emitted for Splunk; the
``request_id`` stored here links a row to that event.
"""

import json
from typing import Any, Dict, Mapping, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from database import SkillAuditLog
from observability import get_context_value

# Recorded in place of the prompt text: LangSmith owns prompt content and its history.
PROMPT_CHANGED = {"changed": True}
# Recorded for any utterance add, edit or delete: the texts are too bulky to keep per change.
UTTERANCES_CHANGED = {"utterances": {"changed": True}}


def _jsonable(value: Any) -> Any:
    # UUIDs, datetimes and Decimals in a diff become strings rather than failing the insert.
    return json.loads(json.dumps(value, default=str))


def diff_from_old_new(changes: Mapping[str, Any]) -> Dict[str, Any]:
    """Convert update_skill's ``{"old", "new"}`` entries to the stored ``{"from", "to"}`` shape.

    Entries whose old and new values are equal are dropped. Entries without that shape (flags
    such as ``{"changed": True}``) pass through unchanged.
    """
    diff: Dict[str, Any] = {}
    for field, entry in changes.items():
        if isinstance(entry, Mapping) and set(entry) == {"old", "new"}:
            if entry["old"] != entry["new"]:
                diff[field] = {"from": entry["old"], "to": entry["new"]}
        else:
            diff[field] = entry
    return diff


def created_fields(**values: Any) -> Dict[str, Any]:
    """``{"from": None, "to": value}`` per field, for actions that create a skill."""
    return {field: {"from": None, "to": value} for field, value in values.items()}


def owner_diff(granted: list, revoked: list) -> Dict[str, Any]:
    """The ``owners`` entry for a change, or nothing when no owner was granted or revoked."""
    if not granted and not revoked:
        return {}
    return {"owners": {"added": list(granted), "removed": list(revoked)}}


def record_skill_change(
    db: AsyncSession,
    skill_id: Any,
    action: str,
    actor: str,
    changes: Optional[Mapping[str, Any]] = None,
) -> None:
    """Stage an audit row for ``action`` on ``skill_id``. Does NOT commit."""
    db.add(
        SkillAuditLog(
            skill_id=skill_id,
            action=action,
            changed_by=actor,
            changes=_jsonable(dict(changes or {})),
            request_id=get_context_value("request_id"),
        )
    )

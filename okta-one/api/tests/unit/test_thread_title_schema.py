"""Unit guard tests for the ``Thread.title_status`` schema field.

The sidebar's loading behaviour depends on a *persisted* title-generation
status travelling on the ``Thread`` payload rather than being inferred from
the title string. These tests pin that contract:

* ``title_status`` exists and defaults to ``"ready"`` (so legacy threads with
  no such metadata never get stuck in a loading state).
* It accepts the ``"pending"`` and ``"failed"`` states.

Written before the fix (TDD): against the un-patched schema these fail because
``Thread`` has no ``title_status`` attribute.
"""

from __future__ import annotations

from app.api.v1.schemas import Thread, ThreadMetadata


def _thread(**overrides: object) -> Thread:
    base: dict[str, object] = {
        "thread_id": "t-1",
        "created_at": "2026-04-23T10:00:00Z",
        "updated_at": "2026-04-23T10:00:00Z",
        "title": "Pip Install Error",
        "metadata": ThreadMetadata(user_sub="00u1testuser"),
    }
    base.update(overrides)
    return Thread(**base)  # type: ignore[arg-type]


def test_title_status_defaults_to_ready() -> None:
    """A thread created without an explicit status is treated as final."""
    assert _thread().title_status == "ready"


def test_title_status_accepts_pending() -> None:
    assert _thread(title_status="pending").title_status == "pending"


def test_title_status_accepts_failed() -> None:
    assert _thread(title_status="failed").title_status == "failed"

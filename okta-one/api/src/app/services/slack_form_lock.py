"""Tracks which Slack threads are waiting on a form-modal pause.

Slack gives an app no API to disable a user's message composer — a typed
reply while the "Fill out form" button is the only valid way to answer can't
be blocked at the box level. What IS buildable: a two-strike nudge. The
first stray typed message during an active pause gets an ephemeral hint and
is otherwise ignored; a second one disables the button, cancels the pause,
and lets the typed text start an ordinary new turn — see
``SlackAgentRunner.handle_message``.

Per-pause state (the card's message ``ts`` plus a strike counter) lives
here, keyed by Slack thread, not globally — a fresh pause later in the same
conversation starts back at strike zero. LangGraph's own checkpoint remains
the sole source of truth for whether a thread is actually paused; this is
only a UX shortcut, so every read fails open to "no pause tracked" rather
than risk blocking a real message.

Data classification: Okta Internal — a bare per-thread flag (card ts, strike
count), no personal information.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from observability import get_logger

if TYPE_CHECKING:
    import redis as _redis

logger = get_logger(__name__)

_PREFIX = "okta1:slack:form_pause:"

# Safety-net only — the entry is always cleared explicitly once the pause
# resolves (submitted, cancelled, or found already resolved). This just
# bounds how long a crash before that point could leave a thread stuck
# being nudged.
_TTL = 3600


def _key(channel_id: str, thread_ts: str) -> str:
    return f"{_PREFIX}{channel_id}:{thread_ts}"


def mark_form_pause(
    redis_client: _redis.Redis, *, channel_id: str, thread_ts: str, card_message_ts: str,
) -> None:
    """Set when the "Fill out form" button is posted. Resets strikes to 0 —
    called fresh for every new pause, including a chained one that follows
    a resume, so each pause gets its own two strikes."""
    try:
        value = json.dumps({"card_message_ts": card_message_ts, "strikes": 0})
        redis_client.set(_key(channel_id, thread_ts), value, ex=_TTL)
    except Exception as exc:
        logger.warning("Could not mark Slack form pause", error=str(exc))


def clear_form_pause(redis_client: _redis.Redis, *, channel_id: str, thread_ts: str) -> None:
    """Clear once the pause resolves — submitted, cancelled, or found
    already resolved by a stale click/modal."""
    try:
        redis_client.delete(_key(channel_id, thread_ts))
    except Exception as exc:
        logger.warning("Could not clear Slack form pause", error=str(exc))


def get_form_pause(
    redis_client: _redis.Redis, *, channel_id: str, thread_ts: str,
) -> dict[str, Any] | None:
    """``{"card_message_ts": ..., "strikes": int}``, or ``None`` when no
    pause is tracked (including on any Redis error — fails open so a broken
    client never blocks a real message from reaching the agent)."""
    try:
        raw = redis_client.get(_key(channel_id, thread_ts))
    except Exception as exc:
        logger.warning("Could not read Slack form pause", error=str(exc))
        return None
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict) or "card_message_ts" not in data:
        return None
    data["strikes"] = int(data.get("strikes") or 0)
    return data


def record_stray_message(redis_client: _redis.Redis, *, channel_id: str, thread_ts: str) -> int:
    """Increment and return the strike count for this pause. Returns 0 (and
    writes nothing) when no pause is tracked — a caller should only call
    this after confirming ``get_form_pause`` found one."""
    pause = get_form_pause(redis_client, channel_id=channel_id, thread_ts=thread_ts)
    if pause is None:
        return 0
    strikes = pause["strikes"] + 1
    try:
        value = json.dumps({"card_message_ts": pause["card_message_ts"], "strikes": strikes})
        redis_client.set(_key(channel_id, thread_ts), value, ex=_TTL)
    except Exception as exc:
        logger.warning("Could not record Slack form pause strike", error=str(exc))
    return strikes

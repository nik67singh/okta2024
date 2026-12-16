"""Transport-agnostic Slack event handling.

Kept independent of how the envelope arrived: :func:`handle_event` takes the
envelope shape Slack sends, so the transport (currently Socket Mode — see
``slack_socket``) stays a separate concern.

Data classification: Okta Restricted — event payloads carry employee-identifying
material (user IDs, message text).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from observability import get_logger

from app.services.hitl_render import ASK_USER_OPEN_MODAL_ACTION_ID
from app.services.slack_feedback_render import (
    FEEDBACK_DOWN_OPEN_MODAL_ACTION_ID,
    FEEDBACK_MODAL_CALLBACK_ID,
    FEEDBACK_UP_ACTION_ID,
)
from app.services.slack_home import (
    HOME_CONNECT_ACTION_PREFIX,
    HOME_MANAGE_ALL_ACTION_ID,
    HOME_PROMPT_ACTION_PREFIX,
    HOME_SIGN_IN_ACTION_ID,
    HOME_VIEW_TICKETS_ACTION_ID,
)

if TYPE_CHECKING:
    import redis as _redis

    from app.services.slack_agent import SlackAgentRunner
    from app.services.slack_client import SlackClient
    from app.services.slack_feedback import SlackFeedbackHandler
    from app.services.slack_hitl import SlackHitlHandler
    from app.services.slack_home import SlackHomeHandler

logger = get_logger(__name__)

# Data classification: Okta Internal — bare de-dupe marker, no personal information.
SLACK_EVENT_PREFIX = "okta1:slack:event:"

# Slack's last retry lands ~6 min after the original (immediate, +1 min, +5 min).
# Does not cover the optional "Delayed Events" feature (hourly for 24h).
SLACK_EVENT_TTL = 600

# Subtypes that are events *about* a message, not user input. message_changed /
# message_deleted nest the original under `message` with no top-level text.
_IGNORED_MESSAGE_SUBTYPES = frozenset(
    {
        "message_changed",
        "message_deleted",
        "message_replied",
        "thread_broadcast",
        "channel_join",
        "channel_leave",
        "group_join",
        "group_leave",
        "file_comment",
        "assistant_app_thread",
    }
)


def _release_claim(redis_client: _redis.Redis, event_id: str) -> None:
    """Drop the de-dupe claim so Slack's retry is not suppressed.

    Only for turns where the user could not be told anything at all. Keeping the
    claim there would silently swallow the message for the whole TTL; releasing it
    on ordinary failures would instead spam a second copy of the error.
    """
    if not event_id:
        return
    try:
        redis_client.delete(f"{SLACK_EVENT_PREFIX}{event_id}")
        logger.info("Released Slack de-dupe claim for retry", event_id=event_id)
    except Exception as exc:
        logger.warning(
            "Could not release Slack de-dupe claim",
            event_id=event_id,
            error=str(exc),
        )


def _already_processed(redis_client: _redis.Redis, event_id: str) -> bool:
    """True if this event id was seen before. SET NX EX makes the claim atomic.

    Fails open — a duplicate reply beats dropping a user's message.
    """
    if not event_id:
        return False
    try:
        claimed = redis_client.set(
            f"{SLACK_EVENT_PREFIX}{event_id}",
            "1",
            nx=True,
            ex=SLACK_EVENT_TTL,
        )
    except Exception as exc:
        logger.warning(
            "Slack event de-dupe check failed — processing anyway",
            event_id=event_id,
            error=str(exc),
        )
        return False
    return not claimed


def _is_app_authored(event: dict[str, Any]) -> bool:
    """True for app-posted messages — stops Dex answering its own replies.

    ``bot_id`` is Slack's documented signal for granular bot-token apps;
    ``bot_message`` is the classic shape and carries no ``user`` field.
    Deliberately broad (suppresses all apps, not just Dex); narrow to our own
    bot id from ``auth.test`` if Dex ever needs to answer another app.
    """
    return bool(event.get("bot_id")) or event.get("subtype") == "bot_message"


def _enterprise_id(envelope: dict[str, Any], event: dict[str, Any]) -> str:
    """Org id for identity scoping. '' for non-Grid installs (matches the DB default).

    Never `team_id` — a Grid user has one global id while team_id varies per
    session, so keying identity on it would link one person once per workspace.
    """
    for candidate in (
        envelope.get("enterprise_id"),
        event.get("enterprise_id"),
        (envelope.get("authorizations") or [{}])[0].get("enterprise_id")
        if isinstance(envelope.get("authorizations"), list) and envelope.get("authorizations")
        else None,
    ):
        if isinstance(candidate, str) and candidate:
            return candidate
    return ""


async def handle_event(
    *,
    envelope: dict[str, Any],
    slack_client: SlackClient,
    redis_client: _redis.Redis,
    agent_runner: SlackAgentRunner | None = None,
    home: SlackHomeHandler | None = None,
) -> None:
    """Process one inbound Slack event.

    Never raises. The transport has already acked by this point, so an escaping
    exception would surface only as an unhandled task error — and would skip
    releasing the de-dupe claim, silently swallowing the user's message for the
    rest of the TTL.
    """
    try:
        event = envelope.get("event") or {}
        event_type = str(event.get("type", ""))
        event_id = str(envelope.get("event_id", ""))

        if _is_app_authored(event):
            logger.debug("Ignoring app-authored Slack message", event_type=event_type)
            return

        subtype = str(event.get("subtype", ""))
        if subtype and subtype in _IGNORED_MESSAGE_SUBTYPES:
            logger.debug("Ignoring non-input message subtype", subtype=subtype)
            return

        if _already_processed(redis_client, event_id):
            logger.info("Ignoring duplicate Slack event", event_id=event_id)
            return

        if event_type == "app_home_opened":
            # Fires for the Messages tab too, where it signals "user opened the
            # DM" and must keep falling through to the no-op below — only the
            # Home tab wants a view published.
            if str(event.get("tab", "")) != "home":
                logger.debug("Ignoring app_home_opened for a non-home tab", tab=event.get("tab"))
                return
            if home is None:
                logger.error("Slack App Home handler unavailable — cannot publish")
                return
            await home.publish(
                enterprise_id=_enterprise_id(envelope, event),
                slack_user_id=str(event.get("user", "")),
            )
            return

        if event_type != "message":
            logger.debug("Unhandled Slack event type", event_type=event_type)
            return

        delivered = await _handle_message(envelope, event, slack_client, agent_runner)
        if not delivered:
            _release_claim(redis_client, event_id)
    except Exception as exc:
        logger.exception("Slack event handling failed", error=str(exc))
        # Nothing reached the user on this path either.
        _release_claim(redis_client, event_id)


async def _try_post(slack_client: SlackClient, *, channel: str, thread_ts: str, text: str) -> bool:
    """Post a message, reporting whether it landed rather than raising."""
    try:
        await slack_client.post_message(channel=channel, thread_ts=thread_ts or None, text=text)
    except Exception as exc:
        # Nothing reached the user — their message is lost unless Slack retries.
        logger.error("Could not deliver Slack message", error=str(exc))
        return False
    return True


async def _handle_message(
    envelope: dict[str, Any],
    event: dict[str, Any],
    slack_client: SlackClient,
    agent_runner: SlackAgentRunner | None,
) -> bool:
    """Dispatch a DM to the agent. False when the user was told nothing at all."""
    channel = str(event.get("channel", ""))
    user = str(event.get("user", ""))
    text = str(event.get("text", "")).strip()

    # im / channel / group / mpim. Only 'im' occurs today — we do not subscribe to
    # channel events — but it is recorded so channel rows can be told apart later
    # without a backfill that cannot classify existing ones.
    channel_type = str(event.get("channel_type", ""))

    # Anchors the conversation, and therefore which LangGraph thread the turn runs
    # against. Verified against live agent DMs: the first message of a session
    # carries no thread_ts (it IS the anchor, so `ts` is used), and every later
    # message carries that first ts as its thread_ts. So the whole DM session
    # resolves to one anchor and Dex keeps context across questions.
    thread_ts = str(event.get("thread_ts") or event.get("ts") or "")

    if not channel or not user:
        logger.warning(
            "Slack message missing channel or user — cannot reply",
            has_channel=bool(channel),
            has_user=bool(user),
        )
        # Unaddressable, so a retry cannot help — keep the claim.
        return True

    logger.info(
        "Slack message received",
        slack_user=user[:12],
        channel=channel[:12],
        channel_type=channel_type,
        thread_ts=thread_ts,
        text_length=len(text),
    )

    if not text:
        # File-only or otherwise empty message; nothing to send the agent.
        return await _try_post(
            slack_client,
            channel=channel,
            thread_ts=thread_ts,
            text="I didn't catch any text in that — could you rephrase?",
        )

    if agent_runner is None:
        logger.error("Slack agent runner unavailable — cannot serve message")
        return await _try_post(
            slack_client,
            channel=channel,
            thread_ts=thread_ts,
            text="I'm not fully configured yet. Please try again shortly.",
        )

    return await agent_runner.handle_message(
        enterprise_id=_enterprise_id(envelope, event),
        slack_user_id=user,
        channel_id=channel,
        thread_ts=thread_ts,
        text=text,
        channel_type=channel_type,
    )


def _enterprise_id_from_interactive(payload: dict[str, Any]) -> str:
    """Org id for identity scoping, from a block_actions interactivity payload.

    Mirrors ``_enterprise_id`` — '' for non-Grid installs (matches the DB
    default). The interactivity payload's own top-level ``enterprise`` field
    is the equivalent of the Events API envelope's ``enterprise_id``.
    """
    enterprise = payload.get("enterprise")
    if isinstance(enterprise, dict):
        candidate = enterprise.get("id")
        if isinstance(candidate, str) and candidate:
            return candidate
    return ""


def _interactive_location(payload: dict[str, Any]) -> tuple[str, str, str, str, str]:
    """Pull the shared fields every interactivity handler needs (HITL and feedback alike).

    Returns ``(channel_id, thread_ts, message_ts, clicking_user, enterprise_id)``.
    ``thread_ts`` anchors the conversation; the clicked message's own ``ts``
    (``message_ts``, used to edit the card/message in place) is a different value.
    """
    channel_id = str((payload.get("channel") or {}).get("id", ""))
    message = payload.get("message") or {}
    thread_ts = str(
        message.get("thread_ts")
        or (payload.get("container") or {}).get("thread_ts", "")
        or message.get("ts", "")
    )
    message_ts = str(
        message.get("ts") or (payload.get("container") or {}).get("message_ts", "")
    )
    clicking_user = str((payload.get("user") or {}).get("id", ""))
    enterprise_id = _enterprise_id_from_interactive(payload)
    return channel_id, thread_ts, message_ts, clicking_user, enterprise_id


def _view_submitter(payload: dict[str, Any]) -> tuple[dict[str, Any], str, str]:
    """Pull the shared fields a ``view_submission``/``view_closed`` handler
    needs: the ``view`` payload itself, the clicking user id, and the
    enterprise id. Neither envelope carries a ``channel``/``message`` key
    the way ``block_actions`` does — thread context instead travels in the
    view's own ``private_metadata`` (parsed downstream in
    ``slack_hitl.py::_parse_private_metadata`` or
    ``slack_feedback_render.py::decode_feedback_private_metadata``).
    """
    view = payload.get("view") or {}
    clicking_user = str((payload.get("user") or {}).get("id", ""))
    enterprise_id = _enterprise_id_from_interactive(payload)
    return view, clicking_user, enterprise_id


async def handle_interactive(
    *,
    payload: dict[str, Any],
    hitl: SlackHitlHandler | None = None,
    home: SlackHomeHandler | None = None,
    feedback_handler: SlackFeedbackHandler | None = None,
) -> None:
    """Process one inbound Slack interactivity payload — ``block_actions``
    (HITL, feedback, or App Home button clicks), ``view_submission``, or
    ``view_closed`` (the ask_user/clarification form modal).

    Never raises — an escaping exception would leave the click unacked (the
    ack already happened in ``SlackSocketRunner`` before this is ever
    called, so there is no retry to protect here, but a clean failure mode
    still matters for the log).

    The handler availability checks are per-branch rather than up front: one
    surface being unconfigured must not disable the other's clicks.
    """
    try:
        payload_type = str(payload.get("type", ""))

        if payload_type == "view_submission":
            # No handler check up front: the callback_id below decides whose
            # modal this is, and each branch guards its own handler. Checking
            # `hitl` here would reject every feedback submission.
            view, clicking_user, enterprise_id = _view_submitter(payload)
            if not clicking_user:
                logger.warning("Malformed Slack view_submission payload — missing user")
                return
            callback_id = str(view.get("callback_id", ""))
            if callback_id == FEEDBACK_MODAL_CALLBACK_ID:
                if feedback_handler is None:
                    logger.error("Slack feedback handler unavailable — cannot process submission")
                    return
                await feedback_handler.handle_feedback_modal_submission(
                    enterprise_id=enterprise_id, view=view, clicking_slack_user_id=clicking_user,
                )
            else:
                if hitl is None:
                    logger.error("Slack HITL handler unavailable — cannot process submission")
                    return
                await hitl.handle_form_modal_submission(
                    enterprise_id=enterprise_id, view=view, clicking_slack_user_id=clicking_user,
                )
            return

        if payload_type == "view_closed":
            # The feedback modal sets notify_on_close=False, so this never fires
            # for it today — only the HITL ask_user form modal reaches here.
            view, clicking_user, enterprise_id = _view_submitter(payload)
            if not clicking_user:
                logger.warning("Malformed Slack view_closed payload — missing user")
                return
            if hitl is None:
                logger.error("Slack HITL handler unavailable — cannot process view_closed")
                return
            await hitl.handle_form_modal_closed(
                enterprise_id=enterprise_id, view=view, clicking_slack_user_id=clicking_user,
            )
            return

        actions = payload.get("actions") or []
        if not actions or not isinstance(actions[0], dict):
            return
        action = actions[0]
        action_id = str(action.get("action_id", ""))

        # App Home clicks are handled before _interactive_location below: they
        # arrive from a view, carrying no channel or message, so that helper
        # would hand back empty strings for every field it extracts.
        if action_id.startswith(HOME_PROMPT_ACTION_PREFIX):
            home_user = str((payload.get("user") or {}).get("id", ""))
            if not home_user:
                logger.warning("Malformed Slack App Home click — missing user")
                return
            if home is None:
                logger.error("Slack App Home handler unavailable — cannot run prompt")
                return
            await home.handle_prompt_click(
                enterprise_id=_enterprise_id_from_interactive(payload),
                slack_user_id=home_user,
                value=str(action.get("value", "")),
            )
            return
        if action_id == HOME_SIGN_IN_ACTION_ID:
            # A `url` button: Slack opens the link itself and still sends this
            # payload. Already acked by the transport, so there is nothing to do.
            logger.info("Slack App Home sign-in opened")
            return
        if action_id.startswith(HOME_CONNECT_ACTION_PREFIX) or action_id in (
            HOME_MANAGE_ALL_ACTION_ID,
            HOME_VIEW_TICKETS_ACTION_ID,
        ):
            # Also `url` buttons — Slack opens the web page itself. Logged rather
            # than dropped so the click is attributable.
            logger.info("Slack App Home link opened", action_id=action_id)
            return

        channel_id, thread_ts, message_ts, clicking_user, enterprise_id = _interactive_location(payload)

        if action_id.startswith("hitl_decision:"):
            if hitl is None:
                logger.error("Slack HITL handler unavailable — cannot process interactivity")
                return
            # value is "<decision>" or "<decision>:<tool_call_id>" — see
            # build_approval_blocks/_encode_decision_value. partition (not
            # split) because a value with no embedded id has no ':' at all.
            decision, _sep, tool_call_id = str(action.get("value", "")).partition(":")
            if not (channel_id and thread_ts and decision and clicking_user):
                logger.warning("Malformed Slack block_actions payload — missing required field")
                return
            await hitl.handle_decision(
                enterprise_id=enterprise_id,
                channel_id=channel_id,
                thread_ts=thread_ts,
                card_message_ts=message_ts,
                clicking_slack_user_id=clicking_user,
                decision=decision,
                expected_tool_call_id=tool_call_id,
            )
        elif action_id == ASK_USER_OPEN_MODAL_ACTION_ID:
            if hitl is None:
                logger.error("Slack HITL handler unavailable — cannot process interactivity")
                return
            trigger_id = str(payload.get("trigger_id", ""))
            if not (channel_id and thread_ts and clicking_user and trigger_id):
                logger.warning("Malformed Slack block_actions payload — missing required field")
                return
            await hitl.handle_open_form_modal(
                enterprise_id=enterprise_id,
                channel_id=channel_id,
                thread_ts=thread_ts,
                card_message_ts=message_ts,
                clicking_slack_user_id=clicking_user,
                trigger_id=trigger_id,
            )
        elif action_id == FEEDBACK_UP_ACTION_ID:
            message_id = str(action.get("value", ""))
            if feedback_handler is None or not (channel_id and thread_ts and message_id and clicking_user):
                logger.warning("Cannot process Slack feedback click — missing handler or field")
                return
            await feedback_handler.handle_thumbs_up(
                enterprise_id=enterprise_id,
                channel_id=channel_id,
                thread_ts=thread_ts,
                message_ts=message_ts,
                clicking_slack_user_id=clicking_user,
                message_id=message_id,
            )
        elif action_id == FEEDBACK_DOWN_OPEN_MODAL_ACTION_ID:
            message_id = str(action.get("value", ""))
            trigger_id = str(payload.get("trigger_id", ""))
            if feedback_handler is None or not (
                channel_id and thread_ts and message_id and clicking_user and trigger_id
            ):
                logger.warning("Cannot process Slack feedback click — missing handler or field")
                return
            await feedback_handler.handle_open_feedback_modal(
                enterprise_id=enterprise_id,
                channel_id=channel_id,
                thread_ts=thread_ts,
                message_ts=message_ts,
                clicking_slack_user_id=clicking_user,
                message_id=message_id,
                trigger_id=trigger_id,
            )
        else:
            logger.debug("Ignoring unhandled block_actions action_id", action_id=action_id)
    except Exception as exc:
        logger.exception("Slack interactive handling failed", error=str(exc))

"""Resumes a paused Slack-originated Dex turn from a Submit/Cancel click.

Sibling to ``SlackAgentRunner``, not a method on it — the button-click
lifecycle (ownership check against the caller's own ``user_sub``-scoped
mapping, editing an existing message, resuming rather than starting fresh)
is different enough from the message-turn lifecycle that folding it into
``SlackAgentRunner`` would mean branching every method on "message vs
click". Shares the same ``HitlThreadLock`` instance the message path and the
web routers use, keyed on ``lgp_thread_id`` — so a Slack button click and an
ordinary Slack/web message on the same thread correctly contend for it.

Data classification: Okta Restricted — carries employee identity and
conversation content.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from observability import bind_context, get_logger

from app.services.hitl_render import (
    build_approval_blocks,
    build_ask_user_modal_view,
    build_ask_user_prompt_blocks,
    build_submitted_summary_text,
    extract_modal_form_values,
    format_interrupt_prompt,
    is_ask_user_or_clarification,
    is_tool_approval,
    modal_form,
)
from app.services.langgraph_client import (
    LangGraphApiError,
    extract_answer_turn,
    extract_interrupts,
    extract_source_list,
)
from app.services.session import AgentAuthError, hydrate_agent_auth
from app.services.slack_agent import _GENERIC_ERROR, _build_context, _source_blocks
from app.services.slack_feedback_render import build_feedback_blocks
from app.services.slack_form_lock import clear_form_pause, mark_form_pause
from app.services.slack_markdown import escape_mrkdwn, markdown_to_slack_blocks

if TYPE_CHECKING:
    import redis as _redis

    from app.core.config import Settings
    from app.services.auth_store import AuthStore
    from app.services.hitl_thread_lock import HitlThreadLock
    from app.services.langgraph_client import LangGraphClient
    from app.services.okta_agent_delegation import OktaAgentDelegation
    from app.services.slack_client import SlackClient
    from app.services.slack_repository import SlackRepository

logger = get_logger(__name__)

# Templates for the card note shown after a decision — {user} is the
# clicking user's Slack mention, so the card reads as their decision
# rather than generic bot confirmation text.
_DECISION_NOTE = {
    "approve": "Submit — <@{user}> approved this action",
    "reject": "Cancel — <@{user}> did not approve this action",
}

_NOT_AUTHORIZED_TEXT = "You don't have an active request in this thread."

_BUSY_TEXT = "Someone's already acting on this — hang tight."

_EXPIRED_TEXT = (
    "Your Okta connection has expired. Message me again in this thread to reconnect."
)


def _parse_private_metadata(view: dict[str, Any]) -> tuple[str, str, str, str] | None:
    """Recover ``(channel_id, thread_ts, card_message_ts, tool_call_id)``
    from a modal view's ``private_metadata`` — the only place that context
    survives between opening the modal and its ``view_submission``/
    ``view_closed``, since neither payload carries a ``channel``/``message``
    key the way a ``block_actions`` click does (see
    ``build_ask_user_modal_view``). ``tool_call_id`` is '' for a modal opened
    before this field existed — treated as "accept any" by the resume check,
    same as an omitted id anywhere else in this binding.
    """
    raw = view.get("private_metadata") if isinstance(view, dict) else None
    if not isinstance(raw, str) or not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    channel_id = str(data.get("channel_id") or "")
    thread_ts = str(data.get("thread_ts") or "")
    card_message_ts = str(data.get("card_message_ts") or "")
    tool_call_id = str(data.get("tool_call_id") or "")
    if not (channel_id and thread_ts):
        return None
    return channel_id, thread_ts, card_message_ts, tool_call_id


class SlackHitlHandler:
    """Turns a Submit/Cancel button click into a LangGraph resume."""

    def __init__(
        self,
        *,
        slack_client: SlackClient,
        slack_repo: SlackRepository,
        langgraph: LangGraphClient,
        auth_store: AuthStore,
        okta_auth: Any,
        delegation: OktaAgentDelegation,
        registry: Any,
        settings: Settings,
        redis_client: _redis.Redis,
        thread_lock: HitlThreadLock,
    ) -> None:
        self._slack = slack_client
        self._repo = slack_repo
        self._langgraph = langgraph
        self._auth_store = auth_store
        self._okta_auth = okta_auth
        self._delegation = delegation
        self._registry = registry
        self._settings = settings
        self._redis = redis_client
        self._thread_lock = thread_lock

    async def handle_decision(
        self,
        *,
        enterprise_id: str,
        channel_id: str,
        thread_ts: str,
        card_message_ts: str,
        clicking_slack_user_id: str,
        decision: str,
        expected_tool_call_id: str = "",
    ) -> None:
        """Resume a paused thread from a Slack button click. Never raises."""
        if decision not in _DECISION_NOTE:
            logger.warning("Ignoring HITL button click with an unrecognized decision", decision=decision)
            return

        try:
            # Scoping the lookup to the clicker's own user_sub is the ownership
            # check: a non-owner (or unlinked user) simply gets no lgp_thread_id
            # back, rather than being compared against a single stored
            # slack_user_id — which no longer identifies "the" participant now
            # that a channel thread can hold one mapped thread per person.
            user_sub = await self._repo.get_user_sub(
                enterprise_id=enterprise_id, slack_user_id=clicking_slack_user_id,
            )
            if not user_sub:
                await self._safe_reply(channel_id, thread_ts, _NOT_AUTHORIZED_TEXT)
                return

            lgp_thread_id = await self._repo.get_lgp_thread_id(
                enterprise_id=enterprise_id,
                slack_channel_id=channel_id,
                slack_thread_ts=thread_ts,
                user_sub=user_sub,
            )
            if not lgp_thread_id:
                await self._safe_reply(channel_id, thread_ts, _NOT_AUTHORIZED_TEXT)
                return
        except Exception as exc:
            logger.exception("Slack HITL decision lookup failed", error=str(exc))
            return

        bind_context(thread_id=lgp_thread_id)

        # Same lock the message path and the web /runs/stream path take, keyed
        # on the same LGP thread id — a click racing another click, or a plain
        # message, on the same thread must not both proceed.
        lock_token = self._thread_lock.try_lock(lgp_thread_id)
        if lock_token is None:
            logger.info(
                "Slack HITL click arrived while a run was already in flight",
                lgp_thread_id=lgp_thread_id,
            )
            await self._safe_reply(channel_id, thread_ts, _BUSY_TEXT)
            return

        try:
            await self._resume_turn(
                lgp_thread_id=lgp_thread_id,
                user_sub=user_sub,
                channel_id=channel_id,
                thread_ts=thread_ts,
                card_message_ts=card_message_ts,
                decision=decision,
                clicking_slack_user_id=clicking_slack_user_id,
                expected_tool_call_id=expected_tool_call_id,
            )
        except AgentAuthError as exc:
            await self._safe_reply(channel_id, thread_ts, exc.user_message)
            await self._set_status(channel_id, thread_ts, "active")
        except LangGraphApiError as exc:
            logger.warning(
                "Slack HITL resume failed upstream",
                status=exc.status,
                detail=exc.detail[:200],
            )
            await self._safe_reply(channel_id, thread_ts, _GENERIC_ERROR)
            await self._set_status(channel_id, thread_ts, "active")
        except Exception as exc:
            logger.exception("Slack HITL resume failed", error=str(exc))
            await self._safe_reply(channel_id, thread_ts, _GENERIC_ERROR)
            await self._set_status(channel_id, thread_ts, "active")
        finally:
            self._thread_lock.unlock(lgp_thread_id, lock_token)

    async def _resume_turn(
        self,
        *,
        lgp_thread_id: str,
        user_sub: str,
        channel_id: str,
        thread_ts: str,
        card_message_ts: str,
        decision: str,
        clicking_slack_user_id: str,
        expected_tool_call_id: str = "",
    ) -> None:
        # A linked user whose credential record has aged out of Redis (90-day
        # sliding TTL) or been cleared must re-link, same as the message path.
        user_record = await self._auth_store.users.get(user_sub)
        if not user_record:
            await self._safe_reply(channel_id, thread_ts, _EXPIRED_TEXT)
            return

        access_token = await hydrate_agent_auth(
            user_sub=user_sub,
            user_record=user_record,
            auth_store=self._auth_store,
            okta_auth=self._okta_auth,
            delegation=self._delegation,
            registry=self._registry,
            settings=self._settings,
            redis_client=self._redis,
            session_id=f"slack:{channel_id}:{thread_ts}",
        )

        # Re-check the thread is still paused before resuming — guards a
        # second click on a card that a previous click already resolved. A
        # tool_call_id mismatch (the thread moved on to a different pause
        # since this card was posted) gets the same "already resolved"
        # treatment, not a hard error — resuming with THIS click's decision
        # against a DIFFERENT interrupt would silently answer the wrong
        # question.
        state = await self._langgraph.get_thread_state(lgp_thread_id, access_token)
        interrupts = extract_interrupts(state)
        current_tool_call_id = (
            str(interrupts[0].get("tool_call_id") or "") if interrupts and isinstance(interrupts[0], dict) else ""
        )
        stale = expected_tool_call_id and current_tool_call_id and expected_tool_call_id != current_tool_call_id
        if not interrupts or stale:
            await self._update_card(channel_id, card_message_ts, note="_Already resolved._")
            await self._set_status(channel_id, thread_ts, "active")
            return

        # Remove the card's buttons immediately — Slack does not auto-disable
        # them after one click, so this is the primary double-click defense
        # (the per-thread lock above is the second, for a near-simultaneous
        # click that races ahead of this update).
        await self._update_card(
            channel_id,
            card_message_ts,
            note=_DECISION_NOTE[decision].format(user=clicking_slack_user_id),
        )
        await self._set_status(channel_id, thread_ts, "processing")

        try:
            response, _kendra_context = await self._langgraph.wait_run_streamed(
                lgp_thread_id,
                resume_value={"message": decision},
                context=_build_context(user_record),
                access_token=access_token,
            )
        except Exception:
            # The resume never reached LGP (or LGP never answered), so the
            # thread is still paused on this same interrupt — but the card
            # above already lost its buttons. Without restoring them there
            # is nothing left to retry with; the outer handler's own
            # except clauses still log/reply/reset status after this re-raises.
            await self._restore_card(channel_id, card_message_ts, interrupts[0])
            raise

        # A single turn can pause more than once (multi-HITL). Check BEFORE
        # building/posting a reply — on a chained pause the latest AI message
        # in `response` is the just-resolved control prompt (hitl_kind), not
        # a real answer; posting it would duplicate stale prompt text to the
        # user. Mirrors _run_streamed's own ordering for the non-resume path.
        next_state = await self._langgraph.get_thread_state(lgp_thread_id, access_token)
        next_interrupts = extract_interrupts(next_state)
        if next_interrupts:
            await self._post_interrupt(channel_id, thread_ts, next_interrupts[0])
            await self._set_status(channel_id, thread_ts, "suspended")
            return

        reply, message = extract_answer_turn(response)
        if not reply:
            logger.warning("Dex resume returned no assistant message")
            reply = _GENERIC_ERROR
            message = None
        sources = extract_source_list(message)
        message_id = str(message.get("id") or "") if isinstance(message, dict) else ""
        feedback_blocks = build_feedback_blocks(message_id=message_id) if message_id else []
        # `text` is the notification / accessibility fallback and Slack parses it as mrkdwn, so
        # model text is escaped there too — the blocks are already neutralised by the converter.
        await self._safe_reply(
            channel_id, thread_ts, escape_mrkdwn(reply),
            blocks=[*markdown_to_slack_blocks(reply), *(_source_blocks(sources) or []), *feedback_blocks],
        )
        await self._set_status(channel_id, thread_ts, "active")

    async def handle_open_form_modal(
        self,
        *,
        enterprise_id: str,
        channel_id: str,
        thread_ts: str,
        card_message_ts: str,
        clicking_slack_user_id: str,
        trigger_id: str,
    ) -> None:
        """Open the ask_user/clarification form modal from a "Fill out form"
        button click. Never raises.

        Re-reads the thread's current pause before opening the modal — a
        stale click (the pause already resolved via another path) must not
        open a modal for a form that no longer applies. ``trigger_id``
        expires ~3s after Slack issues it, so everything after the ownership
        lookups is one auth hydrate, one state read, one ``views.open`` call
        — no thread lock, since opening a modal does not touch the graph.
        """
        try:
            user_sub = await self._repo.get_user_sub(
                enterprise_id=enterprise_id, slack_user_id=clicking_slack_user_id,
            )
            if not user_sub:
                await self._safe_reply(channel_id, thread_ts, _NOT_AUTHORIZED_TEXT)
                return

            lgp_thread_id = await self._repo.get_lgp_thread_id(
                enterprise_id=enterprise_id,
                slack_channel_id=channel_id,
                slack_thread_ts=thread_ts,
                user_sub=user_sub,
            )
            if not lgp_thread_id:
                await self._safe_reply(channel_id, thread_ts, _NOT_AUTHORIZED_TEXT)
                return

            user_record = await self._auth_store.users.get(user_sub)
            if not user_record:
                await self._safe_reply(channel_id, thread_ts, _EXPIRED_TEXT)
                return

            access_token = await hydrate_agent_auth(
                user_sub=user_sub,
                user_record=user_record,
                auth_store=self._auth_store,
                okta_auth=self._okta_auth,
                delegation=self._delegation,
                registry=self._registry,
                settings=self._settings,
                redis_client=self._redis,
                session_id=f"slack:{channel_id}:{thread_ts}",
            )

            state = await self._langgraph.get_thread_state(lgp_thread_id, access_token)
            interrupts = extract_interrupts(state)
            if not interrupts:
                await self._update_card(channel_id, card_message_ts, note="_Already resolved._")
                clear_form_pause(self._redis, channel_id=channel_id, thread_ts=thread_ts)
                return

            form = interrupts[0].get("form") if isinstance(interrupts[0], dict) else None
            if not isinstance(form, dict) or not (form.get("fields") or []):
                await self._safe_reply(channel_id, thread_ts, _GENERIC_ERROR)
                clear_form_pause(self._redis, channel_id=channel_id, thread_ts=thread_ts)
                return

            private_metadata = json.dumps(
                {
                    "channel_id": channel_id,
                    "thread_ts": thread_ts,
                    "card_message_ts": card_message_ts,
                    "tool_call_id": str(interrupts[0].get("tool_call_id") or ""),
                }
            )
            view = build_ask_user_modal_view(form=form, private_metadata=private_metadata)
            await self._slack.open_view(trigger_id=trigger_id, view=view)
        except Exception as exc:
            logger.exception("Slack open-form-modal failed", error=str(exc))

    async def handle_form_modal_submission(
        self,
        *,
        enterprise_id: str,
        view: dict[str, Any],
        clicking_slack_user_id: str,
    ) -> None:
        """Resume a paused ask_user/clarification thread from a modal
        submit. Never raises. Always ack'd empty (no ``response_action``) —
        required-field enforcement is Slack's own concern via each input
        block's ``optional`` flag, and the agent already tolerates a partial
        ``form_values`` submission with no validation error.
        """
        metadata = _parse_private_metadata(view)
        if metadata is None:
            logger.warning("Slack view_submission missing/malformed private_metadata")
            return
        channel_id, thread_ts, card_message_ts, tool_call_id = metadata
        await self._resume_ask_user_from_modal(
            enterprise_id=enterprise_id,
            channel_id=channel_id,
            thread_ts=thread_ts,
            card_message_ts=card_message_ts,
            clicking_slack_user_id=clicking_slack_user_id,
            view=view,
            cancelled=False,
            expected_tool_call_id=tool_call_id,
        )

    async def handle_form_modal_closed(
        self,
        *,
        enterprise_id: str,
        view: dict[str, Any],
        clicking_slack_user_id: str,
    ) -> None:
        """Resume a paused ask_user/clarification thread as cancelled, from
        the modal being closed without submitting (Slack's own Cancel/X —
        fires only because the view sets ``notify_on_close``). Never raises.
        """
        metadata = _parse_private_metadata(view)
        if metadata is None:
            logger.warning("Slack view_closed missing/malformed private_metadata")
            return
        channel_id, thread_ts, card_message_ts, tool_call_id = metadata
        await self._resume_ask_user_from_modal(
            enterprise_id=enterprise_id,
            channel_id=channel_id,
            thread_ts=thread_ts,
            card_message_ts=card_message_ts,
            clicking_slack_user_id=clicking_slack_user_id,
            view=view,
            cancelled=True,
            expected_tool_call_id=tool_call_id,
        )

    async def cancel_ask_user_pause(
        self,
        *,
        enterprise_id: str,
        channel_id: str,
        thread_ts: str,
        card_message_ts: str,
        clicking_slack_user_id: str,
    ) -> None:
        """Cancel a paused ask_user/clarification thread — same resume as
        the modal's own Cancel/close, but triggered by
        ``SlackAgentRunner``'s two-strike check (a second typed reply while
        the "Fill out form" button was still the only valid answer) rather
        than a Slack interactivity payload. Never raises.

        No ``view`` exists on this path (there was no modal submission), but
        ``_resume_ask_user_from_modal``'s ``cancelled=True`` branch never
        reads one — it short-circuits straight to the ``{"message":
        "cancel"}`` resume bridge. Likewise no ``tool_call_id`` to verify —
        this cancel comes from the two-strike flag (``slack_form_lock.py``),
        not a modal's ``private_metadata``, so it carries none; an empty
        expected id is "accept whatever the thread is paused on now", the
        same as every other binding point in this module when the id is
        unknown.
        """
        await self._resume_ask_user_from_modal(
            enterprise_id=enterprise_id,
            channel_id=channel_id,
            thread_ts=thread_ts,
            card_message_ts=card_message_ts,
            clicking_slack_user_id=clicking_slack_user_id,
            view={},
            cancelled=True,
            expected_tool_call_id="",
        )

    async def _resume_ask_user_from_modal(
        self,
        *,
        enterprise_id: str,
        channel_id: str,
        thread_ts: str,
        card_message_ts: str,
        clicking_slack_user_id: str,
        view: dict[str, Any],
        cancelled: bool,
        expected_tool_call_id: str = "",
    ) -> None:
        """Ownership check + thread lock around ``_resume_ask_user_turn`` —
        shared by both the submit and close-without-submitting paths."""
        try:
            user_sub = await self._repo.get_user_sub(
                enterprise_id=enterprise_id, slack_user_id=clicking_slack_user_id,
            )
            if not user_sub:
                await self._safe_reply(channel_id, thread_ts, _NOT_AUTHORIZED_TEXT)
                return

            lgp_thread_id = await self._repo.get_lgp_thread_id(
                enterprise_id=enterprise_id,
                slack_channel_id=channel_id,
                slack_thread_ts=thread_ts,
                user_sub=user_sub,
            )
            if not lgp_thread_id:
                await self._safe_reply(channel_id, thread_ts, _NOT_AUTHORIZED_TEXT)
                return
        except Exception as exc:
            logger.exception("Slack modal resume lookup failed", error=str(exc))
            return

        bind_context(thread_id=lgp_thread_id)

        # Same lock the message path and the web /runs/stream path take.
        lock_token = self._thread_lock.try_lock(lgp_thread_id)
        if lock_token is None:
            logger.info(
                "Slack modal resume arrived while a run was already in flight",
                lgp_thread_id=lgp_thread_id,
            )
            await self._safe_reply(channel_id, thread_ts, _BUSY_TEXT)
            return

        try:
            await self._resume_ask_user_turn(
                lgp_thread_id=lgp_thread_id,
                user_sub=user_sub,
                channel_id=channel_id,
                thread_ts=thread_ts,
                card_message_ts=card_message_ts,
                view=view,
                cancelled=cancelled,
                expected_tool_call_id=expected_tool_call_id,
            )
        except AgentAuthError as exc:
            await self._safe_reply(channel_id, thread_ts, exc.user_message)
            await self._set_status(channel_id, thread_ts, "active")
        except LangGraphApiError as exc:
            logger.warning(
                "Slack modal resume failed upstream",
                status=exc.status,
                detail=exc.detail[:200],
            )
            await self._safe_reply(channel_id, thread_ts, _GENERIC_ERROR)
            await self._set_status(channel_id, thread_ts, "active")
        except Exception as exc:
            logger.exception("Slack modal resume failed", error=str(exc))
            await self._safe_reply(channel_id, thread_ts, _GENERIC_ERROR)
            await self._set_status(channel_id, thread_ts, "active")
        finally:
            self._thread_lock.unlock(lgp_thread_id, lock_token)

    async def _resume_ask_user_turn(
        self,
        *,
        lgp_thread_id: str,
        user_sub: str,
        channel_id: str,
        thread_ts: str,
        card_message_ts: str,
        view: dict[str, Any],
        cancelled: bool,
        expected_tool_call_id: str = "",
    ) -> None:
        user_record = await self._auth_store.users.get(user_sub)
        if not user_record:
            await self._safe_reply(channel_id, thread_ts, _EXPIRED_TEXT)
            return

        access_token = await hydrate_agent_auth(
            user_sub=user_sub,
            user_record=user_record,
            auth_store=self._auth_store,
            okta_auth=self._okta_auth,
            delegation=self._delegation,
            registry=self._registry,
            settings=self._settings,
            redis_client=self._redis,
            session_id=f"slack:{channel_id}:{thread_ts}",
        )

        # Re-check the thread is still paused before resuming — guards a
        # second submit on a modal a previous submit already resolved. A
        # tool_call_id mismatch (the thread moved on to a different pause
        # since this modal opened) is treated the same way — a legitimate
        # stale submit, not an error — rather than resuming the WRONG
        # interrupt with this modal's answers.
        state = await self._langgraph.get_thread_state(lgp_thread_id, access_token)
        interrupts = extract_interrupts(state)
        current_tool_call_id = (
            str(interrupts[0].get("tool_call_id") or "") if interrupts and isinstance(interrupts[0], dict) else ""
        )
        stale = expected_tool_call_id and current_tool_call_id and expected_tool_call_id != current_tool_call_id
        if not interrupts or stale:
            await self._update_card(channel_id, card_message_ts, note="_Already resolved._")
            await self._set_status(channel_id, thread_ts, "active")
            clear_form_pause(self._redis, channel_id=channel_id, thread_ts=thread_ts)
            return

        form = interrupts[0].get("form") if isinstance(interrupts[0], dict) else None
        selected_values = (
            {}
            if cancelled or not isinstance(form, dict)
            else extract_modal_form_values(view, form)
        )

        # A submit with a form shows its summary instead of a status note (as
        # on web); the note is only the fallback for a cancel or a form-less pause.
        note = "_Cancelled_" if cancelled else "_Continuing…_"
        summary = (
            build_submitted_summary_text(form, selected_values)
            if not cancelled and isinstance(form, dict)
            else None
        )
        await self._update_card(channel_id, card_message_ts, note=note, summary=summary)
        await self._set_status(channel_id, thread_ts, "processing")
        # This pause is resolving one way or another from here on — any
        # chained pause the resume produces gets its own fresh mark via
        # _post_interrupt, not a stale leftover from this one.
        clear_form_pause(self._redis, channel_id=channel_id, thread_ts=thread_ts)

        # "cancel" is the plain-text bridge spelling _handle_ask_user's
        # _CANCEL_WORDS accepts (human_input.py). A submit resumes via the
        # structured form_values contract instead — top-level, not nested
        # under "message" — since every field is keyed by its own id, not
        # one free-text string; render_form_answers (agent-side) tolerates a
        # partial dict missing any field's id with no validation error, so
        # an all-optional form left blank is a legitimate partial answer.
        resume_value = {"message": "cancel"} if cancelled else {"form_values": selected_values}
        try:
            response, _kendra_context = await self._langgraph.wait_run_streamed(
                lgp_thread_id,
                resume_value=resume_value,
                context=_build_context(user_record),
                access_token=access_token,
            )
        except Exception:
            # Same restore as _resume_turn: the thread is still paused on
            # this interrupt, but the card above already lost its button
            # (and the form-pause flag was already cleared) — put both back
            # rather than leaving a dead card with nothing to retry.
            await self._restore_card(channel_id, card_message_ts, interrupts[0])
            if (
                is_ask_user_or_clarification(interrupts[0])
                and isinstance(form, dict)
                and (form.get("fields") or [])
            ):
                mark_form_pause(
                    self._redis, channel_id=channel_id, thread_ts=thread_ts, card_message_ts=card_message_ts,
                )
            raise

        # A single turn can pause more than once (multi-HITL). Check BEFORE
        # building/posting a reply — on a chained pause the latest AI message
        # in `response` is the just-resolved control prompt (hitl_kind), not
        # a real answer; posting it would duplicate stale prompt text to the
        # user. Mirrors _run_streamed's own ordering for the non-resume path.
        next_state = await self._langgraph.get_thread_state(lgp_thread_id, access_token)
        next_interrupts = extract_interrupts(next_state)
        if next_interrupts:
            await self._post_interrupt(channel_id, thread_ts, next_interrupts[0])
            await self._set_status(channel_id, thread_ts, "suspended")
            return

        reply, message = extract_answer_turn(response)
        if not reply:
            logger.warning("Dex resume returned no assistant message")
            reply = _GENERIC_ERROR
            message = None
        sources = extract_source_list(message)
        message_id = str(message.get("id") or "") if isinstance(message, dict) else ""
        feedback_blocks = build_feedback_blocks(message_id=message_id) if message_id else []
        await self._safe_reply(
            channel_id, thread_ts, reply,
            blocks=[*markdown_to_slack_blocks(reply), *(_source_blocks(sources) or []), *feedback_blocks],
        )
        await self._set_status(channel_id, thread_ts, "active")

    async def _post_interrupt(
        self, channel_id: str, thread_ts: str, payload: dict[str, Any],
    ) -> None:
        """Post the next pause in a chained multi-HITL turn.

        When it's an ask_user/clarification card with a form (the "Fill out
        form" button included), marks the thread as awaiting that form —
        see ``slack_form_lock.py`` and the two-strike check in
        ``SlackAgentRunner.handle_message``.
        """
        prompt = format_interrupt_prompt(payload)
        # Escaped for the top-level `text` fallback; the blocks are built from the raw prompt.
        fallback = escape_mrkdwn(prompt)
        form = modal_form(payload)
        if is_tool_approval(payload):
            decisions = [d for d in (payload.get("decisions") or []) if d in _DECISION_NOTE]
            blocks = build_approval_blocks(
                prompt=prompt, decisions=decisions, tool_call_id=str(payload.get("tool_call_id") or ""),
            )
            await self._safe_reply(channel_id, thread_ts, fallback, blocks=blocks)
        elif is_ask_user_or_clarification(payload):
            blocks = build_ask_user_prompt_blocks(question=prompt, form=form)
            response = await self._safe_reply(channel_id, thread_ts, fallback, blocks=blocks)
            card_ts = str((response or {}).get("ts") or "")
            if card_ts and isinstance(form, dict) and (form.get("fields") or []):
                mark_form_pause(
                    self._redis, channel_id=channel_id, thread_ts=thread_ts, card_message_ts=card_ts,
                )
        else:
            await self._safe_reply(channel_id, thread_ts, fallback, blocks=markdown_to_slack_blocks(prompt))

    async def _restore_card(
        self, channel_id: str, message_ts: str, payload: dict[str, Any],
    ) -> None:
        """Put a card's buttons back after a resume failed partway through —
        the thread is still paused on this same interrupt, so this is the
        same per-type rendering ``_post_interrupt`` uses for a *new* card,
        just edited back onto the existing one via ``update_message``
        instead of posted fresh. Best-effort, same as ``_update_card``: a
        failed restore must not mask the resume failure that's already
        propagating.
        """
        if not message_ts:
            return
        prompt = format_interrupt_prompt(payload)
        form = modal_form(payload)
        if is_tool_approval(payload):
            decisions = [d for d in (payload.get("decisions") or []) if d in _DECISION_NOTE]
            blocks = build_approval_blocks(
                prompt=prompt, decisions=decisions, tool_call_id=str(payload.get("tool_call_id") or ""),
            )
        elif is_ask_user_or_clarification(payload):
            blocks = build_ask_user_prompt_blocks(question=prompt, form=form)
        else:
            blocks = markdown_to_slack_blocks(prompt)
        try:
            await self._slack.update_message(
                channel=channel_id, ts=message_ts, text=escape_mrkdwn(prompt), blocks=blocks,
            )
        except Exception as exc:
            logger.warning("Could not restore Slack HITL card after a failed resume", error=str(exc))

    async def _update_card(
        self, channel_id: str, message_ts: str, *, note: str, summary: str | None = None,
    ) -> None:
        """Best-effort — a failed card edit must not abort an otherwise good resume.

        ``summary`` (a submitted form's question/answer recap) replaces the
        status ``note`` entirely, matching the web UI, which shows only the
        "Submitted summary" bubble with no "Continuing…" line."""
        if not message_ts:
            return
        body = summary or note
        try:
            await self._slack.update_message(
                channel=channel_id,
                ts=message_ts,
                text=body,
                # expand=True keeps a long summary fully visible instead of
                # collapsing behind Slack's "see more".
                blocks=[{"type": "section", "text": {"type": "mrkdwn", "text": body}, "expand": True}],
            )
        except Exception as exc:
            logger.warning("Could not update Slack HITL card", error=str(exc))

    async def _set_status(self, channel_id: str, thread_ts: str, status: str) -> None:
        """Best-effort — a failed indicator must not kill an otherwise good resume."""
        try:
            await self._slack.set_session_status(
                channel=channel_id, thread_ts=thread_ts, status=status,
            )
        except Exception as exc:
            logger.warning(
                "Could not set Slack session status",
                slack_status=status,
                error=str(exc),
            )

    async def _safe_reply(
        self,
        channel_id: str,
        thread_ts: str,
        text: str,
        *,
        blocks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any] | None:
        """Post a message, swallowing failures — we are already on an error/edge path.

        Returns the raw ``chat.postMessage`` response (its ``ts`` is how
        ``_post_interrupt`` tracks a chained ask_user pause's card for the
        two-strike check), or ``None`` on failure.
        """
        try:
            return await self._slack.post_message(
                channel=channel_id,
                thread_ts=thread_ts or None,
                text=text,
                blocks=blocks,
            )
        except Exception as exc:
            logger.warning("Could not deliver Slack HITL reply", error=str(exc))
            return None

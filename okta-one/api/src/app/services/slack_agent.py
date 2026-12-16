"""Runs a Slack message through the Dex agent.

Owns the Slack-side turn: resolve identity, validate credentials, find or create
the LangGraph thread, run it, post the answer.

Streams the agent's thinking steps as it works, matching the web UI: each step is
a ``task_update`` row collapsed under a plan header, and the answer finalizes the
stream. The answer is read from thread state rather than the stream because
``postprocess`` rewrites it after the stream emits ``final_answer``.

Data classification: Okta Restricted — carries employee identity and
conversation content.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from observability import bind_context, get_logger
from observability.client_context import CLIENT_SLACK, DEFAULT_TRAFFIC

from app.services.auth_store import SLACK_LINK_TTL
from app.services.hitl_render import (
    build_approval_blocks,
    build_ask_user_prompt_blocks,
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
from app.services.slack_client import split_markdown
from app.services.slack_feedback_render import build_feedback_blocks
from app.services.slack_form_lock import (
    clear_form_pause,
    get_form_pause,
    mark_form_pause,
    record_stray_message,
)
from app.services.slack_link import build_account_link_url
from app.services.slack_markdown import escape_mrkdwn, markdown_to_slack_blocks, safe_slack_url
from app.services.turn_listeners import ORIGIN_SLACK, CompletedTurn, TurnListeners

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    import redis as _redis

    from app.api.v1.schemas import Source
    from app.core.config import Settings
    from app.services.auth_store import AuthStore
    from app.services.hitl_thread_lock import HitlThreadLock
    from app.services.langgraph_client import LangGraphClient
    from app.services.okta_agent_delegation import OktaAgentDelegation
    from app.services.slack_client import SlackClient
    from app.services.slack_repository import SlackRepository

logger = get_logger(__name__)

_UNLINKED_TEXT = "Connect your Okta account so I can help you."

_GENERIC_ERROR = (
    "Something went wrong on my side and I couldn't finish that. Please try again in a moment."
)

_BUSY_TEXT = "I'm still working on your previous message — I'll reply to that one first."

# Header the finished thinking steps collapse under, in the Slack plan block.
_PLAN_TITLE = "Thinking"

# Slack's own ceilings on a context block, per its Block Kit reference: a text
# object is "minimum length is 1 and maximum length is 3000 characters", and a
# context block's elements field says "Maximum number of items is 10". Citations
# are packed to fit these; the number of sources shown is never capped.
_SOURCE_ELEMENT_LIMIT = 3000
_CONTEXT_ELEMENTS_MAX = 10

# Prefix on a turn echoed from the web UI, so the Slack thread does not appear to
# show a question the user never asked there. Rendered italic by the caller.
_WEB_TURN_MARKER = "Asked from the web:"


class SlackAgentRunner:
    """Turns an inbound Slack message into a Dex run and a Slack reply."""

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
        turn_listeners: TurnListeners | None = None,
        hitl_handler: Any = None,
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
        # Other surfaces watching this conversation. Its own listener is registered
        # here too; the registry skips handing a surface its own turn.
        self._listeners = turn_listeners or TurnListeners()
        # Optional: lets a second stray typed message during an active form
        # pause cancel it via the same logic SlackHitlHandler already uses
        # for an explicit Cancel click. Loosely typed (like okta_auth/
        # registry above) to avoid a slack_hitl.py <-> slack_agent.py import
        # cycle — slack_hitl.py already imports from this module.
        self._hitl_handler = hitl_handler

    async def handle_message(
        self,
        *,
        enterprise_id: str,
        slack_user_id: str,
        channel_id: str,
        thread_ts: str,
        text: str,
        channel_type: str = "",
        session_initiator_id: str = "",
    ) -> bool:
        """Run one Slack turn end to end. Never raises — replies with the error.

        Returns False only when the user could not be told anything at all, so the
        caller can release its de-dupe claim and let Slack's retry try again.

        ``session_initiator_id`` attributes a newly created agent session to a
        user other than the thread root's author. Needed only when Dex itself
        posted the root — an App Home chicklet click — and ignored by Slack once
        the session exists.
        """
        # Two-strike handling for a typed reply that arrives while the thread
        # is paused waiting on the "Fill out form" button — Slack has no API
        # to disable the composer, so this is the fastest reachable
        # alternative: a near-instant redirect on the first stray message
        # (no agent call at all), then an actual cancel on the second so the
        # user isn't stuck typing into a pause that will never resume from
        # free text. Checked before anything else in this method so the
        # first-strike path never pays for a status update or auth hydrate.
        pause = get_form_pause(self._redis, channel_id=channel_id, thread_ts=thread_ts)
        if pause is not None:
            strikes = record_stray_message(self._redis, channel_id=channel_id, thread_ts=thread_ts)
            if strikes <= 1:
                try:
                    await self._slack.post_ephemeral(
                        channel=channel_id,
                        user=slack_user_id,
                        thread_ts=thread_ts or None,
                        text=(
                            "Please use the *Fill out form* button above to answer — "
                            "or send your message again to skip the form and continue by text."
                        ),
                    )
                    return True
                except Exception as exc:
                    logger.warning("Could not deliver Slack form-pause nudge", error=str(exc))
                    return False
            # The actual cancel resume (SlackHitlHandler.cancel_ask_user_pause)
            # already drops the card's button as part of marking it
            # cancelled — same _update_card path a modal Cancel/close takes
            # — so there is nothing extra to disable here. If no handler is
            # wired (should not happen outside tests), the stale card and
            # pause state are still cleared below rather than left stuck.
            if self._hitl_handler is not None:
                try:
                    await self._hitl_handler.cancel_ask_user_pause(
                        enterprise_id=enterprise_id,
                        channel_id=channel_id,
                        thread_ts=thread_ts,
                        card_message_ts=pause["card_message_ts"],
                        clicking_slack_user_id=slack_user_id,
                    )
                except Exception as exc:
                    logger.warning("Could not cancel Slack form pause", error=str(exc))
            clear_form_pause(self._redis, channel_id=channel_id, thread_ts=thread_ts)
            # Falls through: the typed text that triggered the cancel starts
            # an ordinary new turn below, same as any other message.

        # Identity lookup, credential checks and the token refresh in
        # hydrate_agent_auth all run before any stream exists, and leg-2 OAuth can
        # make that take seconds. Without this the DM looks ignored for that whole
        # window — and the unlinked path never opens a stream at all. The thinking
        # steps take over once streaming starts.
        #
        # The finally block is load-bearing: agents.sessions.setStatus has no
        # auto-clear or timeout, so any path that skips `active` leaves a permanent
        # spinner. stop_stream carries session_status too, so a streamed turn has
        # usually cleared it already; setting `active` again is harmless.
        # First status call of a turn is what creates the session, so the
        # initiator must ride on THIS one — later calls ignore it.
        await self._set_status(
            channel_id, thread_ts, "processing", initiator_user_id=session_initiator_id
        )
        delivered = True
        paused = False
        try:
            paused = await self._run_turn(
                enterprise_id=enterprise_id,
                slack_user_id=slack_user_id,
                channel_id=channel_id,
                thread_ts=thread_ts,
                text=text,
                channel_type=channel_type,
            )
        except AgentAuthError as exc:
            if exc.needs_relogin:
                # Slack has no other sign-in entry point, so text alone leaves the
                # user stuck. Give them the same one-click button an unlinked user
                # gets, with the reason as the lead.
                delivered = await self._send_connect_prompt(
                    enterprise_id=enterprise_id,
                    slack_user_id=slack_user_id,
                    channel_id=channel_id,
                    thread_ts=thread_ts,
                    lead_text=exc.user_message,
                    button_text="Connect Okta account",
                )
            else:
                delivered = await self._safe_reply(channel_id, thread_ts, exc.user_message)
        except LangGraphApiError as exc:
            logger.warning(
                "Slack run failed upstream",
                status=exc.status,
                detail=exc.detail[:200],
            )
            delivered = await self._safe_reply(channel_id, thread_ts, _GENERIC_ERROR)
        except Exception as exc:
            logger.exception("Slack run failed", error=str(exc))
            delivered = await self._safe_reply(channel_id, thread_ts, _GENERIC_ERROR)
        finally:
            # A pause already left the status at "suspended" (set inside
            # _run_turn, while the thread lock was still held) — resetting to
            # "active" here would immediately clobber it.
            if not paused:
                await self._set_status(channel_id, thread_ts, "active")
        return delivered

    async def _set_status(
        self,
        channel_id: str,
        thread_ts: str,
        status: str,
        *,
        initiator_user_id: str = "",
    ) -> None:
        """Best-effort — a failed indicator must not kill an otherwise good run."""
        try:
            await self._slack.set_session_status(
                channel=channel_id,
                thread_ts=thread_ts,
                status=status,
                initiator_user_id=initiator_user_id,
            )
        except Exception as exc:
            logger.warning(
                "Could not set Slack session status",
                slack_status=status,
                error=str(exc),
            )

    async def _run_turn(
        self,
        *,
        enterprise_id: str,
        slack_user_id: str,
        channel_id: str,
        thread_ts: str,
        text: str,
        channel_type: str = "",
    ) -> bool:
        """Run one turn. Returns whether it left the thread paused on a HITL interrupt."""
        user_sub = await self._repo.get_user_sub(
            enterprise_id=enterprise_id,
            slack_user_id=slack_user_id,
        )
        if not user_sub:
            logger.info("Slack user is not linked", slack_user=slack_user_id[:12])
            await self._send_connect_prompt(
                enterprise_id=enterprise_id,
                slack_user_id=slack_user_id,
                channel_id=channel_id,
                thread_ts=thread_ts,
            )
            return False

        # A linked user whose credential record has aged out of Redis (90-day
        # sliding TTL) or been cleared must re-link, same as an unlinked one.
        user_record = await self._auth_store.users.get(user_sub)
        if not user_record:
            logger.info(
                "Slack user linked but user record is gone",
                slack_user=slack_user_id[:12],
                user_sub=user_sub[:8],
            )
            await self._send_connect_prompt(
                enterprise_id=enterprise_id,
                slack_user_id=slack_user_id,
                channel_id=channel_id,
                thread_ts=thread_ts,
            )
            return False

        access_token = await hydrate_agent_auth(
            user_sub=user_sub,
            user_record=user_record,
            auth_store=self._auth_store,
            okta_auth=self._okta_auth,
            delegation=self._delegation,
            registry=self._registry,
            settings=self._settings,
            redis_client=self._redis,
            # No web session here; identifies the Slack thread in ref_id logs.
            session_id=f"slack:{channel_id}:{thread_ts}",
        )

        lgp_thread_id = await self._resolve_thread(
            enterprise_id=enterprise_id,
            slack_user_id=slack_user_id,
            channel_id=channel_id,
            thread_ts=thread_ts,
            user_sub=user_sub,
            access_token=access_token,
            first_message=text,
            channel_type=channel_type,
        )
        bind_context(thread_id=lgp_thread_id)

        # Same lock the web /runs/stream path takes, keyed on the same LGP thread
        # id — so two Slack messages, or a Slack message and a web message, cannot
        # race LangGraph's checkpoint for one thread. The pod-wide semaphore caps
        # total volume but says nothing about per-thread ordering. Held through
        # the pause-check-and-card-post below too, not just the run itself, so a
        # button click cannot race a card that has not finished posting yet.
        lock_token = self._thread_lock.try_lock(lgp_thread_id)
        if lock_token is None:
            logger.info(
                "Slack message arrived while a run was already in flight",
                lgp_thread_id=lgp_thread_id,
            )
            await self._safe_reply(channel_id, thread_ts, _BUSY_TEXT)
            return False

        context = _build_context(user_record)
        try:
            # Decide fresh-vs-resume the same way the web router's /runs/stream
            # does: read LGP's own checkpointed state rather than trusting a
            # Redis mirror. Without this, every inbound Slack message
            # unconditionally started a brand new turn — fine for the
            # structured-form pause (the two-strike check above already
            # intercepts a stray typed reply to that one), but a form-less
            # ask_user/clarification pause has no tracked flag and no button
            # at all, so a typed answer to it silently kicked off an
            # unrelated fresh turn instead of resuming.
            try:
                state = await self._langgraph.get_thread_state(lgp_thread_id, access_token)
                interrupts = extract_interrupts(state)
            except LangGraphApiError as exc:
                # Mirrors the web router: if state can't be read, default to a
                # fresh run. A fresh input against an actually-paused thread is
                # recoverable (LGP returns an error the user can retry);
                # blocking here on an unrelated read failure would be worse.
                logger.warning(
                    "Slack is-paused check failed — defaulting to a fresh run",
                    status=exc.status,
                    detail=exc.detail[:200],
                )
                interrupts = []

            if interrupts:
                return await self._resume_paused_turn(
                    lgp_thread_id=lgp_thread_id,
                    channel_id=channel_id,
                    thread_ts=thread_ts,
                    text=text,
                    context=context,
                    access_token=access_token,
                )

            return await self._run_streamed(
                lgp_thread_id=lgp_thread_id,
                channel_id=channel_id,
                thread_ts=thread_ts,
                text=text,
                context=context,
                access_token=access_token,
                user_sub=user_sub,
            )
        finally:
            self._thread_lock.unlock(lgp_thread_id, lock_token)

    async def _resume_paused_turn(
        self,
        *,
        lgp_thread_id: str,
        channel_id: str,
        thread_ts: str,
        text: str,
        context: dict[str, Any],
        access_token: str,
    ) -> bool:
        """Resume a thread already paused on a HITL interrupt that has no
        tracked form-pause flag — a form-less ask_user/clarification (or a
        tool_approval the agent lets through free text), where no "Fill out
        form" button exists for the two-strike check in ``handle_message`` to
        catch. The typed message is bridged to the interrupt the same way a
        button click's decision is (``SlackHitlHandler._resume_turn``).

        No live stream exists for this reply (unlike ``_run_streamed``, which
        posts progress into one as it goes) — posted directly instead.

        Returns whether the resume left the thread paused again, same
        contract ``_run_streamed`` exposes to ``handle_message``.
        """
        await self._set_status(channel_id, thread_ts, "processing")
        response, _kendra_context = await self._langgraph.wait_run_streamed(
            lgp_thread_id,
            resume_value={"message": text},
            context=context,
            access_token=access_token,
        )

        # A single turn can pause more than once (multi-HITL). Check BEFORE
        # building/posting a reply — on a chained pause the latest AI message
        # in `response` is the just-resolved control prompt (hitl_kind), not
        # a real answer; posting it would duplicate stale prompt text to the
        # user. Mirrors _run_streamed's own ordering for the non-resume path.
        next_state = await self._langgraph.get_thread_state(lgp_thread_id, access_token)
        next_interrupts = extract_interrupts(next_state)
        if next_interrupts:
            await self._post_pause_card(channel_id, thread_ts, next_interrupts[0])
            await self._set_status(channel_id, thread_ts, "suspended")
            return True

        reply, message = extract_answer_turn(response)
        if not reply:
            logger.warning("Dex resume (from a Slack message, no tracked form) returned no assistant message")
            reply = _GENERIC_ERROR
            message = None
        sources = extract_source_list(message)
        message_id = str(message.get("id") or "") if isinstance(message, dict) else ""
        feedback_blocks = build_feedback_blocks(message_id=message_id) if message_id else []
        # `text` is the notification / accessibility fallback and Slack parses it as mrkdwn, so
        # model text is escaped there too — the blocks are already neutralised by the converter.
        await self._post_message_blocks(
            channel_id, thread_ts, escape_mrkdwn(reply),
            blocks=[*markdown_to_slack_blocks(reply), *(_source_blocks(sources) or []), *feedback_blocks],
        )
        await self._set_status(channel_id, thread_ts, "active")
        return False

    async def _post_pause_card(
        self, channel_id: str, thread_ts: str, payload: dict[str, Any],
    ) -> None:
        """Post a chained pause's card as a plain message — the
        no-live-stream equivalent of ``_stop_stream_with_pause``, for a
        pause produced by ``_resume_paused_turn``. Mirrors
        ``SlackHitlHandler._post_interrupt``'s per-type rendering.
        """
        prompt = format_interrupt_prompt(payload)
        # Escaped for the top-level `text` fallback; the blocks are built from the raw prompt.
        fallback = escape_mrkdwn(prompt)
        form = modal_form(payload)
        if is_tool_approval(payload):
            decisions = [d for d in (payload.get("decisions") or []) if d in ("approve", "reject")]
            blocks = build_approval_blocks(
                prompt=prompt, decisions=decisions, tool_call_id=str(payload.get("tool_call_id") or ""),
            )
            await self._post_message_blocks(channel_id, thread_ts, fallback, blocks=blocks)
        elif is_ask_user_or_clarification(payload):
            blocks = build_ask_user_prompt_blocks(question=prompt, form=form)
            response = await self._post_message_blocks(channel_id, thread_ts, fallback, blocks=blocks)
            card_ts = str((response or {}).get("ts") or "")
            if card_ts and isinstance(form, dict) and (form.get("fields") or []):
                mark_form_pause(
                    self._redis, channel_id=channel_id, thread_ts=thread_ts, card_message_ts=card_ts,
                )
        else:
            await self._post_message_blocks(channel_id, thread_ts, fallback, blocks=markdown_to_slack_blocks(prompt))

    async def _post_message_blocks(
        self,
        channel_id: str,
        thread_ts: str,
        text: str,
        *,
        blocks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any] | None:
        """Post a message with Block Kit blocks, swallowing failures.

        Separate from ``_safe_reply`` (text-only, used for plain error/busy
        replies elsewhere in this class) because resuming a form-less pause
        must render through GFM-to-Slack blocks and may need the posted
        message's ``ts`` back to track a chained ask_user form pause.
        """
        try:
            return await self._slack.post_message(
                channel=channel_id, thread_ts=thread_ts or None, text=text, blocks=blocks,
            )
        except Exception as exc:
            logger.warning("Could not deliver Slack HITL reply", error=str(exc))
            return None

    async def _run_streamed(
        self,
        *,
        lgp_thread_id: str,
        channel_id: str,
        thread_ts: str,
        text: str,
        context: dict[str, Any],
        access_token: str,
        user_sub: str,
    ) -> bool:
        """Stream thinking steps live, then finalize with the answer.

        Mirrors the web UI: progress is the agent's own thinking steps, and the
        answer is read from thread state afterwards because ``postprocess``
        rewrites it after the stream emits ``final_answer``.

        Each step is its own ``task_update`` row. The previous row is flipped to
        ``complete`` as the next one starts, so exactly one row spins at a time.

        Returns whether the run paused on a HITL interrupt instead of finishing
        — same contract ``_run_turn`` already exposes to ``handle_message``.
        """
        stream_ts = await self._slack.start_stream(channel=channel_id, thread_ts=thread_ts)

        # Every exit path must stop the stream — an open stream is the streaming-era
        # equivalent of the never-cleared spinner. Including CANCELLATION: the socket
        # runner cancels runs still going at its drain timeout, and CancelledError is
        # a BaseException, so `except Exception` alone would strand the stream on
        # every rollout that catches a slow run. Hence the finally below, and
        # `stopped` so the success and error paths do not stop it twice.
        previous: tuple[str, str] | None = None
        step_count = 0
        stopped = False
        try:
            try:
                async for step in self._langgraph.stream_thinking_steps(
                    lgp_thread_id,
                    user_message=text,
                    context=context,
                    access_token=access_token,
                ):
                    if previous is not None:
                        await self._safe_task(channel_id, stream_ts, *previous, "complete")
                    step_count += 1
                    if step_count == 1:
                        # Title the plan BEFORE the first row lands. Without a plan
                        # title Slack promotes the running task to the header, so the
                        # collapsed view churns through every step instead of holding
                        # steady — the steps belong inside, only visible when expanded.
                        await self._safe_plan_title(channel_id, stream_ts, _PLAN_TITLE)
                    task_id = f"step-{step_count}"
                    await self._safe_task(channel_id, stream_ts, task_id, step, "in_progress")
                    previous = (task_id, step)

                if previous is not None:
                    await self._safe_task(channel_id, stream_ts, *previous, "complete")
                    previous = None
            except Exception as exc:
                logger.warning("Slack streamed run failed", error=str(exc))
                # Mark the in-flight step failed so the list does not end mid-spin.
                # `previous` is cleared once the loop finishes, so a failure AFTER
                # every step succeeded cannot mislabel the last one as failed.
                if previous is not None:
                    await self._safe_task(channel_id, stream_ts, *previous, "error")
                # Deliver the error INSIDE the stream and swallow the exception:
                # letting it propagate would make handle_message post a second copy
                # as a new message.
                await self._stop_stream(channel_id, stream_ts, _GENERIC_ERROR)
                stopped = True
                return False

            # Reading state sits outside the try above: the steps have all
            # completed by now, so a failure here is not a step failure and must not
            # be drawn as one. The same fetch answers two questions: whether the run
            # paused on a HITL interrupt instead of finishing, and (if not) what the
            # final answer is — both read off one terminal-checkpoint snapshot.
            try:
                state = await self._langgraph.get_thread_state(lgp_thread_id, access_token)
            except Exception as exc:
                logger.warning("Could not read the Slack answer", error=str(exc))
                await self._stop_stream(channel_id, stream_ts, _GENERIC_ERROR)
                stopped = True
                return False

            interrupts = extract_interrupts(state)
            if interrupts:
                await self._stop_stream_with_pause(channel_id, thread_ts, stream_ts, interrupts[0])
                stopped = True
                return True

            reply, sources, message_id = self._final_answer(state)

            # Outside the except above on purpose: this is how the user receives the
            # answer, so a failure here must reach handle_message and be reported
            # rather than being retried as a generic error.
            await self._stop_stream(
                channel_id, stream_ts, reply, _source_blocks(sources), message_id=message_id,
            )
            stopped = True
            logger.info("Slack streamed turn complete", steps=step_count)

            # Tell the other surfaces. Every surface announces its own turns, so a
            # conversation stays in step wherever it is being watched; the registry
            # skips handing this one back to Slack.
            self._listeners.dispatch(
                CompletedTurn(
                    thread_id=lgp_thread_id,
                    user_sub=user_sub,
                    question=text,
                    answer=reply,
                    origin=ORIGIN_SLACK,
                    sources=sources,
                )
            )
        finally:
            if not stopped:
                await self._close_abandoned_stream(channel_id, stream_ts, previous)

    async def _close_abandoned_stream(
        self,
        channel_id: str,
        stream_ts: str,
        previous: tuple[str, str] | None = None,
    ) -> None:
        """Stop a stream whose turn is being torn down, e.g. by cancellation.

        Shielded, because the cancellation that brings us here would otherwise
        cancel this cleanup too and leave the stream spinning forever. Best-effort:
        the turn is already lost, so a failed stop is only worth logging.

        ``previous`` is the step that was still running, flipped to ``error`` so the
        collapsed panel does not keep a row spinning for a turn that is over.
        """
        try:
            if previous is not None:
                await asyncio.shield(self._safe_task(channel_id, stream_ts, *previous, "error"))
            await asyncio.shield(self._stop_stream(channel_id, stream_ts, _GENERIC_ERROR))
        except Exception as exc:
            logger.warning("Could not stop abandoned Slack stream", error=str(exc))

    def _final_answer(
        self, state: dict[str, Any],
    ) -> tuple[str, list[Source] | None, str]:
        """Canonical answer for a finished run, given an already-fetched
        ``get_thread_state`` response (so a caller that also needs
        ``extract_interrupts`` on the same state does not fetch it twice).

        Returns the text, its citation sources (unrendered: the same list feeds
        both the Slack blocks below and the turn announced to other surfaces),
        and the LangGraph message id the answer came from — used to attach
        feedback buttons; '' when the answer came from the flat ``message``
        field, which carries no id. Sources come from the same AI message as
        the answer, so the two cannot disagree.
        """
        values = state.get("values") if isinstance(state, dict) else None
        reply, message = extract_answer_turn(values if isinstance(values, dict) else {})
        if not reply:
            logger.warning("Dex run returned no assistant message")
            return _GENERIC_ERROR, None, ""
        message_id = str(message.get("id") or "") if isinstance(message, dict) else ""
        return reply, extract_source_list(message), message_id

    async def _stop_stream_with_pause(
        self, channel_id: str, thread_ts: str, stream_ts: str, payload: dict[str, Any],
    ) -> None:
        """Finalize the stream with the paused interrupt's card instead of an
        answer — a Submit/Cancel card for tool_approval, the question + a
        "Fill out form" button for ask_user/clarification, plain text
        otherwise. Mirrors ``_post_pause``'s per-type rendering, but through
        ``stop_stream``'s own ``blocks`` param since the stream message
        already exists and must be finalized one way or another, and sets
        the ``suspended`` session status instead of the default ``active``.

        ``markdown_text`` is deliberately left empty here: unlike
        ``chat.postMessage``'s ``text`` (a fallback never shown alongside
        real ``blocks``), ``chat.stopStream``'s ``markdown_text`` chunk is
        itself rendered content — passing the same prompt there AND in
        ``blocks`` duplicated it in the finalized message.

        When the card actually included the "Fill out form" button (a form
        with fields), marks the thread as awaiting that form — see
        ``slack_form_lock.py`` and the two-strike check in ``handle_message``.
        """
        prompt = format_interrupt_prompt(payload)
        form = modal_form(payload)
        if is_tool_approval(payload):
            decisions = [d for d in (payload.get("decisions") or []) if d in ("approve", "reject")]
            blocks = build_approval_blocks(
                prompt=prompt, decisions=decisions, tool_call_id=str(payload.get("tool_call_id") or ""),
            )
        elif is_ask_user_or_clarification(payload):
            blocks = build_ask_user_prompt_blocks(question=prompt, form=form)
        else:
            blocks = markdown_to_slack_blocks(prompt)
        await self._slack.stop_stream(
            channel=channel_id, ts=stream_ts, session_status="suspended", blocks=blocks,
        )
        if is_ask_user_or_clarification(payload) and isinstance(form, dict) and (form.get("fields") or []):
            mark_form_pause(
                self._redis, channel_id=channel_id, thread_ts=thread_ts, card_message_ts=stream_ts,
            )

    async def _safe_task(
        self, channel_id: str, stream_ts: str, task_id: str, title: str, status: str
    ) -> None:
        """Best-effort progress row — a failed indicator must not fail the turn."""
        try:
            await self._slack.append_task(
                channel=channel_id,
                ts=stream_ts,
                task_id=task_id,
                title=title,
                status=status,
            )
        except Exception as exc:
            logger.warning("Could not append Slack task update", error=str(exc))

    async def _safe_plan_title(self, channel_id: str, stream_ts: str, title: str) -> None:
        """Best-effort — a missing header must not cost the user their answer."""
        try:
            await self._slack.set_plan_title(channel=channel_id, ts=stream_ts, title=title)
        except Exception as exc:
            logger.warning("Could not set Slack plan title", error=str(exc))

    async def _stop_stream(
        self,
        channel_id: str,
        stream_ts: str,
        markdown_text: str,
        extra_blocks: list[dict[str, Any]] | None = None,
        *,
        message_id: str = "",
    ) -> None:
        """Close the stream, delivering ``markdown_text`` rendered as
        GFM-to-Slack-mrkdwn ``blocks`` (a GFM table/list/link in the agent's
        reply must not reach Slack as literal pipes/asterisks).

        Sent only via ``blocks``, not also as the ``markdown_text`` chunk —
        unlike ``chat.postMessage``'s ``text`` (a fallback never shown
        alongside real ``blocks``), ``chat.stopStream``'s ``markdown_text``
        chunk is itself rendered content, so passing both duplicated the
        reply in the finalized message.

        ``extra_blocks`` render after the answer, which is where citations
        belong — below the answer, not interleaved with it. ``message_id``
        attaches feedback buttons after everything else when the answer
        could be matched to a specific LangGraph message id — error paths
        pass none, so a generic error reply never grows feedback buttons.

        Deliberately NOT best-effort: this is how the user receives the answer, so a
        failure must propagate to ``handle_message`` and be reported.
        """
        feedback_blocks = build_feedback_blocks(message_id=message_id) if message_id else []
        await self._slack.stop_stream(
            channel=channel_id,
            ts=stream_ts,
            session_status="active",
            blocks=[*markdown_to_slack_blocks(markdown_text), *(extra_blocks or []), *feedback_blocks],
        )

    async def _resolve_thread(
        self,
        *,
        enterprise_id: str,
        slack_user_id: str,
        channel_id: str,
        thread_ts: str,
        user_sub: str,
        access_token: str,
        first_message: str,
        channel_type: str = "",
    ) -> str:
        """Return this caller's LangGraph thread for this Slack thread.

        The mapping lookup is already scoped to ``user_sub``, so another user's
        thread in the same Slack conversation is invisible here. The extra
        ownership check guards the case where the mapping row itself is wrong.
        """
        existing = await self._repo.get_lgp_thread_id(
            enterprise_id=enterprise_id,
            slack_channel_id=channel_id,
            slack_thread_ts=thread_ts,
            user_sub=user_sub,
        )
        needs_repair = False
        if existing:
            if await self._owns_thread(existing, user_sub, access_token):
                return existing
            # Mapping pointed at a thread this caller does not own. Build a fresh
            # one and REPLACE the row — leaving it would lock the caller out.
            needs_repair = True
            logger.error(
                "Slack thread mapping failed ownership check — creating a new thread",
                lgp_thread_id=existing,
                user_sub=user_sub[:8],
            )

        # channel="slack" is what lets the web UI filter Slack threads and what
        # _assert_thread_owner checks ownership against. The slack_* keys make the
        # Postgres mapping a rebuildable index rather than a single point of failure.
        # client / traffic_type are stamped explicitly (the Agent reads them from
        # thread metadata) so they do not depend on the bound log context.
        lgp_thread = await self._langgraph.create_thread(
            access_token,
            metadata={
                "user_sub": user_sub,
                "channel": "slack",
                "client": CLIENT_SLACK,
                "traffic_type": DEFAULT_TRAFFIC,
                "title": _fallback_title(first_message),
                "title_status": "ready",
                "slack_enterprise_id": enterprise_id,
                "slack_channel_id": channel_id,
                "slack_thread_ts": thread_ts,
                "slack_user_id": slack_user_id,
            },
        )
        created_id = str(lgp_thread.get("thread_id", ""))
        if not created_id:
            raise RuntimeError("LangGraph create_thread returned no thread_id")

        if needs_repair:
            # DO UPDATE, not map_thread's DO NOTHING: the bad row already occupies
            # this key, so DO NOTHING would hand back the thread we just rejected
            # and leave the caller permanently stuck.
            await self._repo.repoint_thread(
                enterprise_id=enterprise_id,
                slack_channel_id=channel_id,
                slack_thread_ts=thread_ts,
                slack_user_id=slack_user_id,
                lgp_thread_id=created_id,
                user_sub=user_sub,
                channel_type=channel_type,
            )
            return created_id

        return await self._repo.map_thread(
            enterprise_id=enterprise_id,
            slack_channel_id=channel_id,
            slack_thread_ts=thread_ts,
            slack_user_id=slack_user_id,
            lgp_thread_id=created_id,
            user_sub=user_sub,
            channel_type=channel_type,
        )

    async def _owns_thread(self, lgp_thread_id: str, user_sub: str, access_token: str) -> bool:
        """Confirm ``metadata.user_sub`` on the LangGraph thread matches the caller.

        The Slack-channel equivalent of the router's ``_assert_thread_owner``:
        LangGraph Platform does not enforce per-user thread isolation, so any
        valid token can read any thread by id. Checking the authoritative metadata
        means a wrong row in our own Postgres mapping cannot expose one user's
        conversation to another.

        Fails CLOSED — an unreadable or unverifiable thread is not reused.
        """
        try:
            thread = await self._langgraph.get_thread(lgp_thread_id, access_token)
        except Exception as exc:
            logger.warning(
                "Could not verify Slack thread ownership — treating as unowned",
                lgp_thread_id=lgp_thread_id,
                error=str(exc),
            )
            return False

        owner_sub = str((thread.get("metadata") or {}).get("user_sub", ""))
        if not owner_sub:
            # Pre-metadata threads cannot exist on the Slack path — every thread
            # here is stamped at creation — so treat a blank owner as untrusted.
            logger.warning(
                "Slack thread has no owner metadata",
                lgp_thread_id=lgp_thread_id,
            )
            return False
        if owner_sub != user_sub:
            logger.error(
                "Slack thread ownership mismatch",
                lgp_thread_id=lgp_thread_id,
                owner_sub=owner_sub[:8],
                caller_sub=user_sub[:8],
            )
            return False
        return True

    async def _send_connect_prompt(
        self,
        *,
        enterprise_id: str,
        slack_user_id: str,
        channel_id: str,
        thread_ts: str,
        lead_text: str = "",
        button_text: str = "Connect Okta account",
    ) -> bool:
        """Offer a one-click Okta sign-in that also binds this Slack account.

        Used for both first-time linking and re-authentication: telling someone to
        sign in without giving them a way to do it leaves them stuck, since there
        is no other entry point from Slack. ``lead_text`` lets the caller supply
        the reason. Returns whether the prompt was delivered.
        """
        link_url = build_account_link_url(
            auth_store=self._auth_store,
            settings=self._settings,
            enterprise_id=enterprise_id,
            slack_user_id=slack_user_id,
            channel_id=channel_id,
            thread_ts=thread_ts,
        )
        minutes = SLACK_LINK_TTL // 60
        lead = lead_text or "Hi! I need to connect to your Okta account before I can help."
        blocks = [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f"{lead}\n\n"
                        f"I'll let you know here once you're connected. "
                        f"_This link is good for {minutes} minutes._"
                    ),
                },
            },
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": button_text},
                        "url": link_url,
                        "style": "primary",
                        "action_id": "slack_connect_okta",
                    }
                ],
            },
        ]
        try:
            await self._slack.post_message(
                channel=channel_id,
                thread_ts=thread_ts or None,
                text=lead or _UNLINKED_TEXT,
                blocks=blocks,
            )
        except Exception as exc:
            logger.warning("Could not deliver Slack connect prompt", error=str(exc))
            return False
        return True

    async def _safe_reply(self, channel_id: str, thread_ts: str, text: str) -> bool:
        """Post a message, swallowing failures — we are already on an error path.

        Returns whether it landed. A False means the user got nothing at all, which
        is the one case worth letting Slack retry.
        """
        try:
            await self._slack.post_message(
                channel=channel_id,
                thread_ts=thread_ts or None,
                text=text,
            )
        except Exception as exc:
            logger.warning("Could not deliver Slack error reply", error=str(exc))
            return False
        return True


def _build_context(user_record: dict[str, Any]) -> dict[str, Any]:
    """Per-run context for the agent. Mirrors the router's ``_build_context``."""
    user = user_record.get("user", {}) or {}
    return {
        "user_id": user.get("sub", ""),
        "ref_id": user_record.get("token_ref_id", ""),
        "user_meta": {
            "name": user.get("name", ""),
            "email": user.get("email", ""),
            "country": user.get("country", ""),
            "state": user.get("state", ""),
            "department": user.get("department", ""),
            "direct_report": user.get("direct_report", False),
            "location": user.get("location", ""),
            "manager": user.get("manager", ""),
            "worker_type": user.get("worker_type", ""),
            "employee_number": user.get("employee_number", ""),
        },
    }

def make_slack_turn_listener(
    *,
    slack_repo: SlackRepository,
    slack_client: SlackClient,
) -> Callable[[CompletedTurn], Awaitable[None]]:
    """Build the listener that mirrors a completed turn into Slack.

    Registered at startup only when the Slack surface is configured, so an absent
    registration IS the off switch — nothing downstream re-checks whether Slack is
    enabled.

    Citations are rendered here rather than upstream: ``CompletedTurn`` carries
    plain ``Source`` objects so every surface formats them its own way, and Block
    Kit is this module's concern.
    """

    async def _listener(turn: CompletedTurn) -> None:
        await mirror_web_turn(
            lgp_thread_id=turn.thread_id,
            user_sub=turn.user_sub,
            question=turn.question,
            answer=turn.answer,
            source_blocks=_source_blocks(turn.sources),
            slack_repo=slack_repo,
            slack_client=slack_client,
        )

    return _listener


async def mirror_web_turn(
    *,
    lgp_thread_id: str,
    user_sub: str,
    question: str,
    answer: str,
    source_blocks: list[dict[str, Any]] | None = None,
    slack_repo: SlackRepository,
    slack_client: SlackClient,
) -> bool:
    """Post a turn taken in the web UI into the Slack thread it belongs to.

    A Slack-initiated thread is readable in the web UI because both surfaces read
    the same LangGraph thread. Slack is not a reader, though — it only shows what
    we post there — so continuing the conversation from the web used to leave the
    Slack thread silently stale.

    ``answer`` is passed in rather than read here: the caller captures it while it
    still holds the thread lock, so a concurrent turn cannot advance the checkpoint
    between the run finishing and this echo being composed.

    Returns whether anything was posted. Never raises: this is a courtesy echo, so
    a Slack outage must not affect the web response that triggered it.
    """
    if not answer:
        return False
    try:
        location = await slack_repo.get_slack_location(lgp_thread_id=lgp_thread_id)
        if location is None:
            # Web-only thread, which is the common case — nothing to mirror.
            return False

        # Fail closed on a mismatch rather than posting into the row we found: the
        # mapping is per-user, so disagreement here means our idea of the thread's
        # owner is wrong, and guessing risks disclosing one user's turn to another.
        if str(location.get("user_sub") or "") != user_sub:
            logger.warning(
                "Slack thread mapping owner does not match the caller — not mirroring",
                thread_id=lgp_thread_id,
            )
            return False

        channel = str(location.get("slack_channel_id") or "")
        reply_to = str(location.get("slack_thread_ts") or "") or None

        # Two messages, not one: a single blob makes it near-impossible to tell
        # where the question ends and the answer begins. Posting the question first
        # gives it its own bubble, so the pair reads like the surrounding
        # conversation instead of one wall of text.
        if question:
            await slack_client.post_message(
                channel=channel,
                thread_ts=reply_to,
                # The marker keeps Slack from looking like Dex invented a question
                # the user never typed there.
                text=f"_{_WEB_TURN_MARKER}_\n{escape_mrkdwn(question)}",
            )

        # Rendered through the same GFM-to-Block-Kit converter as the streamed path, not a raw
        # `markdown` block: the converter is where model text is escaped and links are
        # restricted, so a mirrored answer gets the same protection and the same look.
        #
        # Split across messages rather than truncated: an answer losing its tail
        # silently is worse than arriving in parts. Slack's 12,000 cap applies to the
        # whole payload, not per block, so extra blocks in one message would not help
        # — each piece needs its own. Reuses the splitter the converter's own section
        # splitting uses, so both cut at the same boundaries. Sized by escaped length because
        # the `text` fallback below is escaped after the cut and escaping grows the text.
        pieces = split_markdown(answer, cost=_escaped_len)
        for index, piece in enumerate(pieces):
            blocks: list[dict[str, Any]] = markdown_to_slack_blocks(piece)
            # Citations belong under the END of the answer, so they ride on the last
            # piece only — repeating them per piece would read as separate answers.
            if source_blocks and index == len(pieces) - 1:
                blocks.extend(source_blocks)
            await slack_client.post_message(
                channel=channel,
                thread_ts=reply_to,
                # Notification and accessibility fallback for the blocks.
                text=escape_mrkdwn(piece),
                blocks=blocks,
            )
        logger.info("Mirrored a web turn into Slack", thread_id=lgp_thread_id)
        return True
    except Exception as exc:
        logger.warning("Could not mirror web turn to Slack", error=str(exc))
        return False


def _escaped_len(char: str) -> int:
    """Size one character takes once ``escape_mrkdwn`` has run (``<`` -> ``&lt;``)."""
    return len(escape_mrkdwn(char))


def _source_blocks(sources: list[Source] | None) -> list[dict[str, Any]] | None:
    """Render every citation source as Slack ``context`` blocks, or None if there are none.

    All sources are shown — the count is never capped. Slack limits a single context
    element to 3,000 characters, so the links are packed across as many elements as
    they need rather than being dropped or truncated. ``<uri|title>`` is Slack's
    mrkdwn link syntax, which is what ``context`` elements parse.

    Citations are supporting material, so ``context`` keeps them visually subordinate
    to the answer above, and a leading ``divider`` separates the two — without it a
    long citation list reads as a continuation of the answer.
    """
    if not sources:
        return None

    links = []
    for index, source in enumerate(sources, start=1):
        # Slack reads `|` as the uri/label separator and `>` as the link terminator,
        # so either one inside a title would corrupt the markup; the rest of the title is
        # escaped so retrieved text cannot smuggle in a mention or broadcast.
        title = escape_mrkdwn((source.title or source.uri).replace("|", "-"))
        # A source URI comes from retrieved content, so a non-http(s) one is shown as
        # text rather than as a clickable link, and an untrusted host is shown beside the title.
        links.append(f"{index}. {safe_slack_url(source.uri, title) or title}")

    # Pack into elements under Slack's per-element ceiling. A single link longer than
    # the ceiling still gets its own element — better an over-long element Slack may
    # reject than silently losing the citation.
    elements: list[dict[str, Any]] = []
    current = "*Sources:* "
    for link in links:
        candidate = f"{current}{link}  "
        if len(candidate) > _SOURCE_ELEMENT_LIMIT and current.strip() not in ("", "*Sources:*"):
            elements.append({"type": "mrkdwn", "text": current.rstrip()})
            current = f"{link}  "
        else:
            current = candidate
    if current.strip():
        elements.append({"type": "mrkdwn", "text": current.rstrip()})

    # Slack allows up to 10 elements per context block, so spill into further blocks.
    return [
        {"type": "divider"},
        *(
            {"type": "context", "elements": elements[start : start + _CONTEXT_ELEMENTS_MAX]}
            for start in range(0, len(elements), _CONTEXT_ELEMENTS_MAX)
        ),
    ]


def _fallback_title(prompt: str, max_words: int = 6, max_chars: int = 48) -> str:
    """Derive a thread title from the first message."""
    words = prompt.split()
    title = " ".join(words[:max_words]) if words else "New conversation"
    return title[:max_chars] if len(title) > max_chars else title

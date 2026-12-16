"""Turns a Slack feedback button click / modal submit into a FeedbackRepository row.

Sibling to SlackAgentRunner, not folded into it: feedback never touches a
LangGraph run and never takes HitlThreadLock — two concurrent feedback
submissions on the same message are not a race that corrupts graph state.
Shares the "look up user_sub -> lgp_thread_id -> fetch LangGraph thread
state" plumbing from feedback_service.py with the web router's
submit_feedback, so Slack and web stay in lockstep on how
skills_used/source_docs/run_id get attached to a feedback row.

Data classification: Okta Restricted — carries employee identity and
conversation content (question/answer text).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from observability import bind_context, get_logger

from app.services.feedback_service import log_user_feedback, lookup_feedback_context
from app.services.session import hydrate_agent_auth
from app.services.slack_agent import _source_blocks
from app.services.slack_feedback_render import (
    build_feedback_modal_view,
    build_feedback_result_blocks,
    decode_feedback_private_metadata,
    encode_feedback_private_metadata,
    extract_feedback_modal_values,
)

if TYPE_CHECKING:
    import redis as _redis

    from app.api.v1.schemas import Source
    from app.core.config import Settings
    from app.services.auth_store import AuthStore
    from app.services.feedback_repository import FeedbackRepository
    from app.services.langgraph_client import LangGraphClient
    from app.services.okta_agent_delegation import OktaAgentDelegation
    from app.services.slack_client import SlackClient
    from app.services.slack_repository import SlackRepository

logger = get_logger(__name__)

_NOT_AUTHORIZED_TEXT = "You don't have an active request in this thread."


class SlackFeedbackHandler:
    """Handles thumbs up/down clicks and the thumbs-down modal submission."""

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
        feedback_repo: FeedbackRepository | None,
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
        self._feedback_repo = feedback_repo

    async def handle_thumbs_up(
        self,
        *,
        enterprise_id: str,
        channel_id: str,
        thread_ts: str,
        message_ts: str,
        clicking_slack_user_id: str,
        message_id: str,
    ) -> None:
        """Immediate helpful=true insert. Never raises."""
        await self._submit(
            enterprise_id=enterprise_id,
            channel_id=channel_id,
            thread_ts=thread_ts,
            message_ts=message_ts,
            clicking_slack_user_id=clicking_slack_user_id,
            message_id=message_id,
            helpful=True,
            reasons=[],
            comment=None,
        )

    async def handle_open_feedback_modal(
        self,
        *,
        enterprise_id: str,
        channel_id: str,
        thread_ts: str,
        message_ts: str,
        clicking_slack_user_id: str,
        message_id: str,
        trigger_id: str,
    ) -> None:
        """Thumbs-down click — open the reasons/comment modal. Never raises.

        No ownership/thread-state check before opening — opening the modal
        costs nothing and doesn't need to know a thread even still exists;
        ownership is enforced at submission time instead, where the actual
        DB write happens. ``enterprise_id``/``clicking_slack_user_id`` are
        accepted for call-site symmetry with ``handle_thumbs_up`` and are
        only used here for logging.
        """
        logger.debug(
            "Opening Slack feedback modal",
            enterprise_id=enterprise_id,
            slack_user=clicking_slack_user_id[:12],
        )
        try:
            private_metadata = encode_feedback_private_metadata(
                channel_id=channel_id,
                thread_ts=thread_ts,
                message_ts=message_ts,
                message_id=message_id,
            )
            view = build_feedback_modal_view(private_metadata=private_metadata)
            await self._slack.open_view(trigger_id=trigger_id, view=view)
        except Exception as exc:
            logger.error("Slack open-feedback-modal failed", error=str(exc))

    async def handle_feedback_modal_submission(
        self, *, enterprise_id: str, view: dict[str, Any], clicking_slack_user_id: str,
    ) -> None:
        """Thumbs-down modal submit — insert helpful=false with reasons/comment."""
        metadata = decode_feedback_private_metadata(view)
        if metadata is None:
            logger.warning("Slack feedback view_submission missing/malformed private_metadata")
            return
        reasons, comment = extract_feedback_modal_values(view)
        await self._submit(
            enterprise_id=enterprise_id,
            channel_id=metadata["channel_id"],
            thread_ts=metadata["thread_ts"],
            message_ts=metadata["message_ts"],
            clicking_slack_user_id=clicking_slack_user_id,
            message_id=metadata["message_id"],
            helpful=False,
            reasons=reasons,
            comment=comment or None,
        )

    async def _submit(
        self,
        *,
        enterprise_id: str,
        channel_id: str,
        thread_ts: str,
        message_ts: str,
        clicking_slack_user_id: str,
        message_id: str,
        helpful: bool,
        reasons: list[str],
        comment: str | None,
    ) -> None:
        """Shared insert path for both thumbs-up and the down-modal submit. Never raises."""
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

            bind_context(thread_id=lgp_thread_id)

            user_record = await self._auth_store.users.get(user_sub)
            if not user_record:
                # Credential aged out — feedback on an old thread from a user who
                # since re-linked. Fail soft: silently skip rather than resurfacing
                # a confusing "reconnect" prompt for a thumbs click. No answer text
                # is available here (no access_token to re-fetch thread state), so
                # the message is left as-is rather than risking a chat.update that
                # blanks the visible answer.
                logger.info(
                    "Slack feedback: user record gone, skipping persist", user_sub=user_sub[:8],
                )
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

            context = await lookup_feedback_context(
                langgraph=self._langgraph,
                thread_id=lgp_thread_id,
                message_id=message_id,
                access_token=access_token,
            )

            if self._feedback_repo is not None:
                await self._feedback_repo.insert(
                    thread_id=lgp_thread_id,
                    message_id=message_id,
                    user_id=user_sub,
                    user_email=(user_record.get("user", {}) or {}).get("email"),
                    helpful=helpful,
                    reasons=reasons,
                    comment=comment,
                    question=context.question,
                    answer=context.answer,
                    agent_name="okta-one",
                    skills_used=context.skill_names,
                    source_docs=context.source_docs,
                    run_id=context.run_id,
                    channel="slack",
                )

            log_user_feedback(
                thread_id=lgp_thread_id,
                message_id=message_id,
                user_id=user_sub,
                helpful=helpful,
                reasons=reasons,
                comment=comment,
                question=context.question,
                answer=context.answer,
                skills_used=context.skills_used,
                source_docs=context.source_docs,
                run_id=context.run_id,
                channel="slack",
            )

            await self._update_message_confirmation(
                channel_id,
                message_ts,
                answer_text=context.answer,
                sources=context.sources,
                message_id=message_id,
                helpful=helpful,
            )
        except Exception as exc:
            logger.error("Slack feedback submission failed", error=str(exc))

    async def _update_message_confirmation(
        self,
        channel_id: str,
        message_ts: str,
        *,
        answer_text: str,
        sources: list[Source] | None,
        message_id: str,
        helpful: bool,
    ) -> None:
        """Best-effort — re-render with the matching button marked selected.

        chat.update replaces the whole message body, so the answer text is
        re-rendered alongside the still-live buttons rather than dropped —
        see build_feedback_result_blocks. Citations ride along the same way
        the original post attaches them (_source_blocks), or they would
        silently vanish the moment a feedback button is clicked.
        """
        if not message_ts or not answer_text:
            return
        try:
            blocks = build_feedback_result_blocks(
                answer_text=answer_text,
                message_id=message_id,
                helpful=helpful,
                extra_blocks=_source_blocks(sources),
            )
            await self._slack.update_message(
                channel=channel_id, ts=message_ts, text="Thanks for your feedback!", blocks=blocks,
            )
        except Exception as exc:
            logger.warning("Could not update Slack message with feedback confirmation", error=str(exc))

    async def _safe_reply(self, channel_id: str, thread_ts: str, text: str) -> None:
        try:
            await self._slack.post_message(channel=channel_id, thread_ts=thread_ts or None, text=text)
        except Exception as exc:
            logger.warning("Could not deliver Slack feedback reply", error=str(exc))

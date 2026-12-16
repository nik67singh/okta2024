"""Slack Web API client.

Built on httpx rather than slack_sdk's AsyncWebClient to match the other
outbound callers here (LangGraphClient, OktaAuth, OktaAgentDelegation).
Streaming (``chat.*Stream``) and ``agents.sessions.*`` land in a later increment.

Data classification: Okta Restricted — holds the bot token; message bodies may
carry employee personal information.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import httpx
from observability import get_logger

if TYPE_CHECKING:
    from collections.abc import Callable

    from app.core.config import Settings

logger = get_logger(__name__)

SLACK_API_BASE = "https://slack.com/api"

_DEFAULT_TIMEOUT = httpx.Timeout(10.0, connect=5.0)

# Slack's cap on a single text field of one call. A longer answer is split into several
# messages / sections rather than being cut short.
SLACK_MARKDOWN_CHUNK_LIMIT = 12000


def split_markdown(
    text: str,
    limit: int = SLACK_MARKDOWN_CHUNK_LIMIT,
    *,
    cost: Callable[[str], int] | None = None,
) -> list[str]:
    """Split ``text`` into pieces that each fit Slack's per-field limit.

    Cuts at the last newline inside the window so a list or code fence is less
    likely to be broken mid-line, keeping that newline with the piece it ends so
    concatenating the pieces reproduces the input exactly. Falls back to a hard
    cut when a single line is longer than the limit on its own.

    ``limit`` is measured in ``cost`` units: ``cost(ch)`` is the size one character takes in
    the text actually sent, defaulting to 1. Pass the escaped length when the pieces are
    escaped afterwards (``<`` becomes ``&lt;``), so the sent text, not the raw piece, fits.
    Pieces stay raw. A character that costs more than ``limit`` still gets a piece of its own
    rather than looping forever.
    """
    if cost is None and len(text) <= limit:
        return [text] if text else []

    def window_end(remaining: str) -> int:
        """Index where the window of ``limit`` cost units ends (at least one character)."""
        if cost is None:
            return limit
        used = 0
        for i, ch in enumerate(remaining):
            used += cost(ch)
            if used > limit:
                return max(i, 1)
        return len(remaining)

    chunks: list[str] = []
    remaining = text
    while remaining:
        end = window_end(remaining)
        if end >= len(remaining):
            chunks.append(remaining)
            break
        cut = remaining[:end].rfind("\n")
        if cut <= 0:
            cut = end
        else:
            cut += 1
        chunks.append(remaining[:cut])
        remaining = remaining[cut:]
    return chunks


class SlackApiError(Exception):
    """A Slack Web API call failed.

    ``error`` carries Slack's error code (e.g. ``invalid_auth``), since Slack
    signals application-level failures with HTTP 200 + ``ok: false``.
    """

    def __init__(self, method: str, error: str) -> None:
        super().__init__(f"Slack {method} failed: {error}")
        self.method = method
        self.error = error


class SlackClient:
    """Thin async wrapper over the Slack Web API methods we use."""

    def __init__(self, settings: Settings) -> None:
        self._token = settings.slack_bot_token

    def _headers(self, *, form: bool = False) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self._token}"}
        if not form:
            headers["Content-Type"] = "application/json; charset=utf-8"
        # httpx sets application/x-www-form-urlencoded itself for `data=`.
        return headers

    async def _post(
        self, method: str, payload: dict[str, Any], *, form: bool = False
    ) -> dict[str, Any]:
        """POST a Slack Web API method. Raises ``SlackApiError`` on any failure.

        ``form`` sends the payload url-encoded instead of as JSON. Slack's older
        methods accept ONLY form encoding and ignore a JSON body outright — they
        then report the resulting absence of parameters as a data error rather
        than a malformed request, e.g. ``users.info`` answering ``user_not_found``
        for a user that exists. See ``get_user_tz_offset``.

        A form payload must be FLAT. url-encoding corrupts nested values
        silently rather than raising: httpx ``str()``s a dict into Python repr
        (single-quoted, so not valid JSON) and flattens a list into repeated
        values, dropping the wrapper. Either way Slack reports a puzzling
        data-level error far from the cause, so this rejects such a payload here
        instead — Block Kit belongs on the JSON path.
        """
        if form:
            nested = sorted(
                key for key, value in payload.items() if not isinstance(value, str | int | float | bool)
            )
            if nested:
                raise SlackApiError(method, f"form_payload_not_flat: {', '.join(nested)}")
        url = f"{SLACK_API_BASE}/{method}"
        body_kwargs: dict[str, Any] = {"data": payload} if form else {"json": payload}
        try:
            async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT) as client:
                resp = await client.post(url, headers=self._headers(form=form), **body_kwargs)
        except httpx.RequestError as exc:
            logger.warning("Slack API network error", slack_method=method, error=str(exc))
            raise SlackApiError(method, f"network_error: {exc}") from exc

        # Non-2xx is unusual but happens for rate limits (429) and gateway errors.
        if resp.status_code != 200:
            logger.warning(
                "Slack API returned non-200",
                slack_method=method,
                status=resp.status_code,
            )
            raise SlackApiError(method, f"http_{resp.status_code}")

        try:
            body: dict[str, Any] = resp.json()
        except ValueError as exc:
            raise SlackApiError(method, "invalid_json") from exc

        if not body.get("ok"):
            error = str(body.get("error", "unknown_error"))
            logger.warning("Slack API returned ok=false", slack_method=method, slack_error=error)
            raise SlackApiError(method, error)

        return body

    async def post_message(
        self,
        *,
        channel: str,
        text: str,
        thread_ts: str | None = None,
        blocks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Post via ``chat.postMessage``.

        ``text`` is sent even with ``blocks`` — Slack uses it for notification
        and accessibility fallbacks.
        """
        payload: dict[str, Any] = {"channel": channel, "text": text}
        if thread_ts:
            payload["thread_ts"] = thread_ts
        if blocks:
            payload["blocks"] = blocks
        return await self._post("chat.postMessage", payload)

    async def update_message(
        self,
        *,
        channel: str,
        ts: str,
        text: str,
        blocks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Replace a message's content via ``chat.update``.

        Used to remove a HITL card's buttons in place once a decision lands —
        Slack does not auto-disable buttons after one click, so editing the
        message is the primary double-click defense.
        """
        payload: dict[str, Any] = {"channel": channel, "ts": ts, "text": text}
        if blocks is not None:
            payload["blocks"] = blocks
        return await self._post("chat.update", payload)

    async def post_ephemeral(
        self,
        *,
        channel: str,
        user: str,
        text: str,
        thread_ts: str | None = None,
    ) -> dict[str, Any]:
        """Post via ``chat.postEphemeral`` — visible only to ``user``, not
        persisted as a normal message. Used for a fast redirect (e.g. a
        typed reply during an active form-modal pause) that shouldn't
        clutter the thread for anyone else.
        """
        payload: dict[str, Any] = {"channel": channel, "user": user, "text": text}
        if thread_ts:
            payload["thread_ts"] = thread_ts
        return await self._post("chat.postEphemeral", payload)

    async def set_session_status(
        self,
        *,
        channel: str,
        thread_ts: str,
        status: str,
        initiator_user_id: str = "",
    ) -> dict[str, Any]:
        """Set agent session status via ``agents.sessions.setStatus``.

        ``processing`` shows Slack's loading UI, ``active`` clears it,
        ``suspended`` marks "blocked on the user". Unlike the legacy
        ``assistant.threads.setStatus`` this does NOT auto-clear on reply — the
        caller must set ``active`` or the spinner persists.

        ``initiator_user_id`` is honoured only when the session is created, and
        matters when the thread root is OURS rather than the user's — an App Home
        chicklet click, where Dex posts the question. Slack otherwise derives the
        initiator from the root message's author, which would be the bot.
        """
        payload: dict[str, Any] = {"channel_id": channel, "status": status}
        if thread_ts:
            payload["thread_ts"] = thread_ts
        if initiator_user_id:
            payload["initiator_user_id"] = initiator_user_id
        return await self._post("agents.sessions.setStatus", payload)

    async def open_dm(self, *, user_id: str) -> str:
        """Return the DM channel id for ``user_id`` via ``conversations.open``.

        Idempotent — Slack resumes the existing DM rather than creating a second
        one, so this is safe to call on every App Home click. Requires the
        ``im:write`` bot scope.
        """
        body = await self._post("conversations.open", {"users": user_id})
        channel = body.get("channel") or {}
        channel_id = str(channel.get("id", ""))
        if not channel_id:
            raise SlackApiError("conversations.open", "missing_channel_id")
        return channel_id

    async def publish_home_view(
        self,
        *,
        user_id: str,
        view: dict[str, Any],
        view_hash: str = "",
    ) -> dict[str, Any]:
        """Publish this user's App Home tab via ``views.publish``.

        Creates or replaces — there is no partial update, so callers rebuild the
        whole view each time. Needs no scope beyond a bot token, but fails
        ``not_enabled`` unless the Home tab is switched on in app settings.

        ``view_hash`` is the optimistic-concurrency guard: passing the hash from a
        view we just read makes Slack reject the write with ``hash_conflict``
        rather than clobbering a newer one.
        """
        payload: dict[str, Any] = {"user_id": user_id, "view": view}
        if view_hash:
            payload["hash"] = view_hash
        return await self._post("views.publish", payload)

    async def start_stream(
        self,
        *,
        channel: str,
        thread_ts: str,
        task_display_mode: str = "plan",
    ) -> str:
        """Open a streaming message via ``chat.startStream``; returns its ``ts``.

        ``thread_ts`` is required in a DM — omitting it returns
        ``invalid_thread_ts`` outside whole-channel-session contexts.

        ``task_display_mode`` picks how task rows render: ``plan`` groups them under
        one expandable header (what we want — a long run stays scannable), while
        ``timeline`` scatters each as its own card interleaved with the text.

        Every later call in the turn must reference the returned ``ts`` AND stay in
        ``chunks`` mode; mixing in top-level ``markdown_text`` fails the stream with
        ``streaming_mode_mismatch``.
        """
        payload: dict[str, Any] = {
            "channel": channel,
            "thread_ts": thread_ts,
            "task_display_mode": task_display_mode,
        }
        body = await self._post("chat.startStream", payload)
        return str(body.get("ts", ""))

    async def append_task(
        self,
        *,
        channel: str,
        ts: str,
        task_id: str,
        title: str,
        status: str,
    ) -> dict[str, Any]:
        """Append or update one progress row via a ``task_update`` chunk.

        Re-sending an existing ``task_id`` updates that row in place rather than
        adding another — verified against Slack — which is how a step flips from
        spinner to checkmark.

        ``status`` is one of pending / in_progress / complete / error.
        """
        return await self._post(
            "chat.appendStream",
            {
                "channel": channel,
                "ts": ts,
                "chunks": [
                    {
                        "type": "task_update",
                        "id": task_id,
                        # Slack caps task titles at 256 characters.
                        "title": title[:256],
                        "status": status,
                    }
                ],
            },
        )

    async def set_plan_title(
        self,
        *,
        channel: str,
        ts: str,
        title: str,
    ) -> dict[str, Any]:
        """Set the plan block's header via a ``plan_update`` chunk.

        Only meaningful with ``task_display_mode="plan"`` — that header is what the
        task rows collapse under.
        """
        return await self._post(
            "chat.appendStream",
            {
                "channel": channel,
                "ts": ts,
                # Slack caps plan_update titles at 256 characters.
                "chunks": [{"type": "plan_update", "title": title[:256]}],
            },
        )

    async def stop_stream(
        self,
        *,
        channel: str,
        ts: str,
        session_status: str = "active",
        blocks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Finalize a stream via ``chat.stopStream``.

        The answer is delivered as ``blocks`` — rendered, escaped Block Kit from
        ``markdown_to_slack_blocks`` — and never as a ``markdown_text`` chunk. Sending both
        duplicated the reply, and the chunk would bypass the escaping and link policy the
        converter applies.

        ``session_status`` doubles as the ``agents.sessions.setStatus`` call, so no
        separate clear is needed.
        """
        payload: dict[str, Any] = {
            "channel": channel,
            "ts": ts,
            "session_status": session_status,
        }
        if blocks:
            payload["blocks"] = blocks
        return await self._post("chat.stopStream", payload)

    async def auth_test(self) -> dict[str, Any]:
        """Verify the bot token. Called at startup so a bad token fails visibly."""
        return await self._post("auth.test", {})

    async def get_user_tz_offset(self, *, user_id: str) -> int | None:
        """This user's UTC offset in seconds via ``users.info``, or None.

        Needed because App Home renders server-side in UTC, so a time-of-day
        greeting would otherwise use the server's clock rather than the viewer's.
        Requires the ``users:read`` scope; Tier 4 (100+/min).

        Sent FORM-encoded, not JSON: this method ignores a JSON body and then
        reports the missing ``user`` param as ``user_not_found``, which reads as
        "no such user" rather than "wrong encoding". Verified against live Slack —
        the same token and id succeed form-encoded and fail as JSON.

        Returns None rather than raising — a greeting is not worth failing a
        publish over, and the caller drops the time of day when it is unknown.
        """
        try:
            body = await self._post("users.info", {"user": user_id}, form=True)
        except SlackApiError as exc:
            logger.info("Could not read the Slack user timezone", slack_error=exc.error)
            return None
        offset = (body.get("user") or {}).get("tz_offset")
        return offset if isinstance(offset, int) else None

    async def get_user_email(self, *, user_id: str) -> str | None:
        """This user's profile email via ``users.info``, or None.

        Requires ``users:read.email`` in addition to ``users:read``; without it
        Slack omits the field rather than erroring. Form-encoded for the same
        reason as ``get_user_tz_offset``.

        None on any failure — the account-link check treats a missing email as
        a mismatch, so failing closed here is the safe default.
        """
        try:
            body = await self._post("users.info", {"user": user_id}, form=True)
        except SlackApiError as exc:
            logger.warning("Could not read the Slack user email", slack_error=exc.error)
            return None
        email = ((body.get("user") or {}).get("profile") or {}).get("email")
        return email if isinstance(email, str) and email else None

    async def open_view(self, *, trigger_id: str, view: dict[str, Any]) -> dict[str, Any]:
        """Open a modal via ``views.open``.

        ``trigger_id`` comes from the button click that requested the modal
        and expires ~3s after Slack issues it — call this synchronously in
        that click's handler, not after any other await that could burn the
        window.
        """
        return await self._post("views.open", {"trigger_id": trigger_id, "view": view})

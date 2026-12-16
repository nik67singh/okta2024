"""Minimal A2A client: discover a remote agent's card and send it a message."""

import asyncio
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256

import httpx
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.client.errors import A2AClientTimeoutError
from a2a.helpers import get_message_text, get_stream_response_text, new_text_message
from a2a.types import AgentCard, CancelTaskRequest, Role, SendMessageConfiguration, SendMessageRequest, TaskState
from langsmith import traceable
from observability import get_logger
from agent_core.services.tools.tool_auth import ToolAuthResolver
from agent_core.utils.cache import LRUCache
from agent_core.utils.ssrf_guard import assert_safe_url

logger = get_logger(__name__)


@dataclass(frozen=True)
class A2ACompleted:
    content: str
    context_id: str | None = None


@dataclass(frozen=True)
class A2AInterrupted:
    question: str
    task_id: str
    context_id: str | None
    state: str = "input_required"


class A2AClient:
    def __init__(self, auth_resolver: ToolAuthResolver | None = None):
        self._auth_resolver = auth_resolver or ToolAuthResolver()
        self._card_cache = LRUCache(max_size=128, ttl=900)

    async def _headers(self, skill_config: dict, auth: dict, user_context: dict | None) -> dict[str, str]:
        """Resolve HTTP headers for one of the skill's auth blocks."""
        headers, connector_credential = await self._auth_resolver.get_headers(
            tool_server_url=skill_config["agent_card_url"],
            auth_method=auth["method"],
            user_context=user_context,
            ref_id_name=auth.get("ref_id_name") or "",
            aws_secret_name=skill_config.get("aws_secret_name"),
        )
        # A2A carries the connector credential as standard Bearer auth.
        if connector_credential:
            headers["Authorization"] = f"Bearer {connector_credential}"
        return headers

    async def get_agent_card(self, skill_config: dict, user_context: dict | None) -> AgentCard:
        card_url = skill_config["agent_card_url"]
        auth = skill_config["agent_card_auth"]
        context = user_context or {}
        access_token = context.get("access_token")
        cache_scope = (context.get("user_id"), context.get("thread_id"), context.get("skill_id"))
        cacheable = (
            all(isinstance(value, str) and value for value in cache_scope)
            and isinstance(access_token, str)
            and bool(access_token)
            and auth["method"] in {"none", "m2m_auth0", "api_key", "okta_bearer", "okta_workload"}
        )
        request_auth = skill_config.get("request_auth") or {}
        cache_key = (
            *cache_scope,
            context.get("agent_name"),
            card_url,
            auth["method"],
            auth.get("ref_id_name"),
            request_auth.get("method"),
            request_auth.get("ref_id_name"),
            skill_config.get("aws_secret_name"),
            context.get("ref_id"),
            sha256(access_token.encode()).hexdigest() if cacheable else None,
        )
        async with asyncio.timeout(60):
            cached = self._card_cache.get(cache_key) if cacheable else None
            if cached is not None:
                # Every interface URL on a cached card passed assert_safe_url before caching.
                return deepcopy(cached)
            await assert_safe_url(card_url)
            headers = await self._headers(skill_config, auth, user_context)
            async with httpx.AsyncClient(headers=headers) as http:
                card = await A2ACardResolver(http, card_url).get_agent_card()
            origin = httpx.URL(card_url)
            for interface in card.supported_interfaces:
                url = httpx.URL(interface.url)
                if (url.scheme, url.host, url.port) != (origin.scheme, origin.host, origin.port):
                    raise ValueError("The agent card points to an origin other than the configured one.")
                await assert_safe_url(interface.url)
        if cacheable:
            self._card_cache.set(cache_key, deepcopy(card))
        return card

    @traceable(
        name="A2A send_message",
        run_type="chain",
        process_inputs=lambda inputs: {
            "messages": [{"role": "user", "content": inputs["text"]}],
            "task_id": inputs.get("task_id"),
            "context_id": inputs.get("context_id"),
        },
        process_outputs=lambda outcome: {
            "messages": [{
                "role": "assistant",
                "content": outcome.question if isinstance(outcome, A2AInterrupted) else outcome.content,
            }],
            "state": outcome.state if isinstance(outcome, A2AInterrupted) else "completed",
            "task_id": outcome.task_id if isinstance(outcome, A2AInterrupted) else None,
            "context_id": outcome.context_id,
        } if outcome is not None else {},
        metadata={"ls_agent_type": "subagent", "ls_message_format": "completions"},
    )
    async def send_message(
        self,
        text: str,
        skill_config: dict,
        user_context: dict | None,
        task_id: str | None = None,
        context_id: str | None = None,
        *,
        cancel: bool = False,
    ) -> A2ACompleted | A2AInterrupted | None:
        timeout = 5 if cancel else 60
        client = None
        async with httpx.AsyncClient(timeout=timeout) as http:
            try:
                async with asyncio.timeout(timeout):
                    card = await self.get_agent_card(skill_config, user_context)
                    headers = await self._headers(skill_config, skill_config["request_auth"], user_context)
                    http.headers.update(headers)
                    client = await create_client(
                        card,
                        ClientConfig(
                            streaming=False,
                            polling=False,
                            httpx_client=http,
                            supported_protocol_bindings=["JSONRPC", "HTTP+JSON"],
                        ),
                    )
                    if cancel:
                        if not task_id:
                            raise ValueError("A remote task ID is required to cancel.")
                        await client.cancel_task(CancelTaskRequest(id=task_id))
                        return None
                    request = SendMessageRequest(
                        message=new_text_message(
                            text,
                            media_type="text/plain",
                            role=Role.ROLE_USER,
                            task_id=task_id,
                            context_id=context_id,
                        ),
                        configuration=SendMessageConfiguration(return_immediately=False),
                    )
                    # Non-streaming: the SDK yields exactly one response (a Message or a Task).
                    response = await anext(client.send_message(request))
            except (TimeoutError, httpx.TimeoutException, A2AClientTimeoutError):
                if client is not None and task_id and not cancel:
                    try:
                        async with asyncio.timeout(5):
                            await client.cancel_task(CancelTaskRequest(id=task_id))
                    except Exception:
                        logger.warning("A2A timeout cancellation failed", event_type="a2a_cancel_failed")
                raise
            finally:
                if client is not None:
                    await client.close()

        if response.HasField("task"):
            task = response.task
            if task_id and (
                task.id != task_id or (context_id and task.context_id != context_id)
            ):
                raise ValueError("The remote agent returned a different task or context.")
            context_id = task.context_id or context_id
            if task.status.state in {
                TaskState.TASK_STATE_INPUT_REQUIRED,
                TaskState.TASK_STATE_AUTH_REQUIRED,
            }:
                question = get_message_text(task.status.message)
                if not question.strip() or not task.id:
                    raise ValueError("The remote task has no question or task ID.")
                return A2AInterrupted(
                    question=question,
                    task_id=task.id,
                    context_id=context_id,
                    state="input_required"
                    if task.status.state == TaskState.TASK_STATE_INPUT_REQUIRED
                    else "auth_required",
                )
            if task.status.state != TaskState.TASK_STATE_COMPLETED:
                raise ValueError(f"Remote task state: {TaskState.Name(task.status.state)}")
            answer = get_stream_response_text(response) or get_message_text(task.status.message)
        elif response.HasField("message"):
            context_id = response.message.context_id or context_id
            answer = get_stream_response_text(response)
        else:
            raise ValueError("The remote agent returned neither a message nor a task.")
        if not answer.strip():
            raise ValueError("The remote agent returned an empty answer.")
        return A2ACompleted(content=answer, context_id=context_id)

from functools import lru_cache
from typing import AsyncIterator

from langchain_core.messages import BaseMessage
from langgraph_sdk import get_client

from okta.tdi.external.common.agent.state import ChatInputState
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.metrics import GaugeMetrics, gauge
from okta.tdi.external.common.utils import logger, safe_len

log = logger(__name__)

# httpx.DEFAULT_LIMITS.max_connections = 100 (httpx/_config.py).
# get_client() passes no limits argument, so this is the effective pool ceiling.
# When active connections reach this, new requests block for pool_timeout (5s) then raise PoolTimeout.
HTTPX_MAX_CONNECTIONS = 100
READYZ_THRESHOLD = int(HTTPX_MAX_CONNECTIONS * 0.8)  # pod pulled from rotation at this active call count

@lru_cache(maxsize=1)
def agent_client():
    """
    The agent client and its underlying HTTP client session are cached for the lifetime of the process,
    do not use it in 'with' blocks as it will lead to a closing of the underlying HTTP session.
    """
    return get_client(
        url=Env.current().agent_server_url,
        api_key=Env.current().agent_api_key
    )


async def attach_thread(graph_id: str, thread_id: str | None) -> str:
    res = await agent_client().threads.create(
        graph_id=graph_id,
        thread_id=thread_id,
        if_exists="do_nothing",
        ttl={"strategy": "keep_latest", "ttl": 24 * 60 * 90},  # ttl is in minutes, ~ 90 days
    )
    return res["thread_id"]


@gauge(GaugeMetrics.active_backend_calls)
async def wait_chat(graph_id: str, session_id: str | None, message: BaseMessage, metadata: dict | None = None) -> dict:
    attached_thread_id = session_id if session_id is not None else await attach_thread(graph_id, None)
    input_state = create_input_state(message=message, session_id=attached_thread_id, metadata=metadata)
    input_state.stream_enabled = False
    return await agent_client().runs.wait(
        thread_id=attached_thread_id,
        assistant_id=graph_id,
        input=input_state
    )


@gauge(GaugeMetrics.active_backend_calls)
async def stream_chat(graph_id: str, session_id: str | None, message: BaseMessage, metadata: dict | None = None) -> AsyncIterator[dict]:
    attached_thread_id = session_id if session_id is not None else await attach_thread(graph_id, None)
    input_state = create_input_state(message=message, session_id=attached_thread_id, metadata=metadata)
    input_state.stream_enabled = True
    async for event in agent_client().runs.stream(thread_id=attached_thread_id,
                                                  assistant_id=graph_id,
                                                  input=input_state,
                                                  stream_mode="custom",
                                                  stream_subgraphs=True,
                                                  version="v2"):
        if safe_len(event.get("data")) > 0:
            yield event["data"]



@gauge(GaugeMetrics.active_backend_calls)
async def chat_state(session_id: str) -> dict:
    return await agent_client().threads.get_state(thread_id=session_id)


def create_input_state(message: BaseMessage, session_id: str | None = None, metadata: dict | None = None) -> ChatInputState:
    res = ChatInputState(input_message=message, session_id=session_id)
    if metadata is not None:
        if "is_authenticated" in metadata:
            res.is_authenticated = metadata["is_authenticated"]
        if "identity_ref_id" in metadata:
            res.identity_ref_id = metadata["identity_ref_id"]
        if "verbose" in metadata:
            res.verbose = metadata["verbose"]
    return res

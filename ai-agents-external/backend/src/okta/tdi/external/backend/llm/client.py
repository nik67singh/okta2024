import time
from functools import lru_cache
from typing import AsyncIterator, Iterator, Callable

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.rate_limiters import BaseRateLimiter
from langgraph.config import get_stream_writer

from okta.tdi.external.backend.data.guard import pii_guarded_stream
from okta.tdi.external.common.agent.state import ChatOutputState, ChatAgentState, MessageMetadata
from okta.tdi.external.common.aws.bedrock import bedrock, bedrock_runtime
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.quota.rate_limiter import llm_rate_limiter
from okta.tdi.external.common.utils import check_true, filter_none, safe_len, logger

log = logger(__name__)


class NoopChatClient:

    async def ainvoke(self, **kwargs) -> AIMessage:
        return AIMessage(content=f"I'm a noop client got invoked at {time.time()}.")

    async def astream(self, **kwargs) -> AsyncIterator[AIMessageChunk]:
        yield AIMessageChunk(content="I'm a noop client ")
        yield AIMessageChunk(content="got stream invoked ")
        yield AIMessageChunk(content=f"at {time.time()}", chunk_position="last")


class LanggraphRateLimiterAdapter(BaseRateLimiter):

    def __init__(self):
        # there should be a running loop already
        self.__count_to_log = 0
        self.__delegate = None

    def acquire(self, *, blocking: bool = True) -> bool:
        raise Exception("Should not be here")  # all llm calls should be made from async context

    async def aacquire(self, *, blocking: bool = True) -> bool:
        if Env.current().llm_rate_enabled == "false":
            return True
        if self.__delegate is None:
            self.__delegate = await llm_rate_limiter()
        self.__count_to_log = (self.__count_to_log + 1) % 10
        if self.__count_to_log == 0:
            await self.__delegate.log_stat()
        if not blocking:
            return await self.__delegate.is_allowed()
        res = await self.__delegate.until_allowed(timeout=600)
        check_true(res, "Timed out while waiting for rate limiter")
        return res


def llm_client(model: str, max_tokens: int | None = None, temperature: float | None = None, read_timeout: int = 15) -> BaseChatModel | NoopChatClient:
    """
    LangChain wrappers are thread-safe by themselves, the main focus should be on the underlying model provider.
    The cloud-based providers are thread-safe but local models may not be, please consider that when caching the client instance.
    Note: this method is intentionally not cached, used specialized clients below.
    """
    check_true(":" in model, f"Model name must be prefixed with provider: {model}")
    provider, model_id = model.split(":", maxsplit=1)
    if provider == "noop":
        return NoopChatClient()
    if provider == "bedrock_converse":
        return init_chat_model(
            model=model_id,
            model_provider=provider,  # required, specifically if model id is inference profile ARN
            **filter_none({
                "client": bedrock_runtime(read_timeout=read_timeout),
                "bedrock_client": bedrock(),
                "region_name": Env.current().aws_region,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "rate_limiter": LanggraphRateLimiterAdapter()
            })
        )
    if provider == "openai":
        return init_chat_model(
            model=model_id,
            model_provider=provider,
            **filter_none({
                "api_key": Env.current().openai_api_key,
                "request_timeout": read_timeout,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "rate_limiter": LanggraphRateLimiterAdapter()
            })
        )
    raise Exception(f"Unsupported langchain llm provider: {provider}")


@lru_cache(maxsize=5)
def sys_llm(max_tokens: int | None = None, temperature: float | None = None) -> BaseChatModel | NoopChatClient:
    return llm_client(model=Env.current().sys_llm, max_tokens=max_tokens, temperature=temperature)


@lru_cache(maxsize=5)
def chat_llm(max_tokens: int | None = None, temperature: float | None = None) -> BaseChatModel | NoopChatClient:
    return llm_client(model=Env.current().chat_llm, max_tokens=max_tokens, temperature=temperature)


@lru_cache(maxsize=5)
def intent_llm(max_tokens: int | None = None, temperature: float | None = None) -> BaseChatModel | NoopChatClient:
    return llm_client(model=Env.current().intent_llm, max_tokens=max_tokens, temperature=temperature)


async def chat_stream(state: ChatAgentState, stream: Iterator[AIMessageChunk] | AsyncIterator[AIMessageChunk]) -> AsyncIterator[ChatOutputState]:

    async def astream_wrapper():
        for it in stream:
            yield it

    astream = pii_guarded_stream(
        stream if isinstance(stream, AsyncIterator) else astream_wrapper(),
        extra_allow=[state.user_profile.name] if state.user_profile and state.user_profile.name else []
    )
    async for chunk in astream:
        is_last = chunk.chunk_position == "last"
        if not is_last and safe_len(chunk.content) == 0:
            continue
        if is_last and safe_len(chunk.content) == 0:
            yield ChatOutputState(
                output_messages=[],
                session_id=state.session_id,
                identity_ref_id=state.identity_ref_id,
                stream_done=True
            )
            return
        raw_content = (chunk.content if isinstance(chunk.content, list) else
                       [chunk.content] if safe_len(chunk.content) > 0 else [])
        # convert to a unified format {"type": "text", "text": it, "index": i}, and filter out empty content
        raw_content = [
            it if isinstance(it, dict) else {"type": "text", "text": it, "index": i}
            for i, it in enumerate(raw_content)
            if safe_len(it) > 0 and (isinstance(it, str) or (isinstance(it, dict) and it.get("type") == "text"))
        ]
        if len(raw_content) > 1:
            raw_content.sort(key=lambda x: x["index"])
        joined_content = "".join([it["text"] for it in raw_content])
        messages = [] if safe_len(joined_content) == 0 else \
            [AIMessageChunk(content=joined_content, chunk_position="last" if is_last else None)]
        if is_last:
            yield ChatOutputState(
                output_messages=messages,
                session_id=state.session_id,
                identity_ref_id=state.identity_ref_id,
                stream_done=True
            )
            return
        if len(messages) > 0:
            yield ChatOutputState(
                output_messages=messages,
                session_id=state.session_id,
                identity_ref_id=state.identity_ref_id,
                stream_done=False
            )


async def dispatch_chat_stream(state: ChatAgentState,
                               stream: Iterator[AIMessageChunk] | AsyncIterator[AIMessageChunk],
                               metadata: MessageMetadata | None = None,
                               on_dispatch: Callable[[ChatOutputState], None] | None = None):
    """
    IMPORTANT: on_dispatch must be very fast and non-blocking, as it is called in the critical path of the streaming
    """

    apply_metadata = metadata is not None
    stream_writer = get_stream_writer()
    async for output_state in chat_stream(state, stream):
        if apply_metadata and len(output_state.output_messages) > 0:  # applied once to very 1st chunk
            metadata.apply(output_state.output_messages[0], time_override=time.time())
            apply_metadata = False
        stream_writer(output_state.model_dump())
        if on_dispatch is not None:
            on_dispatch(output_state)

import traceback
from dataclasses import dataclass
from typing import AsyncIterable, Annotated

import httpx
import langgraph_sdk.errors
from fastapi import Request, APIRouter, status, HTTPException
from fastapi.params import Header
from fastapi.sse import EventSourceResponse, ServerSentEvent
from langchain_core.messages import HumanMessage

from okta.tdi.external.api.common import user_host
from okta.tdi.external.common.agent.client import wait_chat, chat_state, stream_chat
from okta.tdi.external.common.agent.state import ChatOutputState, MessageMetadata, ChatAgentState
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.http import AgentHeaders
from okta.tdi.external.common.quota.rate_limiter import anon_rate_limiter
from okta.tdi.external.common.utils import logger, default_if_none, safe_len, none_if_absent, \
    filter_none, default_if_absent

log = logger(__name__)


router = APIRouter()


@dataclass
class ChatRequest:
    message: str
    session_id: str | None = None
    metadata: dict | None = None


@dataclass
class ChatResponse:
    messages: list[str]
    session_id: str | None = None
    metadata: dict | None = None

    @staticmethod
    def from_state(state: ChatOutputState, metadata: dict | None = None) -> 'ChatResponse':
        # by convention using message metadata of the 1st message only
        message_meta = {} if safe_len(state.output_messages) == 0 \
            else MessageMetadata.of(state.output_messages[0]).model_dump(exclude_none=True)
        return ChatResponse(
            messages=[] if safe_len(state.output_messages) == 0 else [it.content for it in state.output_messages],
            session_id=state.session_id,  # should be present in response
            metadata={
                **default_if_none(metadata, {}),
                "identity_ref_id": state.identity_ref_id,
                "message": message_meta
            },
        )

    @staticmethod
    def too_many(session_id: str | None) -> 'ChatResponse':
        return ChatResponse(
            messages=["You have used up the free rounds. If you have more questions, log in to see what support options are available for your account."],
            session_id=session_id
        )

    @staticmethod
    def not_found_session(session_id: str | None) -> 'ChatResponse':
        return ChatResponse(
            messages=["This conversation isn't available anymore, please start a new one."],
            session_id=session_id
        )

    @staticmethod
    def unauthorized_session(session_id: str | None) -> 'ChatResponse':
        return ChatResponse(
            messages=["Authentication is required to continue this conversation. "
                      "Sign in to keep the conversation going, or feel free to start a new one!"],
            session_id=session_id
        )


@dataclass
class ChatHistory:
    """
    The messages dict matches frontend Message entity.
    The frontend must use session_id from this response, None session_id indicates what frontend MUST start a new session.
    """
    session_id: str | None
    messages: list[dict]


def chat_metadata(payload: ChatRequest, request: Request, is_authenticated: bool, identity_ref_id: str | None) -> dict:
    return filter_none({
        "user_host": user_host(request),
        "is_authenticated": is_authenticated,
        "identity_ref_id": identity_ref_id,
        "verbose": none_if_absent(payload.metadata, "verbose")
    })


async def check_session_authorized(session_id: str | None, is_authenticated: bool):
    try:
        if safe_len(session_id) == 0:
            return  # no session, no need to check authentication
        state = await chat_state(session_id=session_id)
        raw_values = state["values"] if isinstance(state["values"], list) else [state["values"]]
        is_auth_session = safe_len(raw_values) > 0 and default_if_absent(raw_values[0], "is_authenticated", False)
        if is_auth_session and not is_authenticated:
            # session is authenticated but request is not, reject with 401
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    except langgraph_sdk.errors.NotFoundError:
        log.warning(f"Chat session {session_id} not found when checking if chat session is authenticated")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)


@router.post("/wait", status_code=status.HTTP_200_OK)
async def post_wait_chat(payload: ChatRequest, request: Request,
                         is_authenticated: Annotated[bool, Header(alias=AgentHeaders.IS_AUTHENTICATED.value)],
                         identity_ref_id: Annotated[str | None, Header(alias=AgentHeaders.IDENTITY_REF_ID.value)] = None) -> ChatResponse:
    try:
        metadata = chat_metadata(payload, request, is_authenticated, identity_ref_id)
        log.info("Incoming wait chat request: {}".format({**metadata, "identity_ref_id": "__masked__"}))

        await check_session_authorized(session_id=payload.session_id, is_authenticated=is_authenticated)

        is_too_many = (Env.current().anon_rate_enabled != "false" and not is_authenticated
                      and not await (await anon_rate_limiter()).is_allowed(name=metadata["user_host"]))
        if is_too_many:
            # raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS)
            await (await anon_rate_limiter()).log_stat(name=metadata["user_host"])
            return ChatResponse.too_many(payload.session_id)

        state_dict = await wait_chat(
            graph_id=Env.current().agent_graph_id,
            session_id=payload.session_id,
            message=HumanMessage(content=payload.message),
            metadata=metadata
        )
        return ChatResponse.from_state(ChatOutputState(**state_dict))
    except HTTPException as e:
        if e.status_code == status.HTTP_401_UNAUTHORIZED:
            return ChatResponse.unauthorized_session(payload.session_id)
        if e.status_code == status.HTTP_404_NOT_FOUND:
            return ChatResponse.not_found_session(payload.session_id)
        log.error(traceback.format_exc())
        raise
    except httpx.PoolTimeout:
        log.error("Connection pool exhausted waiting for backend slot")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Service temporarily overloaded")
    except Exception:
        log.error(traceback.format_exc())
        raise


@router.post("/stream", status_code=status.HTTP_200_OK, response_class=EventSourceResponse)
async def post_stream_chat(payload: ChatRequest, request: Request,
                           is_authenticated: Annotated[bool, Header(alias=AgentHeaders.IS_AUTHENTICATED.value)],
                           identity_ref_id: Annotated[str | None, Header(alias=AgentHeaders.IDENTITY_REF_ID.value)] = None) -> AsyncIterable[ServerSentEvent]:
    metadata = chat_metadata(payload, request, is_authenticated, identity_ref_id)
    log.info("Incoming stream chat request: {}".format({**metadata, "identity_ref_id": "__masked__"}))

    try:
        await check_session_authorized(session_id=payload.session_id, is_authenticated=is_authenticated)

        is_too_many = (Env.current().anon_rate_enabled != "false" and not is_authenticated
                       and not await (await anon_rate_limiter()).is_allowed(name=metadata["user_host"]))
        if is_too_many:
            # raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS)
            await (await anon_rate_limiter()).log_stat(name=metadata["user_host"])
            yield ServerSentEvent(data=ChatResponse.too_many(payload.session_id), event="batch")
        else:
            async for event in stream_chat(graph_id=Env.current().agent_graph_id,
                                           session_id=payload.session_id,
                                           message=HumanMessage(content=payload.message),
                                           metadata=metadata):
                try:
                    if "session_id" not in event:
                        continue  # not a chat output event, skip
                    yield ServerSentEvent(data=ChatResponse.from_state(ChatOutputState(**event)), event="batch")
                except Exception:
                    log.error(f"Error processing agent streaming event: {event}, error:\n{traceback.format_exc()}")
    except HTTPException as e:
        if e.status_code == status.HTTP_401_UNAUTHORIZED:
            yield ServerSentEvent(data=ChatResponse.unauthorized_session(payload.session_id), event="batch")
        elif e.status_code == status.HTTP_404_NOT_FOUND:
            yield ServerSentEvent(data=ChatResponse.not_found_session(payload.session_id), event="batch")
        else:
            log.error(traceback.format_exc())
            raise
    except httpx.PoolTimeout:
        log.error("Connection pool exhausted waiting for backend slot")
        yield ServerSentEvent(
            data={"session_id": payload.session_id, "status_code": status.HTTP_503_SERVICE_UNAVAILABLE, "detail": "Service temporarily overloaded"},
            event="error"
        )
    except Exception:
        log.error(traceback.format_exc())
        raise
    yield ServerSentEvent(raw_data="done", event="done")


@router.get("/history", status_code=status.HTTP_200_OK)
async def get_chat_history(session_id: str,
                           is_authenticated: Annotated[bool, Header(alias=AgentHeaders.IS_AUTHENTICATED.value)]) -> ChatHistory:
    try:
        raw_state = await chat_state(session_id=session_id)
        raw_values = raw_state["values"] if isinstance(raw_state["values"], list) else [raw_state["values"]]

        state = None if safe_len(raw_values) == 0 else ChatAgentState(**raw_values[0])
        if state is None:
            log.warning(f"Found thread {session_id} but no state values, returning empty chat history")
            return ChatHistory(session_id=None, messages=[])

        log.info(f"History guard check: state.is_authenticated={state.is_authenticated}, request is_authenticated={is_authenticated}")
        if state.is_authenticated and not is_authenticated:
            log.info(f"History guard blocked session {session_id}: session was authenticated but request is not")
            return ChatHistory(session_id=None, messages=[])

        return ChatHistory(
            session_id=session_id,
            messages=[filter_none({
                "timestamp": MessageMetadata.ms_time_of(m),
                "author": "user" if m.type == "human" else "bot",
                "text": m.content,
            }) for m in state.thread_messages]
        )
    except langgraph_sdk.errors.NotFoundError:
        log.info(f"Chat session {session_id} not found when fetching chat history, returning empty history")
        return ChatHistory(session_id=None, messages=[])
    except:
        log.error(traceback.format_exc())
        raise


@router.get("/state", status_code=status.HTTP_200_OK)
async def get_chat_state(session_id: str,
                         is_authenticated: Annotated[bool, Header(alias=AgentHeaders.IS_AUTHENTICATED.value)]) -> dict:
    """
    :return: raw state dictionary, LG Agent API response
    """
    try:
        raw_state = await chat_state(session_id=session_id)
        raw_values = raw_state["values"] if isinstance(raw_state["values"], list) else [raw_state["values"]]
        is_auth_session = False if safe_len(raw_values) == 0 else default_if_absent(raw_values[0], "is_authenticated", False)
        if is_auth_session and not is_authenticated:
            log.info(f"Unauthenticated request calling authenticated chat session {session_id}, will not return chat state")
            return {}
        return raw_state
    except langgraph_sdk.errors.NotFoundError:
        log.warning(f"Chat session {session_id} not found when fetching chat history, returning empty state")
        return {}
    except:
        log.error(traceback.format_exc())
        raise

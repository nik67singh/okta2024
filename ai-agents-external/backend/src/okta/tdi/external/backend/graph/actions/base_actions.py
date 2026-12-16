import time
import traceback
from functools import wraps

from frozendict import frozendict
from langchain_core.messages import RemoveMessage, AIMessage, AIMessageChunk, SystemMessage, BaseMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.message import REMOVE_ALL_MESSAGES

from okta.tdi.external.backend.data.guard import apply_sanitized_guardrail, mask_pii
from okta.tdi.external.backend.data.prompts import prompts_storage
from okta.tdi.external.backend.data.snippets import snippets_storage
from okta.tdi.external.backend.lang.detector import chat_lang
from okta.tdi.external.backend.llm.client import dispatch_chat_stream, sys_llm, chat_llm
from okta.tdi.external.common.agent.state import ChatAgentState, EMPTY_STATE, MessageMetadata, messages_to_text
from okta.tdi.external.common.utils import logger, default_if_none, safe_len

log = logger(__name__)


def state_monitor():
    # keep decorator internally to capture future arguments
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            state = next((arg for arg in args if isinstance(arg, ChatAgentState)), None) if safe_len(args) > 0 else None
            if state is None:
                state = next((arg for arg in kwargs.values() if isinstance(arg, ChatAgentState)), None) if safe_len(kwargs) > 0 else None
            try:
                if state.is_error:
                    log.warning(f"Bypassing {func.__name__} execution due to error state")
                    return EMPTY_STATE
                t = time.time()
                result = await func(*args, **kwargs)
                t = time.time() - t
                if state.verbose:
                    if isinstance(result, frozendict):
                        result = dict(result)
                    if "log_messages" not in result or result["log_messages"] is None:
                        result["log_messages"] = []
                    result["log_messages"].append(SystemMessage(content=f"Completed action '{func.__name__}' in {int(1000 * t)} ms"))
                return result
            except Exception as e:
                log.error(traceback.format_exc())
                return ChatAgentState(is_error=True, error_message=str(e)).update_dict()
        return wrapper
    return decorator


async def noop(state: ChatAgentState) -> dict:
    return EMPTY_STATE


async def setup(state: ChatAgentState, config: RunnableConfig) -> dict:
    run_id = config["metadata"]["run_id"]
    thread_id = config["metadata"]["thread_id"]
    lang = chat_lang(state.input_message.content)
    log.info(f"Starting new {'authenticated' if state.is_authenticated else 'anonymous'} run "
             f"thread_id = {thread_id}, run_id = {run_id}, thread length = {safe_len(state.thread_messages)}, "
             f"run lang = {lang}, input = '{state.input_message.content}'")
    return ChatAgentState(
        lang=lang,
        is_error=False,
        is_blocked=False,
        error_message=None,
        action_plan=None,
        next_tool=None,
        user_profile=None,  # need to re-fetch each run
        # thread messages and data messages will be preserved
        run_messages=[RemoveMessage(id=REMOVE_ALL_MESSAGES)],
        output_messages=[RemoveMessage(id=REMOVE_ALL_MESSAGES)],
        log_messages=[RemoveMessage(id=REMOVE_ALL_MESSAGES)],
        prompt_message=None
    ).update_dict()


@state_monitor()
async def consolidate(state: ChatAgentState, config: RunnableConfig) -> dict:

    if state.is_blocked:
        return ChatAgentState(
            is_error=True,
            error_message="State blocked by guardrail, cannot proceed with consolidate action."
        ).update_dict()

    metadata = MessageMetadata.from_state(state, config)
    added_messages = [state.input_message, *state.run_messages]
    time_default = time.time()
    for it in added_messages:
        metadata.apply(it, time_default=time_default)
    log.info(f"Current state has {safe_len(state.thread_messages)} thread messages, "
             f"adding {safe_len(added_messages)} messages from current run")
    return ChatAgentState(thread_messages=added_messages).update_dict()


@state_monitor()
async def summarize_data(state: ChatAgentState) -> dict:
    if safe_len(state.data_messages) == 0:
        return EMPTY_STATE
    log.info(f"Summarizing {safe_len(state.data_messages)} data messages")
    prompt = await prompts_storage().load_prompt(
        "system", "summarize",
        input=messages_to_text(state.data_messages, prefix_type=False)
    )
    summary = await sys_llm(temperature=0).ainvoke(input=[SystemMessage(content=prompt)])
    return ChatAgentState(data_messages=[RemoveMessage(id=REMOVE_ALL_MESSAGES), summary]).update_dict()


async def catch_error(state: ChatAgentState, config: RunnableConfig) -> dict:

    if not state.is_error:
        return EMPTY_STATE

    run_id = config["metadata"]["run_id"]
    thread_id = config["metadata"]["thread_id"]
    error_message = default_if_none(state.error_message, '[no error message]')
    log.error(f"Failed run {run_id} (thread {thread_id}): {error_message}")

    is_read_timeout = "read timeout" in error_message.lower()
    snippet_name = "timeout" if is_read_timeout else "default"
    error_snippet = snippets_storage().get_snippet("error", snippet_name)

    if state.stream_enabled:
        await dispatch_chat_stream(
            state,
            iter([AIMessageChunk(content=error_snippet, chunk_position="last")])
        )
        return EMPTY_STATE

    return ChatAgentState(output_messages=[AIMessage(content=error_snippet)]).update_dict()


async def run_conversation(prompt_message: SystemMessage, state: ChatAgentState, config: RunnableConfig) -> list[BaseMessage]:
    messages = []
    metadata = MessageMetadata.from_state(state, config)
    if state.stream_enabled:
        await dispatch_chat_stream(
            state, chat_llm(temperature=0).astream(input=[prompt_message]),
            metadata=metadata, on_dispatch=lambda it: messages.extend(it.output_messages)
        )
        if len(messages) > 0:
            chunk_meta = MessageMetadata.of(messages[0])
            messages = [AIMessage(content="".join(it.content for it in messages))]  # concatenate chunks into one AI message
            chunk_meta.apply(messages[0])  # apply metadata of the 1st chunk to the final message
    else:
        extra_allow = [state.user_profile.name] if state.user_profile and state.user_profile.name else []
        answer = await chat_llm(temperature=0).ainvoke(input=[prompt_message])
        guarded = await apply_sanitized_guardrail(answer.content, is_input=False)
        if guarded["is_blocked"]:
            log.warning(f"Guardrail blocked output with content: '{answer.content}'")
            answer = AIMessage(content="")
        else:
            masked = await mask_pii(guarded["text"], direction="out", extra_allow=extra_allow)
            answer = AIMessage(content=masked)
        metadata.apply(answer, time_override=time.time())
        messages.append(answer)
    return messages

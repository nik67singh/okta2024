import logging

from langchain_core.messages import AIMessageChunk, AIMessage, HumanMessage

from okta.tdi.external.backend.data.guard import apply_sanitized_guardrail, mask_pii
from okta.tdi.external.backend.data.snippets import snippets_storage
from okta.tdi.external.backend.graph.actions.base_actions import state_monitor
from okta.tdi.external.backend.llm.client import dispatch_chat_stream
from okta.tdi.external.common.agent.state import ChatAgentState


@state_monitor()
async def apply_input_guardrails(state: ChatAgentState) -> dict:

    guarded = await apply_sanitized_guardrail(state.input_message.content, is_input=True)
    if guarded["is_blocked"]:
        guardrail_snippet = snippets_storage().get_snippet("guardrail", "default")
        if state.stream_enabled:
            await dispatch_chat_stream(
                state,
                iter([AIMessageChunk(content=guardrail_snippet, chunk_position="last")])
            )
            return ChatAgentState(is_blocked=True).update_dict()
        return ChatAgentState(is_blocked=True, output_messages=[AIMessage(content=guardrail_snippet)]).update_dict()

    masked_input = await mask_pii(
        guarded["text"], direction="in",
        extra_allow=[state.user_profile.name] if state.user_profile and state.user_profile.name else []
    )

    guarded_profile = None
    if state.user_profile is not None:
        guarded_profile = state.user_profile.model_copy(deep=True)
        allowed_mask = [not (await apply_sanitized_guardrail(it, is_input=True))["is_blocked"] for it in guarded_profile.cases_content()]
        for i in range(len(allowed_mask)):
            if not allowed_mask[i]:
                logging.warning(f"User profile case {guarded_profile.cases[i].get('case_id')} is blocked by the guardrails")
        guarded_profile.filter_cases(allowed_mask)

    return ChatAgentState(
        input_message=HumanMessage(content=masked_input),
        user_profile=guarded_profile
    ).update_dict()

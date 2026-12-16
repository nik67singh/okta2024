from langchain_core.messages import SystemMessage
from langchain_core.runnables import RunnableConfig
from lingua import Language

from okta.tdi.external.backend.data.prompts import prompts_storage
from okta.tdi.external.backend.graph.actions.base_actions import state_monitor, run_conversation
from okta.tdi.external.backend.lang.detector import lang_alpha2_to_name
from okta.tdi.external.common.agent.state import ChatAgentState, messages_to_text, StateConstants
from okta.tdi.external.common.utils import logger, safe_len

log = logger(__name__)


@state_monitor()
async def chat(state: ChatAgentState, config: RunnableConfig) -> dict:

    if state.is_blocked:
        return ChatAgentState(
            is_error=True,
            error_message="State blocked by guardrail, cannot proceed with chat action."
        ).update_dict()

    if not state.is_question_intent():
        return ChatAgentState(
            is_error=True,
            error_message="Current intent is not a question, cannot proceed with chat action."
        ).update_dict()

    history_messages = state.history_messages()
    log.info(f"Chat fetched {len(history_messages)} historical messages")

    data_messages = state.data_messages
    log.info(f"Chat has {len(data_messages)} knowledge base messages to provide as context")

    chat_history = messages_to_text(history_messages, prefix_type=True, prefix_map={
        "human": "User said",
        "ai": "You responded"
    })
    kb_context = messages_to_text(data_messages, prefix_type=False)
    tone_instruction = "Begin with a brief note of empathy or appreciation." \
    if len(state.thread_messages) == 0 else "Acknowledge user briefly and warmly; continue conversation flow."

    personalized_context = ""
    if state.user_profile is not None:
        if safe_len(state.user_profile.name) > 0:
            personalized_context = f"When greeting, address the user by their name '{state.user_profile.name}'.\n"
        if safe_len(state.user_profile.cases) > 0:
            cases = [
                f"Case ID {case.get('case_id')}, Status {case.get('case_status')}, {case.get('case_title')} - {case.get('case_description')}"
                for case in state.user_profile.cases
            ]
            personalized_context += (f"Check the list of user's cases below and if the user directly asking about one of those cases, "
                                     f"provide a brief summary of the case and its current status as part of your response, "
                                     f"do not mention the case list or any information about any case otherwise.\n"
                                     f"\nUser's cases:\n{'\n'.join([f'{i + 1}. {it}' for i, it in enumerate(cases)])}")

    non_authenticated_behavior = ""
    if not state.is_authenticated:
        non_authenticated_behavior = ("- If the user requests customer-specific data (incident cases, support tickets), "
                                      "you should prompt the user to log in immediately with neutral phrasing — "
                                      "'Log in to see what support options are available for your account.'\n")

    prompt = await prompts_storage().load_prompt(
        "chat", "question",
        question=state.input_message.content,
        tone_instruction=tone_instruction,
        chat_history=chat_history if len(chat_history) > 0 else StateConstants.Unknown.value,
        kb_context=kb_context if len(kb_context) > 0 else StateConstants.Unknown.value,
        personalized_context=personalized_context,
        non_authenticated_behavior=non_authenticated_behavior,
        language=lang_alpha2_to_name(state.lang, default=Language.ENGLISH),
        length=30  # sentences
    )

    prompt_message = SystemMessage(content=prompt)
    conversation_messages = await run_conversation(prompt_message, state, config)

    if state.stream_enabled:
        return ChatAgentState(run_messages=conversation_messages).update_dict()

    return ChatAgentState(
        run_messages=[*conversation_messages],
        output_messages=[*conversation_messages],
        prompt_message=prompt_message if state.include_prompt else None  # only in wait mode
    ).update_dict()

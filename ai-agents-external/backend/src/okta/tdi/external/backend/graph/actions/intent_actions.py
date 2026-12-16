from langchain_core.messages import SystemMessage
from langchain_core.runnables import RunnableConfig
from lingua import Language

from okta.tdi.external.backend.data.db.client import find_similar_skills, fetch_skill_categories, fetch_question_skill
from okta.tdi.external.backend.data.prompts import prompts_storage, categories_for_prompt
from okta.tdi.external.backend.embed.model import embed_sentence
from okta.tdi.external.backend.graph.actions.base_actions import state_monitor, run_conversation
from okta.tdi.external.backend.lang.detector import lang_alpha2_to_name
from okta.tdi.external.backend.llm.client import intent_llm
from okta.tdi.external.common.agent.state import ChatAgentState, StateConstants, messages_to_text, IntentState
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import logger, safe_json_loads, safe_len, safe_int, not_none

log = logger(__name__)


def intent_topic(category_name: str, category_description: str) -> str:
    return f"{category_name} - {category_description}"


def is_intent_json_valid(intent_json: dict | None) -> bool:
    if (intent_json is None
            or "intent_type" not in intent_json
            or "category" not in intent_json
            or "is_follow_up" not in intent_json):
        return False
    if intent_json["intent_type"] not in [StateConstants.Action.value, StateConstants.Question.value, StateConstants.Unknown.value]:
        return False
    if intent_json["is_follow_up"] not in [StateConstants.No.value, StateConstants.Yes.value]:
        return False
    return True


def is_follow_up(state: ChatAgentState, skill_id: str, category_id: str) -> bool:
    return state.has_intent() and state.intent.skill_id == skill_id and state.intent.category_id == category_id


@state_monitor()
async def detect_intent(state: ChatAgentState, config: RunnableConfig):

    if state.is_blocked:
        return ChatAgentState(
            is_error=True,
            error_message="State blocked by guardrail, cannot proceed with intent action."
        ).update_dict()

    if Env.current().intent_detect_type == "disabled":
        log.info("Intent detection is disabled by configuration falling back to question intent")
        return ChatAgentState(intent=IntentState(
            skill_id=StateConstants.Unknown.value,
            category_id=StateConstants.Unknown.value,
            topic=StateConstants.Unknown.value,
            intent_type="question",
            is_follow_up=False
        )).update_dict()

    is_embed_enabled = Env.current().intent_detect in ["enabled", "embed"]
    state_update = await embed_detect_intent(state) if is_embed_enabled else None
    if state_update is not None and state_update.has_intent():
        return state_update.update_dict()

    log.info(f"Embed intent can not be detected, trying deep detect: '{state.input_message.content}'")
    is_deep_enabled = Env.current().intent_detect in ["enabled", "deep"]
    state_update = await deep_detect_intent(state) if is_deep_enabled else None

    if state_update is None or not state_update.has_intent():
        log.info(f"Intent can not be detected, clarifying: '{state.input_message.content}'")
        state_update = (await clarify_intent(state, config)).log_if_verbose(
            # picking up previous log messages if any
            None if state_update is None else state_update.log_messages
        )

    return state_update.update_dict()


async def embed_detect_intent(state: ChatAgentState) -> ChatAgentState:
    emb = await embed_sentence(state.input_message.content)
    rows = await find_similar_skills(emb, threshold=float(Env.current().intent_threshold), limit=1)
    if safe_len(rows) == 0:
        return ChatAgentState(intent=None, verbose=state.verbose).log_if_verbose("Embed intent can not be detected")
    skill_id = str(rows[0]["skill_id"])
    category_id = str(rows[0]["category_id"])
    skill_type = rows[0]["skill_type"]
    category_name = rows[0]["category_name"]
    category_description = rows[0]["category_description"]
    intent = IntentState(
        skill_id=skill_id,
        category_id=category_id,
        intent_type=skill_type,
        is_follow_up=is_follow_up(state, skill_id, category_id),
        topic=intent_topic(category_name, category_description)
    )
    log.info(f"Embed intent detected: {intent}")
    return ChatAgentState(intent=intent, verbose=state.verbose).log_if_verbose(f"Embed intent detected: {intent}")


async def deep_detect_intent(state: ChatAgentState) -> ChatAgentState:
    history_messages = state.history_messages()
    log.info(f"Deep intent fetched {len(history_messages)} historical messages")
    chat_history = messages_to_text(
        history_messages,
        prefix_type=True, prefix_map={
            "human": "User said",
            "ai": "You responded"
        }
    )

    persisted_categories = await fetch_skill_categories()
    personalized_categories = []
    if state.user_profile is not None:
        if safe_len(state.user_profile.cases) > 0:
            personalized_categories = [{
                "category_id": f"sf_case_{case.get('case_id')}",
                "category_name": case.get("case_title"),
                "category_description": case.get("case_description", ""),
            } for case in state.user_profile.cases if safe_len(case.get("case_id")) > 0 and safe_len(case.get("case_title")) > 0]
            log.info(f"Adding {len(personalized_categories)} personalized categories for intent detection")
    categories = [*persisted_categories, *personalized_categories]

    prompt = await prompts_storage().load_prompt(
        "intent", "detect",
        input=state.input_message.content,
        chat_history=chat_history if len(chat_history) > 0 else StateConstants.Unknown.value,
        categories=categories_for_prompt(categories)
    )
    answer = await intent_llm(temperature=0).ainvoke(input=[SystemMessage(content=prompt)])
    intent_json = safe_json_loads(answer.content)
    if not is_intent_json_valid(intent_json):
        log.warning(f"Intent LLM failed to return a valid JSON: {answer.content}")
        return ChatAgentState(intent=None, verbose=state.verbose).log_if_verbose(f"Intent failed to return a valid JSON: {answer.content}")

    is_deep_fup = intent_json["is_follow_up"] == StateConstants.Yes.value
    cat_idx = safe_int(intent_json["category"]) - 1
    cat = categories[cat_idx] if 0 <= cat_idx < len(categories) else None
    is_cat_fup = cat is not None and state.has_intent() and state.intent.category_id == cat["category_id"]

    # if LLM thinks it is a follow-up and category found and same - it is a follow-up
    # if LLM thinks it is a follow-up but category not found - it is a follow-up, e.g. How do I fix it? - has no category.
    # if LLM thinks it is not a follow-up but category found and same - it is not a follow-up, it is an edge case actually,
    # a question may relate to same category but sound like completely new discussion.
    is_fup = is_deep_fup and (cat is None or is_cat_fup)
    if is_fup:
        if state.has_intent():
            log.info(f"Deep intent detected as a follow-up, keep previous intent: {intent_json}")
            intent = IntentState(
                skill_id=state.intent.skill_id,
                category_id=state.intent.category_id,
                intent_type=not_none(state.intent.intent_type),
                topic=state.intent.topic,
                is_follow_up=True
            )
            return ChatAgentState(intent=intent, verbose=state.verbose).log_if_verbose(f"Deep Intent detected: {intent}")
        log.info(f"Deep intent detected as follow-up but there is no previous intent: {intent_json}")

    intent_type = intent_json["intent_type"]
    if intent_type == StateConstants.Action.value:
        # this is a special case, we don't want to label actions as unknown intent,
        # will proceed as with the question intent and there will be a prompt instruction
        # to provide steps to execute that action instead of actually doing that action,
        # when real actions added this should be handled differently
        intent_type = StateConstants.Question.value

    if cat is None or intent_type != StateConstants.Question.value:
        log.info(f"Deep intent detected as unknown: {intent_json}")
        return ChatAgentState(intent=None, verbose=state.verbose).log_if_verbose("Deep intent detected as unknown")

    skill = await fetch_question_skill()
    if skill is None:
        log.warning(f"Deep intent detected but no matching skill found in DB: {intent_json}")
        return ChatAgentState(intent=None, verbose=state.verbose).log_if_verbose("Deep intent detected but no matching skill found in DB")

    skill_id = str(skill["skill_id"])
    category_id = str(cat["category_id"])
    skill_type = skill["skill_type"]
    category_name = cat["category_name"]
    category_description = cat["category_description"]

    log.info(f"Deep intent detected: skill_id={skill_id}, category_id={category_id}, skill_type={skill_type}, category_name={category_name}")
    intent = IntentState(
        skill_id=skill_id,
        category_id=category_id,
        intent_type=skill_type,
        is_follow_up=is_follow_up(state, skill_id, category_id),
        topic=intent_topic(category_name, category_description)
    )
    return ChatAgentState(intent=intent, verbose=state.verbose).log_if_verbose(f"Deep Intent detected: {intent}")


async def clarify_intent(state: ChatAgentState, config: RunnableConfig) -> ChatAgentState:
    persisted_categories = await fetch_skill_categories()
    personalized_categories = []
    if state.user_profile is not None:
        if safe_len(state.user_profile.cases) > 0:
            personalized_categories = [{
                "category_name": case.get("case_title"),
                "category_description": case.get("case_description", ""),
            } for case in state.user_profile.cases if
                safe_len(case.get("case_id")) > 0 and safe_len(case.get("case_title")) > 0]
    categories = [*persisted_categories, *personalized_categories]

    personalized_context = ""
    if state.user_profile is not None:
        if safe_len(state.user_profile.name) > 0:
            personalized_context = f"When greeting, address the user by their name '{state.user_profile.name}'.\n"

    non_authenticated_behavior = ""
    if not state.is_authenticated:
        non_authenticated_behavior = ("- If the user requests customer-specific data (incident cases, support tickets), "
                                      "you should prompt the user to log in immediately with neutral phrasing — "
                                      "'Log in to see what support options are available for your account.'\n")

    prompt = await prompts_storage().load_prompt(
        "intent", "clarify",
        language=lang_alpha2_to_name(state.lang, default=Language.ENGLISH),
        chat_history=messages_to_text(state.lookback_messages(runs=5), prefix_type=True),
        personalized_context=personalized_context,
        non_authenticated_behavior=non_authenticated_behavior,
        categories=categories_for_prompt(categories),
        input=state.input_message.content
    )
    prompt_message = SystemMessage(content=prompt)
    conversation_messages = await run_conversation(prompt_message, state, config)
    if state.stream_enabled:
        return ChatAgentState(intent=None, verbose=state.verbose, run_messages=conversation_messages)
    return ChatAgentState(
        intent=None, verbose=state.verbose,
        run_messages=[*conversation_messages],
        output_messages=[*conversation_messages],
        prompt_message=prompt_message if state.include_prompt else None
    )

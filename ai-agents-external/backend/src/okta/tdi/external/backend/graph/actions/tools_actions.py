import json

from langchain_core.messages import SystemMessage, RemoveMessage
from langgraph.graph.message import REMOVE_ALL_MESSAGES

from okta.tdi.external.backend.data.prompts import prompts_storage
from okta.tdi.external.backend.graph.actions.base_actions import state_monitor
from okta.tdi.external.backend.llm.client import sys_llm
from okta.tdi.external.backend.tools.registry import kb_retriever, sf_user_profile
from okta.tdi.external.common.agent.state import ChatAgentState, EMPTY_STATE, UserProfile, messages_to_text, \
    StateConstants
from okta.tdi.external.common.cache.client import cache_get, cache_set
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import safe_len, logger, safe_json_loads

log = logger(__name__)


async def query_expansion(state: ChatAgentState) -> list[str]:
    chat_history = messages_to_text(state.history_messages(), prefix_type=True, prefix_map={
        "human": "User",
        "ai": "Agent"
    })

    prompt = await prompts_storage().load_prompt(
        "system", "query_expansion",
        count=5,
        current_query=state.input_message.content,
        chat_history=chat_history if len(chat_history) > 0 else StateConstants.Unknown.value,
        topic=state.intent.topic if state.has_intent() and safe_len(state.intent.topic) > 0 else StateConstants.Unknown.value
    )

    variations = await sys_llm(temperature=0).ainvoke(input=[SystemMessage(content=prompt)])
    return safe_json_loads(variations.content, default={"variations": []})["variations"]


@state_monitor()
async def add_knowledge(state: ChatAgentState):
    """
    Some techniques to consider:
    Query Rewriting/Rephrasing: Use an LLM to transform vague or short user queries into more descriptive ones that better align with the indexed document language.
    Multi-Query Generation: Generate several variations of the same query to capture different semantic perspectives and improve retrieval coverage.
    Sub-Query Decomposition: Break complex, multi-part questions into simpler sub-queries that can be answered by different document chunks.
    HyDE (Hypothetical Document Embeddings): Use an LLM to generate a "fake" answer to the query first, then use the embedding (must be same as vector storage's) of that fake answer to find real, similar documents.
    Stepback Prompting: Create a more abstract, high-level "stepback" question to retrieve broader context that may be necessary to answer the specific query.
    """

    retriever = await kb_retriever()
    if retriever is None:
        log.warning(f"KB retrieve tool is not available: {Env.current().mcp_url}")
        kb_retriever.cache_invalidate()  # invalidate the tool's url if it becomes available later
        return EMPTY_STATE

    queries = [state.input_message.content]
    if Env.current().kb_expansion_enabled == "true":
        expansion = await query_expansion(state)
        queries = [*queries, *expansion]

    log.info(f"KB MCP queries: {queries}")

    tool_response = await retriever.ainvoke(input={
        "top_k": 5,
        "queries": queries,
        "threshold": float(Env.current().kb_threshold)
    })
    if safe_len(tool_response) == 0:
        log.warning("KB MCP retrieve tool returned empty response")
        return EMPTY_STATE

    tool_result = tool_response[0]
    if tool_result.get("type") != "text":
        log.warning(f"Unexpected KB MCP retrieve tool result type, expected 'text' but got '{tool_result.get('type')}'")
        return EMPTY_STATE

    kb_json = json.loads(tool_result["text"])
    if kb_json.get("status") != "success":
        log.warning(f"KB MCP retrieve tool returned unsuccessful status: {kb_json.get('status')}")
        return EMPTY_STATE
    if safe_len(kb_json.get("results")) == 0:
        log.warning(f"KB MCP retrieve tool returned no results, top score {kb_json.get('top_score')}, threshold {Env.current().kb_threshold}")
        return EMPTY_STATE

    added_knowledge = []
    for i, it in enumerate(kb_json["results"]):
        added_knowledge.append(SystemMessage(content=f"\nKnowledge Article {i + 1}:"
                                                     f"\n- Similarity Score: {it['score']}"
                                                     f"\n- Source url: {it['source_url']}"
                                                     f"\n- Excerpt: {it['content']}\n"))

    return ChatAgentState(data_messages=[RemoveMessage(id=REMOVE_ALL_MESSAGES), *added_knowledge]).update_dict()


async def fetch_serialized_profile(ref_id: str) -> str | None:
    profile_fetch = await sf_user_profile()

    if profile_fetch is None:
        log.warning(f"SF user profile tool is not available: {Env.current().mcp_url}")
        sf_user_profile.cache_invalidate()  # invalidate the tool's url if it becomes available later
        return None

    tool_response = await profile_fetch.ainvoke(input={"ref_id": ref_id})
    if safe_len(tool_response) == 0:
        log.warning("SF MCP user_profile tool returned empty response")
        return None

    tool_result = tool_response[0]
    if tool_result.get("type") != "text":
        log.warning(f"Unexpected SF MCP user_profile tool result type, expected 'text' but got '{tool_result.get('type')}'")
        return None

    serialized_profile = tool_result["text"]
    if safe_len(serialized_profile) == 0:
        log.warning("SF MCP user_profile tool returned no user profile data")
        return None

    return serialized_profile


@state_monitor()
async def personalize(state: ChatAgentState):

    if not state.is_authenticated:
        return EMPTY_STATE

    cache_key = f"sf_user_profile_{state.identity_ref_id}"
    serialized_profile = await cache_get(cache_key)
    if safe_len(serialized_profile) > 0:
        log.info(f"Got user profile from cache for ref_id {state.identity_ref_id}")
    else:
        serialized_profile = await fetch_serialized_profile(state.identity_ref_id)
        log.info(f"Fetched user profile from SF MCP for ref_id {state.identity_ref_id}")
        if serialized_profile is not None:
            await cache_set(cache_key, serialized_profile, ttl=300)  # cache for 5 minutes

    profile_json = safe_json_loads(serialized_profile)
    if profile_json is None:
        log.warning("Failed to parse serialized user profile data as JSON")
        return EMPTY_STATE

    try:
        return ChatAgentState(user_profile=UserProfile(**profile_json)).update_dict()
    except Exception as e:
        log.error(f"Error parsing user profile data: {e}")
        return EMPTY_STATE

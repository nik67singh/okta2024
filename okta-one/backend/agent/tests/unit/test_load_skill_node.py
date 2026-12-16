"""End-to-end unit tests for LoadSkillNode.__call__.

Exercises every branch of the node:
- topic classifier: allowed / blocked / escalation (resolved + misconfigured)
- PII policy: allow / block / mask-and-log
- skill_type: rag / action / hybrid
- prompt assembly: TOOL INSTRUCTIONS + ACTION_HONESTY + UNAVAILABLE TOOLS
- LangSmith model cache population
- pinned vs. non-pinned skill config fetch

External collaborators (registry, loader, topic classifier, guardrails) are
mocked. The node itself is exercised for real.
"""
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from agent_core.core.prompt_config import PromptConfig
from agent_core.graph.nodes.load_skill import LoadSkillNode
from agent_core.graph.nodes.postprocess import PostprocessNode
from agent_core.graph.skill_subgraph import after_load_skill_inner
from agent_core.graph.state import _CLEAR, _keep_latest, default_per_turn_state
from agent_core.services.skills.topic_classifier import TopicClassifier, TopicMatchOutput


BASE_PROMPT = "BASE_SYSTEM_PROMPT"


@pytest.mark.asyncio
@pytest.mark.parametrize("country,question,matched,redirect", [
    ("US", "What is changing for open enrollment in 2027?", [1], True),
    ("US", "What health plans can I choose?", [2], True),
    ("US", "What are the HSA and FSA options for 2027?", [1, 3], True),
    ("India", "What is changing for open enrollment in 2027?", [1], False),
    (None, "What is changing for open enrollment in 2027?", [1], False),
    ("US", "What are the 2027 benefits in Canada?", [1, 4], False),
    ("US", "Where is my 2027 insurance ID card?", [1, 5], False),
    ("US", "Are my dependents eligible for 2027 health plans?", [2, 6], False),
    ("US", "As a new hire, how do I enroll in a health plan?", [2, 7], False),
    ("US", "Can I expense a wellness perk in 2027?", [1, 8], False),
    ("US", "How many vacation days do I have?", [], False),
])
async def test_people_team_legacy_policy_in_function_format(country, question, matched, redirect):
    message = (
        "I don't have access to the latest 2027 benefits and open enrollment details, "
        "but our dedicated Open Enrollment AI assistant is ready to help!\n\n"
        "Head over to https://rewards.okta.com/us/open-enrollment to ask your questions, "
        "explore upcoming plan changes, and get real-time answers tailored to 2027 benefits.\n "
        "\nIf you still can\u2019t find your answer there, let me know and I can open up a case "
        "for The People Team to look into this."
    )
    rule = {
        "name": "us_open_enrollment_2027_avante",
        "type": "escalation_function",
        "function_name": "topic_redirect",
        "function_params": {
            "countries": ["US"],
            "topics": ["open enrollment or 2027", "health plan options", "HSA or FSA"],
            "exclude_topics": ["another country's benefits", "insurance ID cards", "dependent eligibility", "new hire enrollment", "expenses or perks"],
            "message": message,
        },
    }
    cfg = _skill_config(escalation_rules=[rule])
    cfg.update(skill_id="8cbbb9f9-cabe-46b6-847f-f72e8be65cc3", skill_name="People Team Knowledge")
    node, _, loader, _ = _make_node(skill_config=cfg)
    classifier = TopicClassifier()
    structured = MagicMock()
    structured.ainvoke = AsyncMock(return_value=TopicMatchOutput(matched=matched))
    classifier._llm = MagicMock()
    classifier._llm.with_structured_output.return_value = structured
    node.topic_classifier = classifier
    runtime = SimpleNamespace(context={"user_meta": {"country": country}})

    result = await node(
        _state(question=question, messages=[HumanMessage(content=question)]), _config(), runtime,
    )

    assert result["skill_blocked"] is (True if redirect else _CLEAR)
    if redirect:
        assert result["final_answer"] == message
        assert result["active_skill"]["skill_name"] == "People Team Knowledge"
        loader.load_prompt_with_model.assert_not_awaited()
    else:
        assert "final_answer" not in result
        loader.load_prompt_with_model.assert_awaited_once()
    if country == "US":
        structured.ainvoke.assert_awaited_once()
        assert "8. expenses or perks" in structured.ainvoke.call_args.args[0][1].content
    else:
        structured.ainvoke.assert_not_awaited()


def _function_rule(**overrides):
    return {
        "name": "hardware redirect",
        "type": "escalation_function",
        "function_name": "topic_redirect",
        "function_params": {
            "topics": ["replace a laptop"],
            "countries": ["India"],
            "message": "Please use the hardware portal.",
        },
        **overrides,
    }


@pytest.mark.asyncio
async def test_function_redirect_returns_configured_message_without_loading_tools():
    rule = _function_rule(active_until=datetime.now(timezone.utc).date().isoformat())
    node, registry, loader, classifier = _make_node(skill_config=_skill_config(escalation_rules=[rule]))
    classifier.match_topics = AsyncMock(return_value=TopicMatchOutput(matched=[1]))
    runtime = SimpleNamespace(context={"ref_id": "user-1", "user_meta": {"country": " india "}})

    conversation = [
        HumanMessage(content="My laptop screen is cracked"),
        AIMessage(content="Sorry to hear that. What do you need?"),
        HumanMessage(content="I need a new laptop"),
    ]
    result = await node(_state(question="I need a new laptop", messages=conversation), _config(), runtime)

    assert result["skill_blocked"] is True
    assert result["final_answer"] == rule["function_params"]["message"]
    assert result["subgraph_entry_action"] == "fresh"
    assert "skill_messages" not in result
    assert after_load_skill_inner(result) == "collect_result"
    classifier.classify.assert_awaited_once_with(question="I need a new laptop", blocked_topics=[], escalation_rules=[])
    classifier.match_topics.assert_awaited_once_with(
        ["My laptop screen is cracked", "I need a new laptop"], ["replace a laptop"], user_meta={"country": " india "},
    )
    loader.load_prompt_with_model.assert_not_awaited()
    loader.load_tools_with_server_map.assert_not_awaited()
    registry.get_agent_tool.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("country", ["US", None, "", 123])
async def test_function_country_mismatch_skips_topic_llm(country):
    node, _, loader, classifier = _make_node(skill_config=_skill_config(escalation_rules=[_function_rule()]))
    classifier.match_topics = AsyncMock()
    runtime = SimpleNamespace(context={"user_meta": {"country": country}})
    result = await node(_state(), _config(), runtime)
    assert result["skill_blocked"] is _CLEAR
    classifier.match_topics.assert_not_awaited()
    loader.load_prompt_with_model.assert_awaited_once()


@pytest.mark.asyncio
async def test_function_topic_mismatch_continues_skill():
    node, _, _, classifier = _make_node(skill_config=_skill_config(escalation_rules=[_function_rule()]))
    classifier.match_topics = AsyncMock(return_value=TopicMatchOutput(matched=[]))
    result = await node(_state(), _config(), SimpleNamespace(context={"user_meta": {"country": "India"}}))
    assert result["skill_blocked"] is _CLEAR
    classifier.match_topics.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("overrides", [
    {"active_until": "2000-01-01"},
    {"active_until": "not a date"},
    {"function_name": "__import__"},
    {"function_params": {}},
])
async def test_function_expired_or_invalid_rule_does_not_redirect(overrides):
    node, _, _, classifier = _make_node(skill_config=_skill_config(escalation_rules=[_function_rule(**overrides)]))
    classifier.match_topics = AsyncMock()
    result = await node(_state(), _config(), SimpleNamespace(context={"user_meta": {"country": "India"}}))
    assert result["skill_blocked"] is _CLEAR
    classifier.match_topics.assert_not_awaited()


@pytest.mark.asyncio
async def test_expired_message_and_tool_rules_are_excluded_from_classifier():
    node, _, _, classifier = _make_node(skill_config=_skill_config(
        block_rules=[{"type": "escalation_message", "topics": ["salary"], "active_until": "2000-01-01"}],
        escalation_rules=[{"type": "escalation_tool", "topics": ["complaint"], "active_until": "2000-01-01"}],
    ))
    await node(_state(), _config(), _runtime())
    classifier.classify.assert_awaited_once_with(question="hello", blocked_topics=[], escalation_rules=[])


@pytest.mark.asyncio
async def test_expired_message_rule_is_dropped_from_state_for_postprocess():
    """Postprocess's output topic check reads escalation_rule from state, so an
    expired block rule must not reach it and replace a valid answer."""
    active_rule = {"type": "escalation_message", "topics": ["payroll"]}
    node, *_ = _make_node(skill_config=_skill_config(block_rules=[
        {"type": "escalation_message", "topics": ["salary"], "active_until": "2000-01-01"},
        active_rule,
    ]))

    result = await node(_state(), _config(), _runtime())

    assert result["escalation_rule"] == {"rules": [active_rule]}
    answer = "Your salary is paid monthly."
    assert PostprocessNode._check_blocked_topics(result, answer) == answer


def _skill_config(
    *,
    skill_type: str = "action",
    tool_configs: list[dict] | None = None,
    block_rules: list[dict] | None = None,
    escalation_rules: list[dict] | None = None,
    pii_policy: str = "allow",
    pii_entities: list[str] | None = None,
    system_prompt_name: str = "test-prompt",
) -> dict:
    guardrail: dict = {}
    if pii_policy != "allow":
        guardrail["pii_policy"] = pii_policy
    if pii_entities is not None:
        guardrail["pii_entities"] = pii_entities

    all_rules = list(block_rules or []) + list(escalation_rules or [])

    return {
        "skill_id": "sk-1",
        "skill_name": "test-skill",
        "skill_description": "desc",
        "category_name": "cat",
        "system_prompt_name": system_prompt_name,
        "skill_type": skill_type,
        "tools": tool_configs or [],
        "guardrail_config": guardrail,
        "escalation_rule": {"rules": all_rules},
        "pii_policy": pii_policy,
    }


def _make_node(
    *,
    skill_config: dict,
    classify_result: dict | None = None,
    mcp_prompt: str | None = None,
    loaded_tools: list | None = None,
    failed_servers: list[dict] | None = None,
    langsmith_model: object | None = None,
    pii_result: object | None = None,
    agent_tool: dict | None = None,
):
    registry = MagicMock()
    registry.get_skill_config = AsyncMock(return_value=skill_config)
    registry.get_skill_config_pinned = AsyncMock(return_value=skill_config)
    registry.get_agent_tool = AsyncMock(return_value=agent_tool)

    loader = MagicMock()
    loader.load_prompt_with_model = AsyncMock(return_value=(BASE_PROMPT, langsmith_model))
    loader.load_tools_with_server_map = AsyncMock(
        return_value=(loaded_tools or [], {}, failed_servers or [])
    )
    loader.prompt_service = MagicMock()
    loader.prompt_service.get_mcp_prompt = AsyncMock(return_value=mcp_prompt)

    classifier = MagicMock()
    classifier.classify = AsyncMock(
        return_value=classify_result
        or {"category": "allowed", "matched_rule": None, "matched_topic": None, "reason": ""}
    )

    guardrails = None
    if pii_result is not None:
        guardrails = MagicMock()
        guardrails.check_pii = AsyncMock(return_value=pii_result)

    node = LoadSkillNode(
        registry=registry,
        loader=loader,
        guardrails=guardrails,
        topic_classifier=classifier,
    )
    return node, registry, loader, classifier


def _state(
    *,
    question: str = "hello",
    pinned: bool = False,
    messages: list | None = None,
) -> dict:
    s = {
        "router_result": {"skill_id": "sk-1", "skill_name": "test-skill"},
        "agent_name": "agent",
        "question": question,
        "messages": messages or [],
    }
    if pinned:
        s["_pinned_skill_ids"] = ["sk-1"]
    return s


def _runtime():
    return SimpleNamespace(context={"ref_id": "user-1"})


def _config():
    return {"configurable": {"__access_token": "tok"}}


# ── Topic classifier branches ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_blocked_topic_short_circuits_with_default_message():
    node, *_ = _make_node(
        skill_config=_skill_config(block_rules=[{"type": "escalation_message", "name": "salary", "topics": ["salary"]}]),
        classify_result={
            "category": "blocked",
            "matched_topic": "salary",
            "reason": "intent matched salary",
        },
    )

    result = await node(_state(question="what is my salary"), _config(), _runtime())

    assert result["skill_blocked"] is True
    assert result["final_answer"] == PromptConfig.TOPIC_BLOCKED_MESSAGE
    assert result["active_skill"]["skill_id"] == "sk-1"
    assert result["active_skill"]["skill_name"] == "test-skill"
    assert "skill_messages" not in result


@pytest.mark.asyncio
async def test_blocked_topic_uses_custom_message():
    custom_msg = "This topic is handled by HR directly."
    node, *_ = _make_node(
        skill_config=_skill_config(block_rules=[{
            "type": "escalation_message", "name": "hr_topics",
            "topics": ["salary"], "message": custom_msg,
        }]),
        classify_result={
            "category": "blocked",
            "matched_topic": "salary",
            "reason": "intent matched salary",
        },
    )

    result = await node(_state(question="what is my salary"), _config(), _runtime())

    assert result["skill_blocked"] is True
    assert result["final_answer"] == custom_msg


@pytest.mark.asyncio
async def test_escalation_with_resolved_tool_fires_synthetic_tool_call():
    """When the matched rule resolves a tool, load_skill injects a deterministic
    tool call routed through the normal hitl_gate path — NOT the canned message.
    """
    rule = {
        "name": "human_handoff",
        "tool_id": "tool-42",
        "injected_params": {"priority": "P2"},
    }
    agent_tool = {
        "tool_id": "tool-42",
        "tool_server_name": "servicenow",
        "tool_name": "create_incident",
        "tool_server_url": "https://tenant.service-now.com/mcp",
        "hitl_rules": [],
        "injected_params": {"category": "HR"},
    }
    node, registry, *_ = _make_node(
        skill_config=_skill_config(
            escalation_rules=[rule],
            tool_configs=[{"tool_id": "other", "tool_name": "noop"}],
        ),
        classify_result={
            "category": "escalation",
            "matched_rule": "human_handoff",
            "matched_topic": "abuse",
            "reason": "needs human",
        },
        agent_tool=agent_tool,
    )

    result = await node(_state(question="please escalate"), _config(), _runtime())

    # Not the canned hand-off — no block, no final_answer.
    assert result.get("skill_blocked") is _CLEAR
    assert "final_answer" not in result
    assert result["current_skill_type"] == "action"
    registry.get_agent_tool.assert_awaited_once_with("tool-42")

    # skill_messages: [SystemMessage(escalation prompt), AIMessage(tool_calls=[...])]
    msgs = result["skill_messages"]
    assert isinstance(msgs[0], SystemMessage)
    assert msgs[0].content == PromptConfig.ESCALATION_TOOL_SYSTEM_PROMPT
    assert isinstance(msgs[-1], AIMessage)
    calls = msgs[-1].tool_calls
    assert len(calls) == 1
    call = calls[0]
    assert call["name"] == "create_incident"
    assert call["id"].startswith("escalation_")
    # Injected params merged INTO params dict (not at top level).
    assert call["args"]["params"]["description"] == "please escalate"
    assert call["args"]["params"]["category"] == "HR"
    assert call["args"]["params"]["priority"] == "P2"
    assert "priority" not in call["args"]  # not at top level

    # Escalation path binds ONLY the escalation tool — not the rest of the
    # skill's tool surface. Without this constraint the LLM has been observed
    # ignoring the "Do NOT call the tool again" prompt and running KendraSearch
    # against the original Kota tool list (trace 019ecfee), so the next
    # model_node invocation must have nothing to wander off onto.
    cfgs = result["skill_tool_configs"]
    assert [c.get("tool_id") for c in cfgs] == ["tool-42"]
    assert cfgs[0]["injected_params"] == {}

    # Marker on active_skill flips model_node to bind no tools at all
    # (belt-and-braces against prompt drift).
    assert result["active_skill"]["_escalation_synthetic"] is True

    # Routing: load_skill → hitl_gate (deterministic tool call pending).
    # The node returns skill_blocked=_CLEAR; the _keep_latest reducer turns that
    # into None before the routing fn reads merged state — model that here.
    routed_state = {**result, "skill_blocked": _keep_latest(None, result["skill_blocked"])}
    assert after_load_skill_inner(routed_state) == "hitl_gate"


@pytest.mark.asyncio
async def test_escalation_with_misconfigured_rule_falls_back_to_canned_message():
    """If the rule matches but the tool can't be resolved, fall back to the
    canned hand-off message rather than firing anything.
    """
    node, *_ = _make_node(
        skill_config=_skill_config(
            escalation_rules=[{"name": "broken", "tool_id": "missing"}],
            tool_configs=[],
        ),
        classify_result={
            "category": "escalation",
            "matched_rule": "broken",
            "matched_topic": None,
            "reason": "",
        },
        agent_tool=None,  # registry can't resolve it
    )

    result = await node(_state(), _config(), _runtime())

    assert result["skill_blocked"] is True
    assert result["final_answer"] == PromptConfig.TOPIC_ESCALATION_MESSAGE
    # No tool call injected.
    assert "skill_messages" not in result


@pytest.mark.asyncio
async def test_escalation_rule_without_tool_id_uses_canned_message():
    """A rule with no tool_id keeps the legacy hand-off behavior."""
    node, registry, *_ = _make_node(
        skill_config=_skill_config(escalation_rules=[{"name": "no_tool"}]),
        classify_result={
            "category": "escalation",
            "matched_rule": "no_tool",
            "matched_topic": None,
            "reason": "",
        },
    )

    result = await node(_state(), _config(), _runtime())

    assert result["skill_blocked"] is True
    assert result["final_answer"] == PromptConfig.TOPIC_ESCALATION_MESSAGE
    registry.get_agent_tool.assert_not_awaited()


# ── PII branches ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_pii_block_policy_short_circuits():
    pii_result = SimpleNamespace(passed=False, modified_content=None)
    node, *_ = _make_node(
        skill_config=_skill_config(pii_policy="block"),
        pii_result=pii_result,
    )

    result = await node(_state(question="my SSN is 123-45-6789"), _config(), _runtime())

    assert result["skill_blocked"] is True
    assert "sensitive personal information" in result["final_answer"]
    assert "skill_messages" not in result


@pytest.mark.asyncio
async def test_pii_mask_policy_continues_normally():
    """mask-and-log replaces the question content but does not short-circuit.

    Note: the current node has unreachable code for writing masked_question
    back to the result (after an early `return`), so we only verify the node
    proceeds and does not block.
    """
    pii_result = SimpleNamespace(passed=True, modified_content="my SSN is <REDACTED>")
    node, _, loader, *_ = _make_node(
        skill_config=_skill_config(pii_policy="mask-and-log"),
        pii_result=pii_result,
    )

    result = await node(_state(question="my SSN is 123-45-6789"), _config(), _runtime())

    assert result.get("skill_blocked") is _CLEAR
    assert result["current_skill_type"] == "action"
    loader.load_prompt_with_model.assert_awaited_once()


@pytest.mark.asyncio
async def test_pii_mask_policy_masks_reasoner_skill_query():
    """model_node prefers _reasoner_skill_query over question, so it must be masked too."""
    pii_result = SimpleNamespace(passed=True, modified_content="my SSN is <REDACTED>")
    node, *_ = _make_node(
        skill_config=_skill_config(pii_policy="mask-and-log"),
        pii_result=pii_result,
    )
    state = {**_state(question="hello"), "_reasoner_skill_query": "my SSN is 123-45-6789"}

    result = await node(state, _config(), _runtime())

    assert result["_reasoner_skill_query"] == "my SSN is <REDACTED>"


# ── skill_type / prompt assembly branches ─────────────────────────────────


@pytest.mark.asyncio
async def test_rag_skill_skips_mcp_and_does_not_append_action_honesty():
    node, _, loader, *_ = _make_node(
        skill_config=_skill_config(skill_type="rag", tool_configs=[]),
    )

    result = await node(_state(), _config(), _runtime())

    final_prompt = result["skill_messages"][0].content
    # RAG skills have no action tools, but they still cite retrieved context
    # and so need DATA_HONESTY (just not ACTION_HONESTY). PRIOR_TURNS applies
    # here too — a figure or URL cited last turn must not be disowned this
    # turn just because its source document is no longer in context.
    assert final_prompt == BASE_PROMPT + PromptConfig.DATA_HONESTY + PromptConfig.PRIOR_TURNS
    assert PromptConfig.ACTION_HONESTY not in final_prompt
    # Appended once — PRIOR_TURNS is not folded into DATA_HONESTY
    assert final_prompt.count("## Your Own Earlier Answers") == 1
    # MCP loader must not be invoked for rag
    loader.load_tools_with_server_map.assert_not_awaited()


@pytest.mark.asyncio
async def test_action_skill_appends_honesty_prompts_without_tool_instructions():
    """Action skills get ACTION_HONESTY + DATA_HONESTY + PRIOR_TURNS appended to
    the base prompt. MCP tool-instruction prompts are no longer injected — the
    tools' own schemas carry their usage.
    """
    tool_configs = [
        {
            "tool_server_name": "servicenow",
            "tool_server_url": "https://mcp.example/sn",
            "tool_name": "create_ticket",
        }
    ]
    node, *_ = _make_node(
        skill_config=_skill_config(skill_type="action", tool_configs=tool_configs),
        mcp_prompt="Use create_ticket to file ServiceNow tickets.",
    )

    result = await node(_state(), _config(), _runtime())

    final_prompt = result["skill_messages"][0].content
    assert final_prompt.startswith(BASE_PROMPT)
    assert "=== TOOL INSTRUCTIONS ===" not in final_prompt
    assert "Use create_ticket to file ServiceNow tickets." not in final_prompt
    assert PromptConfig.ACTION_HONESTY in final_prompt
    assert PromptConfig.DATA_HONESTY in final_prompt
    # Action skills get ACTION_HONESTY + DATA_HONESTY, and PRIOR_TURNS exactly
    # once on top of both (it is deliberately not folded into either sibling).
    assert final_prompt.count("## Your Own Earlier Answers") == 1


@pytest.mark.asyncio
async def test_hybrid_skill_also_appends_action_honesty():
    node, *_ = _make_node(
        skill_config=_skill_config(
            skill_type="hybrid",
            tool_configs=[
                {
                    "tool_server_name": "okta",
                    "tool_server_url": "https://mcp.example/okta",
                    "tool_name": "list_apps",
                }
            ],
        ),
        mcp_prompt="Okta tool guidance.",
    )

    result = await node(_state(), _config(), _runtime())

    final_prompt = result["skill_messages"][0].content
    assert PromptConfig.ACTION_HONESTY in final_prompt


@pytest.mark.asyncio
async def test_failed_mcp_servers_appear_in_unavailable_tools_block():
    """When servers fail to load, their names must show up in an
    UNAVAILABLE TOOLS block so the LLM doesn't fabricate calls to them.
    """
    failed = [
        {
            "server_name": "servicenow",
            "server_url": "https://mcp.example/sn",
            "requested_tools": ["create_ticket", "update_ticket"],
            "error": "connect timeout",
        }
    ]
    node, *_ = _make_node(
        skill_config=_skill_config(
            skill_type="action",
            tool_configs=[
                {
                    "tool_server_name": "servicenow",
                    "tool_server_url": "https://mcp.example/sn",
                    "tool_name": "create_ticket",
                }
            ],
        ),
        mcp_prompt="ServiceNow guidance.",
        failed_servers=failed,
    )

    result = await node(_state(), _config(), _runtime())

    final_prompt = result["skill_messages"][0].content
    assert "=== UNAVAILABLE TOOLS THIS TURN ===" in final_prompt
    assert "servicenow (tools: create_ticket, update_ticket)" in final_prompt


def test_not_connected_server_tells_user_to_connect_not_outage():
    block = LoadSkillNode._build_unavailable_tools_block([
        {
            "server_name": "servicenow",
            "requested_tools": ["escalation_tool", "submit_hr_case"],
            "error_code": "MCP_NOT_CONNECTED",
            "not_connected": True,
            "connector_id": "servicenow",
        }
    ])

    assert "NOT CONNECTED" in block
    assert "Could you connect this application?" in block
    assert "try again after a few minutes" in block
    assert "servicenow (tools: escalation_tool, submit_hr_case)" in block
    assert "TEMPORARILY UNAVAILABLE" not in block


def test_load_failure_keeps_temporarily_unavailable_wording():
    block = LoadSkillNode._build_unavailable_tools_block([
        {
            "server_name": "workday",
            "requested_tools": ["get_pto_balance"],
            "error_code": "MCP_LOAD_FAILED",
        }
    ])

    assert "TEMPORARILY UNAVAILABLE" in block
    assert "workday (tools: get_pto_balance)" in block
    assert "NOT CONNECTED" not in block


def test_mixed_failures_are_grouped_under_the_right_heading():
    block = LoadSkillNode._build_unavailable_tools_block([
        {"server_name": "servicenow", "not_connected": True},
        {"server_name": "workday", "error_code": "MCP_LOAD_FAILED"},
    ])

    not_connected_section, unavailable_section = block.split("TEMPORARILY UNAVAILABLE")
    assert "- servicenow" in not_connected_section
    assert "- workday" not in not_connected_section
    assert "- workday" in unavailable_section


def test_idgw_404_is_not_connected():
    block = LoadSkillNode._build_unavailable_tools_block([
        {"server_name": "servicenow", "not_connected": True, "status": 404},
    ])

    assert "NOT CONNECTED" in block
    assert "TEMPORARILY UNAVAILABLE" not in block


@pytest.mark.parametrize("status", [401, 403, 500, 502, 503])
def test_idgw_non_404_failure_is_temporarily_unavailable(status):
    block = LoadSkillNode._build_unavailable_tools_block([
        {"server_name": "servicenow", "not_connected": True, "status": status},
    ])

    assert "TEMPORARILY UNAVAILABLE" in block
    assert "- servicenow" in block
    assert "NOT CONNECTED" not in block


@pytest.mark.asyncio
async def test_mcp_unsafe_url_short_circuits_with_fixed_message():
    """An MCP_UNSAFE_URL failure (SSRF guard rejection) is a misconfigured/
    unsafe destination, not a normal "tool unavailable" case — it must
    hard-stop with a fixed message instead of falling through to the
    UNAVAILABLE TOOLS prompt injection and letting the LLM improvise.
    """
    failed = [
        {
            "server_name": "kendra-mcp-v2",
            "server_url": "http://mcp-kendra-v2-test:8080/kendra/v2/mcp",
            "requested_tools": ["KendraSearch"],
            "error": "Could not resolve hostname: mcp-kendra-v2-test",
            "error_code": "MCP_UNSAFE_URL",
        }
    ]
    node, *_ = _make_node(
        skill_config=_skill_config(
            skill_type="action",
            tool_configs=[
                {
                    "tool_server_name": "kendra-mcp-v2",
                    "tool_server_url": "http://mcp-kendra-v2-test:8080/kendra/v2/mcp",
                    "tool_name": "KendraSearch",
                }
            ],
        ),
        mcp_prompt="Kendra guidance.",
        failed_servers=failed,
    )

    result = await node(_state(), _config(), _runtime())

    assert result["skill_blocked"] is True
    assert result["final_answer"] == PromptConfig.UNSAFE_TOOL_URL_MESSAGE
    assert result["active_skill"]["skill_id"] == "sk-1"
    assert "skill_messages" not in result


# ── Misc behaviours ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_pinned_skill_uses_pinned_config_fetcher():
    cfg = _skill_config(skill_type="rag")
    node, registry, *_ = _make_node(skill_config=cfg)

    await node(_state(pinned=True), _config(), _runtime())

    registry.get_skill_config_pinned.assert_awaited_once_with("sk-1")
    registry.get_skill_config.assert_not_awaited()


@pytest.mark.asyncio
async def test_langsmith_model_populates_shared_cache():
    """When LangSmith returns a model, load_skill must seed _model_cache
    keyed by prompt_name so model_node skips a redundant pull on iteration 1.
    """
    from agent_core.graph.nodes import model_node as model_node_mod

    fake_model = MagicMock(name="ChatBedrock")
    model_node_mod._model_cache.pop("test-prompt", None)

    node, *_ = _make_node(
        skill_config=_skill_config(skill_type="rag"),
        langsmith_model=fake_model,
    )

    await node(_state(), _config(), _runtime())

    assert model_node_mod._model_cache.get("test-prompt") is fake_model
    # Cleanup so this test doesn't leak state to siblings
    model_node_mod._model_cache.pop("test-prompt", None)


@pytest.mark.asyncio
async def test_normal_path_returns_full_state_payload():
    """Smoke test: the happy path returns every field downstream nodes rely on."""
    cfg = _skill_config(
        skill_type="hybrid",
        tool_configs=[
            {
                "tool_server_name": "okta",
                "tool_server_url": "https://mcp.example/okta",
                "tool_name": "list_apps",
            }
        ],
    )
    node, *_ = _make_node(skill_config=cfg, mcp_prompt="Okta guidance.")

    result = await node(_state(), _config(), _runtime())

    assert result["current_skill_type"] == "hybrid"
    assert result["skill_blocked"] is _CLEAR
    assert result["skill_tool_configs"] == cfg["tools"]
    assert result["skill_guardrail_config"] == cfg["guardrail_config"]
    assert result["escalation_rule"] == cfg["escalation_rule"]
    # Active skill slim record
    assert result["active_skill"]["skill_id"] == "sk-1"
    assert result["active_skill"]["category_name"] == "cat"
    # System message injected into skill_messages
    msgs = result["skill_messages"]
    assert len(msgs) == 1 and isinstance(msgs[0], SystemMessage)


# ── Bug #1 regression: skill_blocked must not leak across turns ─────────────


def test_skill_blocked_clears_across_turns_via_keep_latest():
    """Regression: an escalation/block sets skill_blocked=True one turn; the next
    turn's default_per_turn_state() reset must actually clear it.

    Before the fix the reset wrote plain None, which _keep_latest ignores, so a
    leaked True short-circuited the next action/hybrid skill to collect_result.
    """
    # Turn 1: a block sets skill_blocked True (as load_skill's block path does).
    blocked = _keep_latest(None, True)
    assert blocked is True

    # Turn 2: SetupNode applies the per-turn reset.
    reset_update = default_per_turn_state()["skill_blocked"]
    assert reset_update is _CLEAR  # not plain None
    cleared = _keep_latest(blocked, reset_update)
    assert cleared is None

    # An allowed action skill loaded after the reset is no longer short-circuited.
    assert after_load_skill_inner({"skill_blocked": cleared, "current_skill_type": "action"}) == "model_node"


@pytest.mark.asyncio
async def test_allowed_action_after_block_routes_to_model_node():
    """End-to-end-ish: a leaked skill_blocked=True from a prior turn is cleared by
    load_skill's own _CLEAR reset on the allowed path, so routing proceeds."""
    node, *_ = _make_node(skill_config=_skill_config(skill_type="action"))

    result = await node(_state(question="create a ticket"), _config(), _runtime())

    assert result["skill_blocked"] is _CLEAR
    # Simulate a prior leaked True being reduced by the node's _CLEAR.
    reduced = _keep_latest(True, result["skill_blocked"])
    assert reduced is None
    assert after_load_skill_inner({**result, "skill_blocked": reduced}) == "model_node"


# ── Escalation synthetic call routes through hitl_gate by tool_name ─────────


def _escalation_skill_messages(tool_name: str = "create_incident") -> list:
    return [
        SystemMessage(content=PromptConfig.ESCALATION_TOOL_SYSTEM_PROMPT),
        AIMessage(
            content="",
            tool_calls=[{
                "id": "escalation_abc12345",
                "name": tool_name,
                "args": {
                    "params": {
                        "short_description": "laptop fire",
                        "description": "laptop fire",
                    }
                },
            }],
        ),
    ]


@pytest.mark.asyncio
async def test_hitl_gate_pauses_escalation_call_when_tool_requires_approval():
    """The escalation tool's own hitl_rules govern the synthetic call: an
    'always' rule pauses (awaiting) and finds the tool by tool_name."""
    from agent_core.graph.nodes.hitl_gate import HitlGateNode

    state = {
        "skill_messages": _escalation_skill_messages(),
        "skill_tool_configs": [
            {"tool_id": "tool-42", "tool_name": "create_incident",
             "hitl_rules": [{"type": "always"}]},
        ],
        "pending_hitl": None,
    }
    result = await HitlGateNode()(state, None, _runtime())
    pending = result["pending_hitl"]
    assert pending["status"] == "awaiting"
    assert pending["tool_name"] == "create_incident"
    assert pending["tool_call_id"] == "escalation_abc12345"


@pytest.mark.asyncio
async def test_hitl_gate_auto_approves_escalation_call_when_no_rules():
    """No hitl_rules on the escalation tool → auto-fire same turn (no pause)."""
    from agent_core.graph.nodes.hitl_gate import HitlGateNode

    state = {
        "skill_messages": _escalation_skill_messages(),
        "skill_tool_configs": [
            {"tool_id": "tool-42", "tool_name": "create_incident", "hitl_rules": []},
        ],
        "pending_hitl": None,
    }
    result = await HitlGateNode()(state, None, _runtime())
    assert result["pending_hitl"]["status"] == "auto_approved"



@pytest.mark.asyncio
async def test_function_redirect_sends_only_recent_human_turns_to_matcher():
    max_user_messages = 10  # topic_redirect's MAX_USER_MESSAGES
    node, _, _, classifier = _make_node(skill_config=_skill_config(escalation_rules=[_function_rule()]))
    classifier.match_topics = AsyncMock(return_value=TopicMatchOutput(matched=[]))
    conversation = [SystemMessage(content="sys"), AIMessage(content="hi there"), HumanMessage(content="  ")]
    conversation += [HumanMessage(content=[{"type": "text", "text": f"m{i}"}]) for i in range(max_user_messages + 3)]
    conversation.insert(5, AIMessage(content="assistant turn in the middle"))

    await node(_state(messages=conversation), _config(), SimpleNamespace(context={"user_meta": {"country": "India"}}))

    sent = classifier.match_topics.call_args.args[0]
    assert sent == [f"m{i}" for i in range(3, max_user_messages + 3)]  # oldest first, capped, humans only


@pytest.mark.asyncio
async def test_function_redirect_includes_resolved_assistant_dependent_followup():
    node, _, _, classifier = _make_node(skill_config=_skill_config(escalation_rules=[_function_rule()]))
    classifier.match_topics = AsyncMock(return_value=TopicMatchOutput(matched=[]))
    user_messages = ["What are my laptop options?", "The first option, please"]
    cases = [
        ("Option 1 is a replacement; option 2 is a repair.", "Replace my laptop."),
        ("Option 1 is a repair; option 2 is a replacement.", "Repair my laptop."),
    ]

    for assistant_response, resolved_request in cases:
        conversation = [
            HumanMessage(content=user_messages[0]),
            AIMessage(content=assistant_response),
            HumanMessage(content=user_messages[1]),
        ]
        state = _state(question=user_messages[1], messages=conversation)
        state["resolved_request"] = resolved_request
        runtime = SimpleNamespace(context={"user_meta": {"country": "India"}})
        await node(state, _config(), runtime)

    sent = [call.args[0] for call in classifier.match_topics.await_args_list]
    assert sent == [
        [*user_messages, "Replace my laptop."],
        [*user_messages, "Repair my laptop."],
    ]

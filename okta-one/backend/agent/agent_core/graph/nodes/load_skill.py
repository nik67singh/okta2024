"""
Load Skill Node - Lazy-loads everything needed to execute the selected skill.

Responsibilities:
  1. Fetch full skill config from DB via SkillRegistry (agent_config_view)
  2. Run TopicClassifier (LLM) over user input vs escalation_rule.rules (block + escalate)
     - "blocked"     → short-circuit with TOPIC_BLOCKED_MESSAGE
     - "escalation"  → short-circuit with TOPIC_ESCALATION_MESSAGE
                       (HITL primitive owns ticket/handoff flows now)
     - "allowed"     → continue
    Then evaluate allowlisted escalation_function rules (topic_redirect).
  3. Load system prompt AND model from LangSmith via SkillLoader
     - LangSmith model is the PRIMARY LLM source
     - Default LLM is the FALLBACK (used only if LangSmith has no model)
  4. Write current_skill_type to state (drives after_load_skill routing)
  5. For action/hybrid skills: connect to MCP servers and get tools
     - For rag skills: skip MCP entirely (no tools needed)
  6. Store guardrail_config, pii_policy, escalation_rule in state
  7. Apply PII masking to the user question and reasoner query (per-skill policy)
  8. Inject system prompt as first message

Injected: SkillRegistry, SkillLoader, TopicClassifier (optional)
"""
import json
import random
import time
import uuid
from datetime import date, datetime, timezone
from observability import get_logger, set_skill_context, ensure_request_context
from typing import Optional

from langchain_core.messages import SystemMessage, AIMessage
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime
from agent_core.graph.state import AgentState, UserContext, _CLEAR
from agent_core.services.skills.registry import SkillRegistry
from agent_core.services.skills.loader import SkillLoader
from agent_core.services.skills.skill_query_tool import split_response_disclaimer
from agent_core.services.skills.topic_classifier import TopicClassifier, find_escalation_rule
from agent_core.services.status import push_thinking_step, THINKING_MESSAGE_ID
from agent_core.services.prompts import PromptService
from agent_core.services.tools.ask_user import skill_supports_ask_user
from agent_core.services.tools.escalation_tools import ESCALATION_FUNCTIONS
from agent_core.services.tools.tool_auth import is_user_not_connected, with_category_token
from agent_core.core.prompt_config import PromptConfig

logger = get_logger(__name__)


# Randomized variants for escalation/handoff labels. Semantic-carrying strings
# ("I can't assist with that topic", "I detected sensitive information") stay
# hardcoded — those signal a specific policy state to the user.
_TICKET_FILE_VARIANTS = [
    "Filing a support ticket for you",
    "Opening a support ticket on your behalf",
    "Logging this as a support ticket",
    "Creating a ticket to track this",
    "Filing this with support so someone follows up",
    "Recording this as a support ticket",
    "Submitting a ticket to get this handled",
    "Getting a support ticket started",
    "Cutting a ticket for this",
    "Raising a support ticket for the team",
]

_HUMAN_HANDOFF_VARIANTS = [
    "This needs a human expert — preparing to hand off",
    "Handing this off to a human expert...",
    "Escalating to a human — this needs specialist attention",
    "Routing this to a person who can help further...",
    "Transferring to a human expert...",
    "Setting up a handoff to a specialist...",
    "This one calls for a human — preparing the handoff",
    "Passing this along to a human agent...",
    "Getting a specialist involved on this one...",
    "Looping in a human expert to take it from here...",
]


class LoadSkillNode:
    def __init__(
        self,
        registry: SkillRegistry,
        loader: SkillLoader,
        guardrails=None,
        topic_classifier: Optional[TopicClassifier] = None,
    ):
        self.registry = registry
        self.loader = loader
        self.guardrails = guardrails
        # TopicClassifier is optional for dependency injection in tests;
        # production callers omit it and a default instance is created.
        self.topic_classifier = topic_classifier or TopicClassifier()

    async def __call__(
        self,
        state: AgentState,
        config: Optional[RunnableConfig] = None,
        runtime: Optional[Runtime[UserContext]] = None,
    ) -> dict:
        logger.debug("LoadSkillNode started")
        ensure_request_context(state)
        agent_name = state.get("agent_name")
        skill_name = state["router_result"].get("skill_name", "")
        _skill_start_ms = time.time() * 1000

        # Use the per-branch message_id injected via Send payload so each
        # parallel skill execution emits to its own UI card on the client.
        _mid = state.get("_thinking_message_id")
        message_id = _mid if isinstance(_mid, str) else THINKING_MESSAGE_ID

        skill_id = state["router_result"]["skill_id"]

        # access_token from config["configurable"] under the "__"-prefixed key
        # ("__access_token") so it is excluded from LangSmith trace metadata.
        # ref_id stays in runtime.context (non-sensitive user identifier)
        access_token = (config or {}).get("configurable", {}).get("__access_token")
        ref_id = runtime.context.get("ref_id") if runtime and runtime.context else None
        user_context = None
        if access_token and ref_id:
            user_context = {
                "access_token": access_token,
                "ref_id": ref_id,
                "skill_id": str(skill_id),
            }
            logger.info("Extracted user_context for MCP auth", has_user_context=True)
        elif not access_token:
            logger.warning("No access_token in config.configurable - okta_bearer auth will fail")
        else:
            logger.warning("access_token found but ref_id missing - ServiceNow IDGW requires both")
        user_context = with_category_token(
            user_context, config, access_token=access_token, ref_id=ref_id, skill_id=str(skill_id)
        )

        # 1. Full config from DB
        pinned_skill_ids = state.get("_pinned_skill_ids") or []
        if pinned_skill_ids:
            skill_config = await self.registry.get_skill_config_pinned(skill_id)
        else:
            skill_config = await self.registry.get_skill_config(skill_id)
        logger.debug(f"Loaded config for skill={skill_config.get('skill_name', skill_id)}")

        logger.info(
            "domain_agent_routed",
            event_id=str(uuid.uuid4()),
            event_type="domain_agent_routed",
            event_timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            tags="business",
            payload={
                "skill_id": str(skill_id),
                "skill_name": skill_config.get("skill_name", skill_name),
                "category_name": skill_config.get("category_name", ""),
            },
        )

        # 1b. Topic classification — BEFORE any LLM/MCP work for this skill.
        #     Single LLM call (follow-up LLM, Nova 2 Lite) classifies the user input against
        #     this skill's block rules + escalation rules. Skipped when
        #     escalation_rule has no rules, so most skills pay zero cost here.
        #
        #     All policy lives in escalation_rule.rules:
        #       type="escalation_message" → refuse with optional custom message
        #       type="escalation_tool"    → hand off via tool or canned message
        guardrail_config = skill_config.get("guardrail_config") or {}
        escalation_rule = skill_config.get("escalation_rule") or {}
        all_rules: list = []
        if isinstance(escalation_rule, dict):
            all_rules = escalation_rule.get("rules") or []

        all_rules = [rule for rule in all_rules if self._rule_is_active(rule)]
        # Postprocess's output topic check reads escalation_rule from state, so
        # hand it only the active rules — otherwise expired ones still fire there.
        active_escalation_rule = skill_config.get("escalation_rule")
        if isinstance(active_escalation_rule, dict):
            active_escalation_rule = {**active_escalation_rule, "rules": all_rules}
        function_rules = [rule for rule in all_rules if rule.get("type") == "escalation_function"]
        block_rules = [r for r in all_rules if r.get("type") == "escalation_message"]
        escalation_rules_list = [r for r in all_rules if r.get("type") not in ("escalation_message", "escalation_function")]

        # Flatten all block rule topics into a single list for the classifier.
        blocked_topics = [t for r in block_rules for t in (r.get("topics") or [])]

        # Mapping used after classification to retrieve the custom message.
        # Multiple block rules may share a topic string — first match wins.
        _topic_to_block_rule: dict[str, dict] = {}
        for rule in block_rules:
            for topic in (rule.get("topics") or []):
                key = str(topic).strip().lower()
                if key:
                    _topic_to_block_rule.setdefault(key, rule)

        actual_skill_name = skill_config.get("skill_name", skill_name)
        slim_active_skill = {
            "skill_id": skill_config.get("skill_id", ""),
            "skill_name": actual_skill_name,
            "skill_description": skill_config.get("skill_description", ""),
            "category_name": skill_config.get("category_name", ""),
            "system_prompt_name": skill_config.get("system_prompt_name"),
        }

        classification = await self.topic_classifier.classify(
            question=state.get("question", ""),
            blocked_topics=blocked_topics,
            escalation_rules=escalation_rules_list,
        )
        category = classification.get("category", "allowed")

        if category == "blocked":
            matched_topic = classification.get("matched_topic") or ""
            matched_block_rule = _topic_to_block_rule.get(matched_topic.strip().lower())
            blocked_message = (
                (matched_block_rule or {}).get("message")
                or PromptConfig.TOPIC_BLOCKED_MESSAGE
            )
            logger.info(
                "Skill blocked by topic classifier",
                event_type="topic_blocked",
                skill_name=actual_skill_name,
                matched_topic=matched_topic or "this topic",
                reason=classification.get("reason", ""),
                has_custom_message=bool((matched_block_rule or {}).get("message")),
            )
            push_thinking_step("load_skill", "I can't assist with that topic", message_id=message_id)
            return {
                "skill_blocked": True,
                "active_skill": slim_active_skill,
                "final_answer": blocked_message,
                # Always reset on the way out — the action is consumed.
                "subgraph_entry_action": "fresh",
                "_skill_start_ms": _skill_start_ms,
            }

        if category == "escalation":
            matched_rule = find_escalation_rule(
                escalation_rules_list, classification.get("matched_rule")
            )
            logger.info(
                "Skill escalation triggered",
                event_type="topic_escalation",
                skill_name=actual_skill_name,
                matched_rule=(matched_rule or {}).get("name"),
                matched_topic=classification.get("matched_topic"),
                reason=classification.get("reason", ""),
            )

            # If the rule wires a tool, fire it deterministically through the
            # normal hitl_gate → execute_tool → model_node route (the tool's own
            # hitl_rules govern auto-fire vs. pause). We do this by injecting a
            # synthetic AIMessage tool_call — the model never decided to call it.
            # When no tool is wired (or it can't be resolved), fall back to the
            # canned hand-off message below.
            # Use the reasoner's per-skill query when present, then any
            # clarification-resolved augmented question, falling back to the
            # raw outer question. Without this fallback chain a multi-intent
            # turn would file the entire user question as the ticket
            # description (regression caught in the trip-to-India trace).
            _sq = state.get("_reasoner_skill_query")
            escalation_text = (
                (_sq if isinstance(_sq, str) else None)
                or state.get("resolved_request")
                or state.get("question", "")
            )
            escalation_tool_call = await self._build_escalation_tool_call(
                matched_rule=matched_rule,
                skill_config=skill_config,
                question=escalation_text,
            )
            if escalation_tool_call is not None:
                tool_cfg, synthetic_call, system_prompt = escalation_tool_call
                push_thinking_step(
                    "load_skill",
                    random.choice(_TICKET_FILE_VARIANTS),
                    message_id=message_id,
                )
                # Escalation path is deterministic: hitl_gate → execute_tool
                # runs the synthetic call, then model_node reports the outcome.
                # Bind ONLY the escalation tool so the LLM cannot wander off
                # into KendraSearch / other skill tools and drown the success
                # message in policy text (caught by trace 019ecfee — Kota
                # ticket was created, but 4 follow-on KendraSearches caused
                # the LLM to synthesise "I wasn't able to file the ticket").
                # The system prompt already says "Do NOT call the tool again";
                # the empty bound list at model_node (set via the
                # ``_escalation_synthetic`` marker on active_skill) is
                # belt-and-braces against prompt drift.
                escalation_active_skill = {
                    **slim_active_skill,
                    "_escalation_synthetic": True,
                }
                return {
                    "active_skill": escalation_active_skill,
                    "a2a_config": _CLEAR,
                    "current_skill_type": "action",
                    "skill_blocked": _CLEAR,
                    "skill_tool_configs": [tool_cfg],
                    "escalation_rule": active_escalation_rule,
                    "skill_guardrail_config": skill_config.get("guardrail_config"),
                    "pii_policy": skill_config.get("pii_policy"),
                    # Leading SystemMessage triggers full-replacement in the
                    # _skill_messages_reducer; the AIMessage carries the call.
                    "skill_messages": [
                        SystemMessage(content=system_prompt),
                        AIMessage(content="", tool_calls=[synthetic_call]),
                    ],
                    "subgraph_entry_action": "fresh",
                    "_skill_start_ms": _skill_start_ms,
                }

            push_thinking_step(
                "load_skill",
                random.choice(_HUMAN_HANDOFF_VARIANTS),
                message_id=message_id,
            )
            return {
                "skill_blocked": True,
                "active_skill": slim_active_skill,
                "final_answer": PromptConfig.TOPIC_ESCALATION_MESSAGE,
                "subgraph_entry_action": "fresh",
                "_skill_start_ms": _skill_start_ms,
            }

        for rule in function_rules:
            function = ESCALATION_FUNCTIONS.get(rule.get("function_name"))
            if function is None:
                logger.warning("Unknown escalation function", function_name=rule.get("function_name"))
                continue
            try:
                message = await function(
                    rule.get("function_params"),
                    conversation=state.get("messages") or [],
                    user_meta=runtime.context.get("user_meta") if runtime and runtime.context else None,
                    topic_classifier=self.topic_classifier,
                    resolved_request=state.get("resolved_request"),
                )
            except Exception:
                logger.warning("Escalation function failed; continuing skill", exc_info=True,
                               rule_name=rule.get("name"))
                continue
            if message is not None:
                logger.info("Skill redirected by escalation function", event_type="topic_redirect",
                            skill_name=actual_skill_name, rule_name=rule.get("name"))
                push_thinking_step("load_skill", "I can't assist with that topic", message_id=message_id)
                return {
                    "skill_blocked": True,
                    "active_skill": slim_active_skill,
                    "final_answer": message,
                    "subgraph_entry_action": "fresh",
                    "_skill_start_ms": _skill_start_ms,
                }

        # 2. Apply PII masking (per-skill policy) to every text sent downstream:
        #    the question and, on the reasoner path, the composed query
        #    (query + queries + context) that model_node / a2a_node prefer over it.
        question = state.get("question", "")
        pii_policy = (skill_config.get("guardrail_config") or {}).get("pii_policy", "allow")
        pii_entities = (skill_config.get("guardrail_config") or {}).get("pii_entities")
        masked_fields: dict[str, str] = {}

        if pii_policy != "allow" and self.guardrails:
            for field in ("question", "_reasoner_skill_query"):
                text = state.get(field)
                if not isinstance(text, str) or not text:
                    continue
                pii_result = await self.guardrails.check_pii(text, pii_policy, pii_entities)
                if not pii_result.passed:
                    # policy="block" — PII in user input, reject
                    blocked_msg = PromptConfig.PII_BLOCKED_MESSAGE
                    logger.warning("PII detected in input — blocking", event_type="input_pii_blocked")
                    push_thinking_step("load_skill", "I detected sensitive information in the request", message_id=message_id)
                    return {
                        "skill_blocked": True,
                        "active_skill": skill_config,
                        "final_answer": blocked_msg,
                        "subgraph_entry_action": "fresh",
                        "_skill_start_ms": _skill_start_ms,
                    }
                if pii_result.modified_content:
                    masked_fields[field] = pii_result.modified_content
                    logger.info(f"PII masked in {field} ({len(text)} -> {len(pii_result.modified_content)} chars)")

        if skill_config.get("skill_type") == "a2a":
            return {
                "active_skill": slim_active_skill,
                "current_skill_type": "a2a",
                "a2a_config": skill_config.get("a2a_config"),
                "question": question,
                **masked_fields,
                # [] clears a prior skill's messages so collect_result only sees this
                # skill's answer. The remote conversation lives in a2a_contexts instead.
                "skill_messages": [],
                "skill_tool_configs": _CLEAR,
                "skill_blocked": _CLEAR,
                "final_answer": "",
                "skill_status": _CLEAR,
                "pending_hitl": {},
                "pii_policy": pii_policy,
                "skill_guardrail_config": guardrail_config,
                "escalation_rule": escalation_rule,
                "subgraph_entry_action": "fresh",
                "_skill_start_ms": _skill_start_ms,
            }

        # 3. Determine skill_type (drives routing after this node)
        skill_type = skill_config.get("skill_type", "hybrid")
        logger.debug(f"Skill type: {skill_type}")

        category_name = skill_config.get("category_name", "")

        # ── Update structured-logging context with skill info ──
        set_skill_context(
            skill_id=skill_config.get("skill_id", ""),
            skill_name=skill_config.get("skill_name", ""),
            skill_type=skill_type,
            category_name=category_name,
        )

        # 3. System prompt from LangSmith
        #    NOTE: We only fetch the system prompt here, NOT the LLM object.
        #    Live LLM/tool objects (ChatBedrock, MCP clients) cannot be pickled
        #    by LangGraph's checkpointer. Instead we store the prompt_name in state
        #    and model_node recreates the LLM lazily on each iteration.
        prompt_name = self._derive_prompt_name(agent_name, skill_config)
        system_prompt, langsmith_model = await self.loader.load_prompt_with_model(prompt_name)
        # A trailing `## Response Disclaimer` section is for postprocess to
        # append verbatim, not an instruction: cut it out before the model sees
        # it (BTGAI-4126). Split before the honesty/tool blocks are appended.
        system_prompt, response_disclaimer = split_response_disclaimer(system_prompt)

        # Bind system_prompt_name now that it's resolved so all downstream logs carry it.
        set_skill_context(system_prompt_name=prompt_name)

        has_langsmith_model = langsmith_model is not None
        if has_langsmith_model:
            # Populate the shared model cache so model_node doesn't re-pull the
            # same prompt on its first iteration. Keyed by prompt_name only —
            # contains no auth material.
            from agent_core.graph.nodes.model_node import _model_cache
            _model_cache[prompt_name] = langsmith_model
            logger.debug(f"LangSmith prompt has model override: {type(langsmith_model).__name__}")
        else:
            logger.debug("No model in LangSmith chain — model_node will use default LLM")

        # 5. MCP tools — skip entirely for rag-only skills
        action_tools: list = []
        failed_servers: list[dict] = []

        if skill_type == "rag":
            logger.debug("Skill type is 'rag' — skipping MCP tool loading")
            # RAG skills still cite retrieved context, so they need the
            # data-honesty guardrail even though they have no action tools.
            # PRIOR_TURNS stops the model re-auditing figures/URLs it cited in
            # earlier turns, whose source documents are no longer in context.
            system_prompt += PromptConfig.DATA_HONESTY + PromptConfig.PRIOR_TURNS
        else:
            # action or hybrid: connect to MCP and load tools
            tool_configs = skill_config.get("tools", [])

            # 5a. Attach honesty prompts: ACTION_HONESTY covers tool-call
            # results, DATA_HONESTY covers retrieved RAG/Kendra context —
            # hybrid skills can fabricate either kind of value. PRIOR_TURNS
            # scopes both to first-time claims so the model doesn't disown its
            # own earlier answers once their evidence has aged out of context.
            system_prompt += PromptConfig.ACTION_HONESTY + PromptConfig.DATA_HONESTY + PromptConfig.PRIOR_TURNS  # honesty prompt goes after instructions so LLM doesn't omit tools when it forgets the instructions

            # 5b. Connect to MCP servers and fetch tools (LAZY)
            action_tools, _, failed_servers = await self.loader.load_tools_with_server_map(
                tool_configs,
                access_token=access_token,
                user_context=user_context,
            )
            logger.debug(
                f"Loaded {len(action_tools)} action tools; "
                f"{len(failed_servers)} server(s) failed"
            )

            # 5c. An MCP_UNSAFE_URL failure means a tool_server_url failed SSRF
            # validation — a misconfigured/unsafe destination, not a normal
            # "tool unavailable" case. Hard-stop with a fixed message instead
            # of letting the LLM improvise an answer with no indication of
            # the underlying issue (mirrors the topic-blocked short-circuit
            # above — skip retrieval_executor/model_node entirely).
            if any(s.get("error_code") == "MCP_UNSAFE_URL" for s in failed_servers):
                push_thinking_step("load_skill", "I hit an issue reaching a tool server", message_id=message_id)
                return {
                    "skill_blocked": True,
                    "active_skill": slim_active_skill,
                    "final_answer": PromptConfig.UNSAFE_TOOL_URL_MESSAGE,
                    "subgraph_entry_action": "fresh",
                    "_skill_start_ms": _skill_start_ms,
                }

            # 5d. If any (other) MCP server failed, tell the LLM up-front. The TOOL
            #     INSTRUCTIONS block above may still describe tools that no
            #     longer exist in this turn's bound toolset — without this the
            #     model dutifully tries to call them and fabricates results
            #     when the call never happens.
            unavailable_block = self._build_unavailable_tools_block(failed_servers)
            if unavailable_block:
                system_prompt += unavailable_block
                logger.info(
                    "Surfaced failed MCP servers to LLM",
                    event_type="mcp_servers_failed",
                    skill_name=actual_skill_name,
                    failed_count=len(failed_servers),
                    failed_servers=[s.get("server_name") for s in failed_servers],
                )

        # 5d. ask_user guidance for skills with a HITL-gated tool, matching
        #     model_node's binding gate. Advertising the tool when it isn't bound
        #     would invite phantom ask_user calls.
        if skill_supports_ask_user(skill_config.get("tools")):
            system_prompt += PromptConfig.ASK_USER_GUIDANCE

        logger.info(
            "Skill execution start",
            event_type="skill_execution_start",
            skill_id=skill_config.get("skill_id", ""),
            skill_name=skill_config.get("skill_name", ""),
            category_name=category_name,
            skill_type=skill_type,
            system_prompt_name=prompt_name,
            tool_count=len(action_tools),
            langsmith_model=has_langsmith_model,
        )

        # Store tool configs (serializable) instead of live tool objects.
        # model_node will reconnect to MCP servers and recreate tools on first iteration.
        # Always include all tool configs — retrieval_executor needs Kendra config
        # even for RAG skills (MCP connection is already skipped above for RAG).
        tool_configs = skill_config.get("tools", [])


        result = {
            "a2a_config": _CLEAR,
            "active_skill": {
                "skill_id": skill_config.get("skill_id", ""),
                "skill_name": skill_config.get("skill_name", ""),
                "skill_description": skill_config.get("skill_description", ""),
                "category_name": category_name,
                "system_prompt_name": skill_config.get("system_prompt_name"),
                "response_disclaimer": response_disclaimer,
            },
            "current_skill_type": skill_type,
            # Serializable references — model_node recreates live objects from these.
            # NEVER store live LLM/MCP objects in state (breaks checkpointing).
            "skill_tool_configs": tool_configs if tool_configs else _CLEAR,
            "skill_blocked": _CLEAR,  # reset from any prior blocked skill (_CLEAR: _keep_latest ignores None)
            # Guardrail fields — read by hitl_gate and postprocess
            "pii_policy": skill_config.get("pii_policy"),
            "escalation_rule": active_escalation_rule,
            "skill_guardrail_config": skill_config.get("guardrail_config"),

            # Inject system prompt into the private skill_messages channel.
            # This channel is NOT shared with outer AgentState.messages so
            # skill-internal messages never pollute the outer history.
            "skill_messages": [
                SystemMessage(content=system_prompt),
            ],
            # Reset on every fresh load — the action is consumed by entering
            # this node, so re-entries default back to "fresh" automatically.
            "subgraph_entry_action": "fresh",
            "_skill_start_ms": _skill_start_ms,
        }

        # If PII was masked, overwrite the question / reasoner query so
        # downstream nodes (model_node, retrieval_executor) never see raw PII.
        result.update(masked_fields)
        return result

    @staticmethod
    def _rule_is_active(rule: dict) -> bool:
        active_until = rule.get("active_until")
        if active_until is None:
            return True
        try:
            return date.fromisoformat(active_until) >= datetime.now(timezone.utc).date()
        except (TypeError, ValueError):
            logger.warning("Skipping escalation rule with invalid active_until", rule_name=rule.get("name"))
            return False

    # ── Escalation tool-firing ─────────────────────────────────────────────

    async def _build_escalation_tool_call(
        self,
        matched_rule: Optional[dict],
        skill_config: dict,
        question: str,
    ) -> Optional[tuple[dict, dict, str]]:
        """Resolve an escalation rule's tool and build a synthetic tool call.

        Returns ``(tool_cfg, synthetic_call, system_prompt)`` when the rule
        wires a resolvable tool, else ``None`` (caller falls back to the canned
        hand-off message). Never raises — any resolution error returns ``None``
        so a guardrail/DB hiccup degrades to the hand-off rather than failing
        the user.

        - ``tool_cfg``: the resolved tool config with rule + tool injected_params
          merged (rule wins on collisions), to be merged into skill_tool_configs.
        - ``synthetic_call``: an AIMessage.tool_calls entry. Only question-derived
          free text goes in ``args``; static structured params live in
          ``tool_cfg.injected_params`` (applied server-side, hidden from schema).
        """
        tool_id = (matched_rule or {}).get("tool_id")
        if not tool_id:
            return None
        try:
            agent_tool = await self.registry.get_agent_tool(tool_id)
        except Exception as e:
            logger.warning(
                f"Escalation tool lookup failed for tool_id={tool_id}; "
                f"falling back to hand-off message: {e}",
                exc_info=True,
                event_type="escalation_tool_lookup_error",
            )
            return None

        if not agent_tool or not agent_tool.get("tool_server_url") or not agent_tool.get("tool_name"):
            logger.warning(
                f"Escalation rule tool_id={tool_id} did not resolve to a usable "
                f"tool; falling back to hand-off message",
                event_type="escalation_tool_unresolved",
            )
            return None

        merged_injected = {
            **(agent_tool.get("injected_params") or {}),
            **((matched_rule or {}).get("injected_params") or {}),
        }
        # Clear injected_params on the tool config — we merge them directly
        # into the synthetic call's nested `params` dict below.  The MCP
        # wrapper's flat merge ({**injected, **input}) would place them at
        # the top level, but create_incident expects them inside `params`.
        tool_cfg = {**agent_tool, "injected_params": {}}

        # Free-text description + structured fields (category, impact, …) are
        # placed together inside ``params`` to match the MCP schema.  A
        # LangChain tool_call dict only allows id/name/args/type (no metadata)
        # so hitl_gate / execute_tool match this call to its config by
        # tool_name. The escalation path stores ONLY this tool in
        # ``skill_tool_configs`` (see the caller), so the lookup is unambiguous.
        text = (question or "").strip() or "Escalated request — see conversation."
        short_desc = text if len(text) <= 160 else text[:157] + "..."
        synthetic_call = {
            "id": f"escalation_{uuid.uuid4().hex[:8]}",
            "name": tool_cfg["tool_name"],
            "args": {
                "params": {
                    **merged_injected,
                    "short_description": short_desc,
                    "description": text,
                }
            },
        }
        return tool_cfg, synthetic_call, PromptConfig.ESCALATION_TOOL_SYSTEM_PROMPT

    # ── Prompt naming & MCP instructions (matches react_agent) ────────────

    @staticmethod
    def _derive_prompt_name(agent_name: Optional[str], skill_config: dict) -> str:
        """Derive the LangSmith prompt name for this skill.

        Primary:  system_prompt_name from DB (skill-specific prompt)
                  e.g. "expense-bot-system-prompt"
        Fallback: derived from agent_name using react_agent convention
                  e.g. "Okta One Orchestrator Agent" → "skills-agent-system-prompt"
        """
        skill_prompt_name = skill_config.get("system_prompt_name")
        if skill_prompt_name:
            logger.info(f"Using skill-specific prompt name from DB: {skill_prompt_name}")
            return skill_prompt_name
        if agent_name:
            derived = PromptService.get_prompt_name(agent_name, "system")
            logger.info(f"No skill-specific prompt — falling back to agent_name derived: {derived}")
            return derived
        return "default-system-prompt"

    
    @staticmethod
    def _build_unavailable_tools_block(failed_servers: list[dict]) -> str:
        """Render a system-prompt block listing MCP servers whose tools failed
        to load this turn, so the LLM does not try to call (and then
        fabricate the result of) tools that aren't in its bound toolset.

        Each entry includes the server name and, when known, the tool names
        that were configured for it — these are the tools the LLM will see
        described in TOOL INSTRUCTIONS but cannot actually invoke.

        Servers the loader tagged ``not_connected`` (the user never connected
        that integration, e.g. IDGW 404) are listed separately so the LLM
        tells the user to connect it instead of reporting an outage and
        suggesting a retry that can never succeed. An IDGW failure with any
        other status (401/403/5xx) is a login or system error that
        reconnecting can't fix, so it stays "temporarily unavailable".
        """
        if not failed_servers:
            return ""

        def _entry(s: dict) -> str:
            server_name = s.get("server_name") or s.get("server_url") or "unknown"
            requested = [t for t in (s.get("requested_tools") or []) if t]
            if requested:
                return f"- {server_name} (tools: {', '.join(requested)})"
            return f"- {server_name}"

        def _is_not_connected(s: dict) -> bool:
            return bool(s.get("not_connected")) and is_user_not_connected(s.get("status"))

        not_connected = [s for s in failed_servers if _is_not_connected(s)]
        unavailable = [s for s in failed_servers if not _is_not_connected(s)]

        lines = [
            "\n\n=== UNAVAILABLE TOOLS THIS TURN ===",
            "The tools listed below are NOT in your bound toolset for this "
            "turn. Do NOT call them. Do NOT describe their actions as "
            "completed, in progress, or scheduled.",
        ]
        if not_connected:
            lines += [
                "",
                "NOT CONNECTED — Okta One has no usable connection to these "
                "integrations for this user: either they never connected it, or an "
                "existing connection has expired or needs re-authorizing. This is "
                "NOT an outage. If the user's request needs one of them, answer any "
                "part you can without it, then tell the user: \"It seems your query "
                "requires <app name> and it's not connected. Could you connect this "
                "application? If already connected, please try reconnecting the app "
                "and/or try again after a few minutes!\" Use the app's plain name in "
                "place of <app name>. Do NOT say the system is down or experiencing "
                "issues.",
                *(_entry(s) for s in not_connected),
            ]
        if unavailable:
            lines += [
                "",
                "TEMPORARILY UNAVAILABLE — these failed to load due to a system "
                "error. If the user's request needs one of them, say plainly "
                "that the system is temporarily unavailable and suggest a "
                "fallback (portal, team, manual ticket).",
                *(_entry(s) for s in unavailable),
            ]
        return "\n".join(lines)



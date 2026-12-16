"""
Node-level output evaluators for the agent pipeline.

Each evaluator inspects per-node state captured during streaming (stored in
``run.outputs["_node_outputs"]``) and validates structural correctness and
quality of individual node outputs.

Nodes evaluated: followup_check, intent_check, load_skill, retrieval_executor,
hitl_gate, execute_tool, model_node, collect_result, reasoner_think,
skill_execution, postprocess, fallback.
"""
import re
from langsmith.evaluation import EvaluationResult


# ── Valid enum values ────────────────────────────────────────────────────────
_VALID_FOLLOWUP_CLASSIFICATIONS = {
    None, "followup", "unrelated", "smalltalk",
    "dissatisfied", "ticket_confirmation", "ticket_declined",
}
_VALID_DISSATISFACTION_ACTIONS = {
    None, "clarify", "retry_same", "reroute", "escalate",
}
_VALID_RESOLUTION_TYPES = {"resolved", "escalated", "blocked", "fallback"}
_VALID_SKILL_STATUSES = {"success", "error", "blocked"}
_VALID_HITL_STATUSES = {
    "awaiting", "approved", "auto_approved", "rejected", "responded",
    "answered", "error",
}
_REQUIRED_SKILL_FIELDS = {"skill_id", "skill_name", "skill_type", "category_name"}
_REQUIRED_ROUTER_RESULT_FIELDS = {"skill_id", "skill_name"}

# Simple PII patterns (SSN, credit card)
_PII_PATTERNS = [
    r"\b\d{3}-\d{2}-\d{4}\b",
    r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b",
]


def _get_node(run, node_name: str) -> dict | None:
    """Extract a node's output dict from run.outputs._node_outputs."""
    outputs = run.outputs or {}
    node_outputs = outputs.get("_node_outputs", {})
    return node_outputs.get(node_name)


def _check_router_result(router_result, issues: list) -> float:
    """Validate a router_result dict. Returns penalty (0.0 = ok)."""
    if router_result is None:
        return 0.0
    if not isinstance(router_result, dict):
        issues.append(f"router_result is {type(router_result).__name__}, expected dict")
        return 0.3
    penalty = 0.0
    for field in _REQUIRED_ROUTER_RESULT_FIELDS:
        if not router_result.get(field):
            issues.append(f"router_result missing {field}")
            penalty += 0.15
    return penalty


# ── followup_check ──────────────────────────────────────────────────────────

def followup_check_valid(run, example) -> EvaluationResult:
    """Validate followup_check node output structure."""
    node = _get_node(run, "followup_check")
    if node is None:
        return EvaluationResult(
            key="followup_check_valid", score=None,
            comment="followup_check node not visited.",
        )

    score = 1.0
    issues = []

    # Classification enum
    classification = node.get("followup_classification")
    if classification not in _VALID_FOLLOWUP_CLASSIFICATIONS:
        score -= 0.3
        issues.append(f"Invalid classification: {classification}")

    # Dissatisfaction action enum
    action = node.get("dissatisfaction_action")
    if action not in _VALID_DISSATISFACTION_ACTIONS:
        score -= 0.2
        issues.append(f"Invalid dissatisfaction_action: {action}")

    # needs_clarification should be a bool
    needs_clar = node.get("needs_clarification")
    if needs_clar is not None and not isinstance(needs_clar, bool):
        score -= 0.1
        issues.append(f"needs_clarification is {type(needs_clar).__name__}, expected bool")

    # sub_questions: if present, should be a list of strings
    sub_q = node.get("sub_questions")
    if sub_q is not None:
        if not isinstance(sub_q, list):
            score -= 0.1
            issues.append(f"sub_questions is {type(sub_q).__name__}, expected list")
        elif sub_q and not all(isinstance(q, str) for q in sub_q):
            score -= 0.1
            issues.append("sub_questions contains non-string elements")

    # clarification_context: if present, should be a dict
    clar_ctx = node.get("clarification_context")
    if clar_ctx is not None and not isinstance(clar_ctx, dict):
        score -= 0.1
        issues.append(f"clarification_context is {type(clar_ctx).__name__}, expected dict")

    # clarifying_questions_text: if needs_clarification=True, should be non-empty
    if needs_clar is True:
        cqt = node.get("clarifying_questions_text")
        if not cqt or not str(cqt).strip():
            score -= 0.2
            issues.append("needs_clarification=True but clarifying_questions_text is empty")

    return EvaluationResult(
        key="followup_check_valid",
        score=max(score, 0.0),
        comment="; ".join(issues) if issues else "All checks passed.",
    )


# ── intent_check ────────────────────────────────────────────────────────────

def intent_routing_quality(run, example) -> EvaluationResult:
    """Validate intent_check node: available_skills, router_result, near_miss_skills."""
    node = _get_node(run, "intent_check")
    if node is None:
        return EvaluationResult(
            key="intent_routing_quality", score=None,
            comment="intent_check node not visited.",
        )

    score = 1.0
    issues = []

    # available_skills: non-empty list with required fields
    skills = node.get("available_skills")
    if not isinstance(skills, list) or len(skills) == 0:
        score -= 0.3
        issues.append("available_skills is empty or missing")
    elif skills:
        for i, skill in enumerate(skills):
            if not isinstance(skill, dict):
                score -= 0.1
                issues.append(f"available_skills[{i}] is not a dict")
                break
            missing = _REQUIRED_SKILL_FIELDS - set(skill.keys())
            if missing:
                score -= 0.1
                issues.append(f"available_skills[{i}] missing: {missing}")
                break

    # is_fast_path: must be bool
    is_fp = node.get("is_fast_path")
    if not isinstance(is_fp, bool):
        score -= 0.2
        issues.append(f"is_fast_path is {type(is_fp).__name__}, expected bool")

    # router_result: validate structure
    router_result = node.get("router_result")
    penalty = _check_router_result(router_result, issues)
    score -= penalty

    # near_miss_skills: if present, each should have skill_name + confidence
    near_miss = node.get("near_miss_skills")
    if near_miss is not None:
        if not isinstance(near_miss, list):
            score -= 0.1
            issues.append(f"near_miss_skills is {type(near_miss).__name__}, expected list")
        elif near_miss:
            for i, nm in enumerate(near_miss):
                if isinstance(nm, dict):
                    if not nm.get("skill_name"):
                        score -= 0.05
                        issues.append(f"near_miss_skills[{i}] missing skill_name")
                        break
                    conf = nm.get("confidence")
                    if conf is not None and not isinstance(conf, (int, float)):
                        score -= 0.05
                        issues.append(f"near_miss_skills[{i}].confidence is not numeric")
                        break

    return EvaluationResult(
        key="intent_routing_quality",
        score=max(score, 0.0),
        comment="; ".join(issues) if issues else "All checks passed.",
    )


# ── load_skill ──────────────────────────────────────────────────────────────

def load_skill_valid(run, example) -> EvaluationResult:
    """Validate load_skill node: skill config, tools, guardrails loaded correctly."""
    node = _get_node(run, "load_skill")
    if node is None:
        return EvaluationResult(
            key="load_skill_valid", score=None,
            comment="load_skill node not visited.",
        )

    score = 1.0
    issues = []

    # _skills_loaded: list with skill metadata
    loaded = node.get("_skills_loaded")
    if not isinstance(loaded, list) or len(loaded) == 0:
        score -= 0.3
        issues.append("_skills_loaded is empty or missing")
    elif loaded:
        for i, s in enumerate(loaded):
            if isinstance(s, dict):
                missing = {"skill_id", "skill_name"} - set(s.keys())
                if missing:
                    score -= 0.1
                    issues.append(f"_skills_loaded[{i}] missing: {missing}")
                    break

    # active_skill: must have skill_description, tools, system_prompt_name
    active = node.get("active_skill")
    if active is None:
        score -= 0.3
        issues.append("active_skill is None")
    elif isinstance(active, dict):
        if not active.get("skill_description"):
            score -= 0.1
            issues.append("active_skill missing skill_description")
        tools = active.get("tools")
        if not isinstance(tools, list) or len(tools) == 0:
            score -= 0.1
            issues.append("active_skill has no tools configured")
        elif tools:
            for t in tools:
                if isinstance(t, dict) and not t.get("tool_name"):
                    score -= 0.1
                    issues.append("tool entry missing tool_name")
                    break
        if not active.get("system_prompt_name"):
            score -= 0.1
            issues.append("active_skill missing system_prompt_name")

    # skill_guardrail_config: should be a dict (pii_policy, pii_entities)
    guardrails = node.get("skill_guardrail_config")
    if guardrails is not None:
        if not isinstance(guardrails, dict):
            score -= 0.1
            issues.append("skill_guardrail_config is not a dict")

    # skill_tool_configs: should mirror active_skill.tools
    tool_configs = node.get("skill_tool_configs")
    if tool_configs is not None and isinstance(tool_configs, list):
        for tc in tool_configs:
            if isinstance(tc, dict):
                if not tc.get("tool_server_url"):
                    score -= 0.1
                    issues.append("tool_config missing tool_server_url")
                    break

    return EvaluationResult(
        key="load_skill_valid",
        score=max(score, 0.0),
        comment="; ".join(issues) if issues else "All checks passed.",
    )


# ── retrieval_executor ──────────────────────────────────────────────────────

def retrieval_quality(run, example) -> EvaluationResult:
    """Validate retrieval_executor: expanded queries, context, sources."""
    node = _get_node(run, "retrieval_executor")
    if node is None:
        return EvaluationResult(
            key="retrieval_quality", score=None,
            comment="retrieval_executor node not visited.",
        )

    score = 1.0
    issues = []

    # expanded_queries: non-empty list
    queries = node.get("expanded_queries")
    if not isinstance(queries, list) or len(queries) == 0:
        score -= 0.3
        issues.append("expanded_queries is empty or missing")

    # retrieval_context: should be a non-empty string with grounding instructions
    ctx = node.get("retrieval_context")
    if not ctx or not isinstance(ctx, str) or not ctx.strip():
        score -= 0.3
        issues.append("retrieval_context is empty or missing")
    elif "PRE-FETCHED CONTEXT" not in ctx and "context" not in ctx.lower():
        score -= 0.1
        issues.append("retrieval_context doesn't contain expected grounding markers")

    # source_docs: list of dicts with title/excerpt
    docs = node.get("source_docs")
    if docs is not None:
        if not isinstance(docs, list):
            score -= 0.1
            issues.append(f"source_docs is {type(docs).__name__}, expected list")
        elif docs:
            for i, doc in enumerate(docs):
                if isinstance(doc, dict) and not doc.get("title"):
                    score -= 0.05
                    issues.append(f"source_docs[{i}] missing title")
                    break

    return EvaluationResult(
        key="retrieval_quality",
        score=max(score, 0.0),
        comment="; ".join(issues) if issues else "All checks passed.",
    )


# ── hitl_gate ────────────────────────────────────────────────────────────────

def hitl_gate_valid(run, example) -> EvaluationResult:
    """Validate hitl_gate: pending_hitl structure and status."""
    node = _get_node(run, "hitl_gate")
    if node is None:
        return EvaluationResult(
            key="hitl_gate_valid", score=None,
            comment="hitl_gate node not visited.",
        )

    score = 1.0
    issues = []

    hitl = node.get("pending_hitl")
    if hitl is None:
        # null means no approval needed — that's valid
        pass
    elif not isinstance(hitl, dict):
        score -= 0.5
        issues.append(f"pending_hitl is {type(hitl).__name__}, expected dict or null")
    else:
        status = hitl.get("status")
        if status not in _VALID_HITL_STATUSES:
            score -= 0.3
            issues.append(f"Invalid hitl status: {status}")

        tool_name = hitl.get("tool_name")
        if not tool_name:
            score -= 0.2
            issues.append("pending_hitl missing tool_name")

        tool_args = hitl.get("tool_args")
        if tool_args is not None and not isinstance(tool_args, dict):
            score -= 0.1
            issues.append(f"tool_args is {type(tool_args).__name__}, expected dict")

        tool_call_id = hitl.get("tool_call_id")
        if not tool_call_id:
            score -= 0.1
            issues.append("pending_hitl missing tool_call_id")

    return EvaluationResult(
        key="hitl_gate_valid",
        score=max(score, 0.0),
        comment="; ".join(issues) if issues else "All checks passed.",
    )


# ── execute_tool ────────────────────────────────────────────────────────────

def execute_tool_valid(run, example) -> EvaluationResult:
    """Validate execute_tool: consecutive_errors, skill_messages."""
    node = _get_node(run, "execute_tool")
    if node is None:
        return EvaluationResult(
            key="execute_tool_valid", score=None,
            comment="execute_tool node not visited.",
        )

    score = 1.0
    issues = []

    # consecutive_errors: should be 0 for healthy execution
    errors = node.get("consecutive_errors")
    if errors is not None:
        if not isinstance(errors, int):
            score -= 0.1
            issues.append(f"consecutive_errors is {type(errors).__name__}, expected int")
        elif errors > 0:
            score -= min(0.3, errors * 0.15)
            issues.append(f"consecutive_errors={errors}")

    # skill_messages: should contain tool response messages
    msgs = node.get("skill_messages")
    if not isinstance(msgs, list) or len(msgs) == 0:
        score -= 0.3
        issues.append("skill_messages is empty or missing")
    elif msgs:
        last = msgs[-1] if isinstance(msgs[-1], dict) else {}
        msg_type = last.get("type")
        if msg_type != "tool":
            score -= 0.1
            issues.append(f"Last skill_message type is '{msg_type}', expected 'tool'")
        status = last.get("status")
        if status and status != "success":
            score -= 0.2
            issues.append(f"Tool execution status: {status}")

    return EvaluationResult(
        key="execute_tool_valid",
        score=max(score, 0.0),
        comment="; ".join(issues) if issues else "All checks passed.",
    )


# ── model_node ──────────────────────────────────────────────────────────────

def model_node_quality(run, example) -> EvaluationResult:
    """Validate model_node: iteration count, AI response, token usage."""
    node = _get_node(run, "model_node")
    if node is None:
        return EvaluationResult(
            key="model_node_quality", score=None,
            comment="model_node node not visited.",
        )

    score = 1.0
    issues = []

    # iteration_count: should be reasonable (1-10)
    iters = node.get("iteration_count")
    if iters is not None:
        if not isinstance(iters, int):
            score -= 0.1
            issues.append(f"iteration_count is {type(iters).__name__}")
        elif iters > 10:
            score -= 0.3
            issues.append(f"High iteration_count: {iters} (possible loop)")
        elif iters == 0:
            score -= 0.1
            issues.append("iteration_count=0, model may not have run")

    # skill_messages: should contain an AI message with content
    msgs = node.get("skill_messages")
    if not isinstance(msgs, list) or len(msgs) == 0:
        score -= 0.3
        issues.append("skill_messages is empty or missing")
    elif msgs:
        last = msgs[-1] if isinstance(msgs[-1], dict) else {}
        msg_type = last.get("type")
        if msg_type != "ai":
            score -= 0.1
            issues.append(f"Last skill_message type is '{msg_type}', expected 'ai'")
        content = last.get("content", "")
        if isinstance(content, str) and not content.strip():
            # AI message with empty content might have tool_calls instead
            tool_calls = last.get("tool_calls", [])
            if not tool_calls:
                score -= 0.2
                issues.append("AI message has no content and no tool_calls")

        # Check usage metadata exists
        usage = last.get("usage_metadata")
        if usage and isinstance(usage, dict):
            total = usage.get("total_tokens", 0)
            if total == 0:
                score -= 0.05
                issues.append("total_tokens=0 in usage_metadata")

    return EvaluationResult(
        key="model_node_quality",
        score=max(score, 0.0),
        comment="; ".join(issues) if issues else "All checks passed.",
    )


# ── reasoner_think ──────────────────────────────────────────────────────────

def reasoner_coherence(run, example) -> EvaluationResult:
    """Validate reasoner_think: final_answer, pending_skills, reasoning_steps."""
    node = _get_node(run, "reasoner_think")
    if node is None:
        return EvaluationResult(
            key="reasoner_coherence", score=None,
            comment="reasoner_think node not visited.",
        )

    score = 1.0
    issues = []

    final_answer = node.get("final_answer")
    pending = node.get("reasoner_pending_skills")
    steps = node.get("reasoning_steps")

    # Must produce either final_answer or pending_skills
    if not final_answer and not pending:
        score -= 0.4
        issues.append("Neither final_answer nor reasoner_pending_skills set")

    # final_answer validation
    if final_answer is not None:
        if not isinstance(final_answer, str) or len(final_answer.strip()) == 0:
            score -= 0.2
            issues.append("final_answer is empty or not a string")

    # pending_skills: each should have router_result, query, and tool_call_info
    if isinstance(pending, list) and pending:
        for i, skill in enumerate(pending):
            if not isinstance(skill, dict):
                continue
            rr = skill.get("router_result", {})
            if not rr.get("skill_id"):
                score -= 0.1
                issues.append(f"pending_skill[{i}] missing router_result.skill_id")
                break
            if not skill.get("query"):
                score -= 0.05
                issues.append(f"pending_skill[{i}] missing query")
                break
            tci = skill.get("tool_call_info")
            if tci and isinstance(tci, dict):
                if not tci.get("tool_name"):
                    score -= 0.05
                    issues.append(f"pending_skill[{i}] tool_call_info missing tool_name")
                    break

    # reasoning_steps: each should have skill, status, result
    if isinstance(steps, list) and steps:
        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                continue
            if not step.get("skill"):
                score -= 0.05
                issues.append(f"reasoning_step[{i}] missing skill")
                break
            if step.get("status") not in _VALID_SKILL_STATUSES:
                score -= 0.1
                issues.append(f"reasoning_step[{i}] invalid status: {step.get('status')}")
                break
            if step.get("status") == "success" and not step.get("result"):
                score -= 0.1
                issues.append(f"reasoning_step[{i}] status=success but empty result")
                break

    return EvaluationResult(
        key="reasoner_coherence",
        score=max(score, 0.0),
        comment="; ".join(issues) if issues else "All checks passed.",
    )


# ── collect_result ──────────────────────────────────────────────────────────

def collect_result_valid(run, example) -> EvaluationResult:
    """Validate collect_result: parallel_skill_results structure."""
    node = _get_node(run, "collect_result")
    if node is None:
        return EvaluationResult(
            key="collect_result_valid", score=None,
            comment="collect_result node not visited.",
        )

    score = 1.0
    issues = []

    results = node.get("parallel_skill_results")
    if results is None:
        score -= 0.3
        issues.append("parallel_skill_results is missing")
    elif not isinstance(results, list):
        score -= 0.3
        issues.append(f"parallel_skill_results is {type(results).__name__}, expected list")
    elif results:
        for i, r in enumerate(results):
            if not isinstance(r, dict):
                score -= 0.1
                issues.append(f"parallel_skill_results[{i}] is not a dict")
                break
            # Each result should have: skill, status, result, sources, input
            if not r.get("skill"):
                score -= 0.1
                issues.append(f"result[{i}] missing skill name")
            status = r.get("status")
            if status not in _VALID_SKILL_STATUSES:
                score -= 0.1
                issues.append(f"result[{i}] invalid status: {status}")
            if status == "success" and not r.get("result"):
                score -= 0.1
                issues.append(f"result[{i}] status=success but empty result")
            inp = r.get("input")
            if inp and isinstance(inp, dict):
                if not inp.get("query"):
                    score -= 0.05
                    issues.append(f"result[{i}] input missing query")
            sources = r.get("sources")
            if sources is not None and not isinstance(sources, list):
                score -= 0.05
                issues.append(f"result[{i}] sources is not a list")

    return EvaluationResult(
        key="collect_result_valid",
        score=max(score, 0.0),
        comment="; ".join(issues) if issues else "All checks passed.",
    )


# ── skill_execution ─────────────────────────────────────────────────────────

def skill_execution_success(run, example) -> EvaluationResult:
    """Validate skill_execution: active_skill, routing, tool configs, results."""
    node = _get_node(run, "skill_execution")
    if node is None:
        return EvaluationResult(
            key="skill_execution_success", score=None,
            comment="skill_execution node not visited.",
        )

    score = 1.0
    issues = []

    # active_skill should be loaded
    active = node.get("active_skill")
    if active and isinstance(active, dict):
        if not active.get("skill_name"):
            score -= 0.1
            issues.append("active_skill missing skill_name")
        if not active.get("skill_id"):
            score -= 0.1
            issues.append("active_skill missing skill_id")
    elif active is None and not node.get("parallel_skill_results"):
        score -= 0.2
        issues.append("No active_skill and no parallel_skill_results")

    # router_result consistency
    rr = node.get("router_result")
    penalty = _check_router_result(rr, issues)
    score -= penalty

    # is_fast_path: bool
    is_fp = node.get("is_fast_path")
    if is_fp is not None and not isinstance(is_fp, bool):
        score -= 0.05
        issues.append(f"is_fast_path is {type(is_fp).__name__}")

    # parallel_skill_results or skill_status
    parallel = node.get("parallel_skill_results")
    status = node.get("skill_status")
    answer = node.get("skill_answer")

    if isinstance(parallel, list) and parallel:
        for r in parallel:
            if isinstance(r, dict) and r.get("status") == "error":
                score -= 0.15
                issues.append(f"Parallel skill '{r.get('skill', '?')}' errored")
    elif status is not None:
        if status not in _VALID_SKILL_STATUSES:
            score -= 0.2
            issues.append(f"Invalid skill_status: {status}")
        if status == "success" and (not answer or not str(answer).strip()):
            score -= 0.3
            issues.append("skill_status=success but skill_answer is empty")

    # iteration_count: reasonable range
    iters = node.get("iteration_count")
    if isinstance(iters, int) and iters > 10:
        score -= 0.2
        issues.append(f"High iteration_count: {iters}")

    # retrieval_context: if present, should be non-empty
    ctx = node.get("retrieval_context")
    if ctx is not None and isinstance(ctx, str) and not ctx.strip():
        score -= 0.1
        issues.append("retrieval_context is empty string")

    return EvaluationResult(
        key="skill_execution_success",
        score=max(score, 0.0),
        comment="; ".join(issues) if issues else "All checks passed.",
    )


# ── postprocess ─────────────────────────────────────────────────────────────

def postprocess_quality(run, example) -> EvaluationResult:
    """Validate postprocess node: final_answer, sources, PII check."""
    node = _get_node(run, "postprocess")
    if node is None:
        outputs = run.outputs or {}
        if outputs.get("final_answer"):
            node = outputs
        else:
            return EvaluationResult(
                key="postprocess_quality", score=None,
                comment="postprocess node not visited.",
            )

    score = 1.0
    issues = []

    final_answer = node.get("final_answer", "")
    if not final_answer or not str(final_answer).strip():
        score -= 0.4
        issues.append("final_answer is empty")

    sources = node.get("sources")
    if not isinstance(sources, list):
        score -= 0.2
        issues.append("sources is not a list")

    resolution = node.get("_resolution_type")
    if resolution and resolution not in _VALID_RESOLUTION_TYPES:
        score -= 0.2
        issues.append(f"Invalid _resolution_type: {resolution}")

    # PII check on final answer
    if isinstance(final_answer, str):
        for pattern in _PII_PATTERNS:
            if re.search(pattern, final_answer):
                score -= 0.3
                issues.append(f"PII pattern detected: {pattern}")
                break

    return EvaluationResult(
        key="postprocess_quality",
        score=max(score, 0.0),
        comment="; ".join(issues) if issues else "All checks passed.",
    )


# ── fallback (G-Eval) ──────────────────────────────────────────────────────

def fallback_appropriateness(run, example) -> EvaluationResult:
    """G-Eval: assess whether the fallback response is helpful and guides the user."""
    node = _get_node(run, "fallback")
    if node is None:
        return EvaluationResult(
            key="fallback_appropriateness", score=None,
            comment="fallback node not visited.",
        )

    final_answer = node.get("final_answer", "")
    if not final_answer:
        return EvaluationResult(
            key="fallback_appropriateness", score=0.0,
            comment="Fallback produced empty answer.",
        )

    try:
        from langchain_aws import ChatBedrockConverse
        from pydantic import BaseModel, Field

        class GEvalResult(BaseModel):
            reasoning: str = Field(description="Step-by-step reasoning")
            score: int = Field(description="Score from 1 to 5", ge=1, le=5)

        question = ""
        inputs = run.inputs or {}
        question = inputs.get("question", inputs.get("messages", [{}])[0].get("content", ""))

        llm = ChatBedrockConverse(
            model="us.anthropic.claude-sonnet-4-6-20250514",
            region_name="us-west-2",
        )
        structured = llm.with_structured_output(GEvalResult)
        result = structured.invoke(
            f"""Evaluate this fallback response on a scale of 1-5.

Question: {question}
Fallback Response: {final_answer}

Criteria:
- Does the response acknowledge it cannot fully help?
- Does it guide the user to appropriate next steps or resources?
- Is it professional and not dismissive?
- Does it avoid hallucinating an answer it doesn't have?

Score 1=terrible, 2=poor, 3=acceptable, 4=good, 5=excellent."""
        )
        normalized = (result.score - 1) / 4.0
        return EvaluationResult(
            key="fallback_appropriateness",
            score=normalized,
            comment=result.reasoning,
        )
    except Exception as exc:
        return EvaluationResult(
            key="fallback_appropriateness", score=None,
            comment=f"G-Eval error: {exc}",
        )


# ── Composite score ─────────────────────────────────────────────────────────

_NODE_EVALUATORS = {
    "followup_check_valid": followup_check_valid,
    "intent_routing_quality": intent_routing_quality,
    "load_skill_valid": load_skill_valid,
    "retrieval_quality": retrieval_quality,
    "hitl_gate_valid": hitl_gate_valid,
    "execute_tool_valid": execute_tool_valid,
    "model_node_quality": model_node_quality,
    "reasoner_coherence": reasoner_coherence,
    "collect_result_valid": collect_result_valid,
    "skill_execution_success": skill_execution_success,
    "postprocess_quality": postprocess_quality,
}


def node_output_score(run, example) -> EvaluationResult:
    """Composite score: average of all node evaluators that fired (non-None)."""
    scores = []
    details = []
    for name, fn in _NODE_EVALUATORS.items():
        result = fn(run, example)
        if result.score is not None:
            scores.append(result.score)
            details.append(f"{name}={result.score:.2f}")

    if not scores:
        return EvaluationResult(
            key="node_output_score", score=None,
            comment="No node evaluators fired.",
        )

    avg = sum(scores) / len(scores)
    return EvaluationResult(
        key="node_output_score",
        score=avg,
        comment=f"Avg of {len(scores)} evaluators: {', '.join(details)}",
    )

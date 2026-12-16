"""
Trajectory evaluators for agent behavior validation.

These evaluators check *how* the agent behaves (routing, node sequence,
step efficiency, tool usage) rather than *what* it outputs. They work with
datasets annotated with expected trajectories — see ``routing-sanity`` dataset.

Dataset output schema (per example):
    {
        "expected_skill": "EXPENSE",           # which skill should be routed to
        "expected_nodes": ["setup", ...],      # expected node visitation order
        "expected_tools": ["KendraAdvancedRAGQuery"],    # tool names expected to be called
        "max_steps": 10,                       # upper bound on LLM iterations
    }

Node visibility:
    ``_get_run_nodes`` recursively fetches inner subgraph nodes when a
    ``skill_execution`` child run is found.  This produces a unified
    outer+inner node sequence (e.g. ``["setup", ..., "skill_execution",
    "load_skill", "model_node", "collect_result", "postprocess"]``).
    Old datasets listing only outer nodes still work via subsequence matching.

Evaluators:
    - routing_match:       Did the agent route to the expected skill?
    - node_sequence:       Did the agent visit the expected nodes (subsequence)?
    - step_count:          Did the agent finish within max_steps iterations?
    - tool_call_presence:  Were the expected tools called? (F1 score)
    - trajectory_score:    Composite score (weighted combination of above).
"""
from langsmith import Client
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

# ── Run hydration cache ──────────────────────────────────────────────────────
# aevaluate does NOT populate run.child_runs.  We fetch the full run from the
# LangSmith API once per run (cached by run.id) so all trajectory evaluators
# share the same API call.
#
# In remote mode (distributed_tracing=True), the agent's child runs live in
# the deployment's LangSmith project, not the eval project.  Passing trace_id
# lets list_runs query across projects in the same workspace.

_ls_client: Client | None = None


def _get_ls_client() -> Client:
    global _ls_client
    if _ls_client is None:
        _ls_client = Client()
    return _ls_client


_child_run_cache: dict[str, tuple] = {}


def _fetch_child_runs(run_id: str, trace_id: str | None = None) -> tuple:
    """Fetch child runs for a given run ID from LangSmith.

    When *trace_id* is provided (remote mode with distributed tracing),
    uses ``list_runs(trace_id=..., parent_run_id=...)`` to find runs
    across all projects in the workspace.  Without trace_id, queries
    only within the current project (local mode).
    """
    cache_key = f"{run_id}:{trace_id or ''}"
    if cache_key in _child_run_cache:
        return _child_run_cache[cache_key]
    client = _get_ls_client()
    if trace_id:
        runs = tuple(client.list_runs(
            trace_id=trace_id, parent_run_id=run_id, is_root=False,
        ))
    else:
        runs = tuple(client.list_runs(run_id=run_id, is_root=False))
    _child_run_cache[cache_key] = runs
    return runs


def _get_run_nodes(run: Run) -> list[str]:
    """Extract the sequence of node names from a LangGraph run's child runs.

    **Remote mode (preferred)**: If ``run.outputs`` contains
    ``_trajectory_nodes`` (populated by ``_build_remote_target`` via
    ``astream(subgraphs=True)``), returns that list directly — no API calls.

    **Local mode / fallback**: Fetches child runs from the LangSmith API.
    When a ``skill_execution`` child run is found, its own children are
    fetched recursively and inserted *after* the ``skill_execution`` entry.
    This produces a unified outer+inner node list like::

        ["setup", ..., "skill_execution", "load_skill",
         "collect_result", "postprocess"]

    Keeping ``skill_execution`` in the list preserves backward compatibility
    with old templates that list it as a single opaque node.
    """
    # Fast path: trajectory captured at streaming time (remote mode)
    outputs = run.outputs or {}
    if "_trajectory_nodes" in outputs:
        return outputs["_trajectory_nodes"]

    trace_id = getattr(run, "trace_id", None)
    child_runs = getattr(run, "child_runs", None) or []
    if not child_runs:
        child_runs = _fetch_child_runs(str(run.id), trace_id=trace_id)

    nodes = []
    for child in child_runs:
        if child.run_type == "chain" and child.name:
            nodes.append(child.name)
            # Recursively expand skill_execution inner subgraph nodes
            if child.name == "skill_execution":
                child_id = getattr(child, "id", None)
                if child_id:
                    inner_runs = _fetch_child_runs(
                        str(child_id), trace_id=trace_id,
                    )
                    for inner in inner_runs:
                        if inner.run_type == "chain" and inner.name:
                            nodes.append(inner.name)
    return nodes


def _get_run_tool_calls(run: Run) -> list[str]:
    """Extract tool names called during the run.

    Scans both direct child runs and inner subgraph children (under
    ``skill_execution``) for runs with ``run_type == "tool"``.
    """
    trace_id = getattr(run, "trace_id", None)
    child_runs = getattr(run, "child_runs", None) or []
    if not child_runs:
        child_runs = _fetch_child_runs(str(run.id), trace_id=trace_id)

    tools = []
    for child in child_runs:
        if child.run_type == "tool" and child.name:
            tools.append(child.name)
        # Also check inner subgraph for tool runs
        if child.run_type == "chain" and child.name == "skill_execution":
            child_id = getattr(child, "id", None)
            if child_id:
                inner_runs = _fetch_child_runs(
                    str(child_id), trace_id=trace_id,
                )
                for inner in inner_runs:
                    if inner.run_type == "tool" and inner.name:
                        tools.append(inner.name)
    return tools


# ── Skill-family normalization ────────────────────────────────────────────────
# As of 2026-06 the single "People Ops" skill was split into three active
# sub-skills (Workday / Knowledge / ServiceNow), each with its own
# ``system_prompt_name`` (``pops-bot-workday-system-prompt`` etc.).  Routing to
# ANY of them is "routed to POPS" for a sanity check.  We also still see legacy
# labels in older datasets (``POPS_BOT``/``EXPENSE``/``ask-bt``) and the
# pre-split ``pops-bot-system-prompt``.  ``_skill_family`` collapses all of these
# (and any future same-family sub-skill) to one canonical family token so
# ``routing_match`` compares families rather than brittle exact strings.
_SKILL_FAMILIES: dict[str, tuple[str, ...]] = {
    "pops": ("pops-bot", "pops_bot", "pops"),
    "expense": ("expense-bot", "expense", "expensepert"),
    "kota": ("ask-bt", "kota"),
    "okta-one-info": ("okta-one", "okta_one"),
}


def _skill_family(ident: str) -> str:
    """Canonical family token for a routed/expected skill identifier."""
    s = (ident or "").strip().lower()
    for family, keys in _SKILL_FAMILIES.items():
        if any(s == k or s.startswith(k) for k in keys):
            return family
    return s


def _routed_skill_identifier(rr: dict) -> str | None:
    """Pull a stable routed-skill identifier from a router_result/active_skill dict.

    The deployed agent's ``active_skill`` carries both a human display name
    (``skill_name`` = "Expensepert", "People Ops", "Kota") and a stable
    routing identifier (``system_prompt_name`` = "expense-bot-system-prompt",
    …).  Prefer the stable identifier; fall back to the display name.
    """
    return rr.get("system_prompt_name") or rr.get("skill_name")


def _get_routed_skill(run: Run) -> str | None:
    """Extract the skill the agent actually routed to.

    Strategy (in priority order):
    1. run.outputs["router_result"] — in remote mode this is synthesized from
       the captured ``active_skill`` (load_skill node); prefer
       ``system_prompt_name``, fall back to ``skill_name``.
    2. Scan child runs for a node named "intent_check" / "load_skill".
    3. Return None if routing info not found.
    """
    outputs = run.outputs or {}

    # Strategy 1: top-level state (router_result or synthesized active_skill)
    router_result = outputs.get("router_result")
    if isinstance(router_result, dict):
        ident = _routed_skill_identifier(router_result)
        if ident:
            return ident

    # Strategy 2: scan child runs (fetched from API if needed)
    trace_id = getattr(run, "trace_id", None)
    child_runs = getattr(run, "child_runs", None) or []
    if not child_runs:
        child_runs = _fetch_child_runs(str(run.id), trace_id=trace_id)

    for child in child_runs:
        if child.name in ("intent_check", "load_skill"):
            child_out = child.outputs or {}
            rr = child_out.get("router_result") or child_out.get("active_skill")
            if isinstance(rr, dict):
                ident = _routed_skill_identifier(rr)
                if ident:
                    return ident

    return None


def _get_iteration_count(run: Run) -> int | None:
    """Extract final iteration count from run outputs."""
    outputs = run.outputs or {}
    count = outputs.get("iteration_count")
    if isinstance(count, int):
        return count
    return None


# ── Evaluators ───────────────────────────────────────────────────────────────


def routing_match(run: Run, example: Example) -> EvaluationResult:
    """Check if the agent routed to the expected skill.

    Returns 1.0 for correct routing, 0.0 for incorrect.
    """
    expected_skill = (example.outputs or {}).get("expected_skill")
    if not expected_skill:
        return EvaluationResult(
            key="routing_match", score=None,
            comment="No expected_skill in dataset — skipping.",
        )

    actual_skill = _get_routed_skill(run)
    if actual_skill is None:
        return EvaluationResult(
            key="routing_match", score=0.0,
            comment="Could not determine routed skill from run.",
        )

    # Prefix convention: an expected value ending in "-" (e.g. "pops-bot-")
    # matches any identifier carrying that prefix — lets a dataset assert "the
    # POPS family" without naming a specific sub-skill.  Otherwise compare by
    # normalized skill family (collapses sub-skills + legacy labels), falling
    # back to exact case-insensitive equality.
    exp = expected_skill.strip()
    act = actual_skill.strip()
    if exp.endswith("-"):
        match = act.lower().startswith(exp.lower())
    else:
        match = act.upper() == exp.upper() or _skill_family(act) == _skill_family(exp)
    return EvaluationResult(
        key="routing_match",
        score=1.0 if match else 0.0,
        comment=None if match else (
            f"Expected {expected_skill} (family={_skill_family(exp)}), "
            f"got {actual_skill} (family={_skill_family(act)})."
        ),
    )


def node_sequence(run: Run, example: Example) -> EvaluationResult:
    """Check if the expected nodes appear as a subsequence of actual nodes.

    Uses subsequence matching: every expected node must appear in the actual
    node list in the correct order, but extra nodes are allowed between them.

    Returns fraction of expected nodes found in order (0.0 to 1.0).
    """
    expected_nodes = (example.outputs or {}).get("expected_nodes", [])
    if not expected_nodes:
        return EvaluationResult(
            key="node_sequence", score=None,
            comment="No expected_nodes in dataset — skipping.",
        )

    actual_nodes = _get_run_nodes(run)

    if not actual_nodes:
        return EvaluationResult(
            key="node_sequence", score=0.0,
            comment="No child run nodes found (trace may not include children).",
        )

    # Subsequence match: count how many expected nodes appear in order
    matched = 0
    actual_idx = 0
    for expected in expected_nodes:
        while actual_idx < len(actual_nodes):
            if actual_nodes[actual_idx] == expected:
                matched += 1
                actual_idx += 1
                break
            actual_idx += 1

    score = matched / len(expected_nodes)
    comment = None
    if score < 1.0:
        comment = (
            f"Matched {matched}/{len(expected_nodes)} nodes. "
            f"Expected: {expected_nodes}. Actual: {actual_nodes}."
        )

    return EvaluationResult(key="node_sequence", score=round(score, 4), comment=comment)


def step_count(run: Run, example: Example) -> EvaluationResult:
    """Check if the agent finished within max_steps iterations.

    Returns 1.0 if within budget, scaled down if over.
    Score = min(1.0, max_steps / actual_steps).
    """
    max_steps = (example.outputs or {}).get("max_steps")
    if max_steps is None:
        return EvaluationResult(
            key="step_count", score=None,
            comment="No max_steps in dataset — skipping.",
        )

    actual_steps = _get_iteration_count(run)
    if actual_steps is None:
        # Fallback: count child runs as rough proxy
        trace_id = getattr(run, "trace_id", None)
        child_runs = getattr(run, "child_runs", None) or []
        if not child_runs:
            child_runs = _fetch_child_runs(str(run.id), trace_id=trace_id)
        actual_steps = len(child_runs)

    if actual_steps == 0:
        return EvaluationResult(
            key="step_count", score=1.0,
            comment="Zero steps recorded (likely no iteration tracking).",
        )

    if actual_steps <= max_steps:
        score = 1.0
        comment = None
    else:
        score = round(max_steps / actual_steps, 4)
        comment = f"Over budget: {actual_steps} steps vs max {max_steps}."

    return EvaluationResult(key="step_count", score=score, comment=comment)


def tool_call_presence(run: Run, example: Example) -> EvaluationResult:
    """Check if the expected tools were called during the run.

    Uses F1 score over tool name sets:
        precision = |expected ∩ actual| / |actual|
        recall    = |expected ∩ actual| / |expected|
        F1        = 2 * precision * recall / (precision + recall)

    Returns score=None (skip) when the dataset has no ``expected_tools``.
    Returns 1.0 when both expected and actual are empty (no tools expected,
    none called — correct behavior for non-tool paths).
    """
    expected_tools = (example.outputs or {}).get("expected_tools")
    if expected_tools is None:
        return EvaluationResult(
            key="tool_call_presence", score=None,
            comment="No expected_tools in dataset — skipping.",
        )

    expected_set = set(expected_tools)
    actual_tools = _get_run_tool_calls(run)
    actual_set = set(actual_tools)

    # Both empty → correct: no tools expected, none called
    if not expected_set and not actual_set:
        return EvaluationResult(
            key="tool_call_presence", score=1.0,
            comment="No tools expected, none called.",
        )

    intersection = expected_set & actual_set

    precision = len(intersection) / len(actual_set) if actual_set else 0.0
    recall = len(intersection) / len(expected_set) if expected_set else 0.0

    if precision + recall == 0:
        f1 = 0.0
    else:
        f1 = 2 * precision * recall / (precision + recall)

    comment = None
    if f1 < 1.0:
        missing = expected_set - actual_set
        extra = actual_set - expected_set
        parts = []
        if missing:
            parts.append(f"missing={sorted(missing)}")
        if extra:
            parts.append(f"extra={sorted(extra)}")
        comment = f"F1={f1:.2f}, P={precision:.2f}, R={recall:.2f}. {', '.join(parts)}"

    return EvaluationResult(
        key="tool_call_presence",
        score=round(f1, 4),
        comment=comment,
    )


def trajectory_score(run: Run, example: Example) -> EvaluationResult:
    """Composite trajectory score: weighted combination of sub-evaluators.

    Weights:
        routing_match:       0.40  (most important — wrong skill = wrong answer)
        node_sequence:       0.25  (behavioral correctness)
        tool_call_presence:  0.20  (tool usage correctness)
        step_count:          0.15  (efficiency)
    """
    routing = routing_match(run, example)
    sequence = node_sequence(run, example)
    steps = step_count(run, example)
    tools = tool_call_presence(run, example)

    weights = {"routing": 0.40, "sequence": 0.25, "tools": 0.20, "steps": 0.15}
    scored = {}
    total_weight = 0.0

    if routing.score is not None:
        scored["routing"] = routing.score
        total_weight += weights["routing"]
    if sequence.score is not None:
        scored["sequence"] = sequence.score
        total_weight += weights["sequence"]
    if tools.score is not None:
        scored["tools"] = tools.score
        total_weight += weights["tools"]
    if steps.score is not None:
        scored["steps"] = steps.score
        total_weight += weights["steps"]

    if total_weight == 0:
        return EvaluationResult(
            key="trajectory_score", score=None,
            comment="No trajectory annotations in dataset.",
        )

    composite = sum(
        scored.get(k, 0) * weights[k] for k in weights if k in scored
    ) / total_weight

    parts = ", ".join(f"{k}={v:.2f}" for k, v in sorted(scored.items()))
    return EvaluationResult(
        key="trajectory_score",
        score=round(composite, 4),
        comment=f"Components: {parts}",
    )

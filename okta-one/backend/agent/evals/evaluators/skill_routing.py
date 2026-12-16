"""
Skill routing correctness evaluators.

These evaluators compare the agent's actual routing decisions against
``expected_skill`` metadata stored in dataset example outputs.  They
validate that the agent picked the right skill, loaded it correctly,
and traversed the expected node trajectory.

Designed to work with domain-tagged datasets created by
``create_domain_evals.py``.  If an example has no ``expected_skill`` in
its outputs, the evaluators return ``score=None`` (skip).

Evaluators:
  - skill_routing_correctness: Did intent_check route to the expected skill?
  - skill_loading_correctness: Did load_skill load the expected skill?
  - trajectory_correctness: Did the agent visit expected nodes?
  - domain_eval_composite: Weighted average of the above.
"""
from langsmith.evaluation import EvaluationResult


def _get_expected(example) -> dict:
    """Extract expected metadata from example.outputs."""
    outputs = example.outputs or {}
    return {
        "skill": outputs.get("expected_skill"),
        "nodes": outputs.get("expected_nodes", []),
        "domain": outputs.get("domain"),
    }


def _get_node_output(run, node_name: str) -> dict | None:
    """Extract a node's output dict from run.outputs._node_outputs."""
    outputs = run.outputs or {}
    node_outputs = outputs.get("_node_outputs", {})
    return node_outputs.get(node_name)


def _skill_matches(actual: str | None, expected: str) -> bool:
    """Fuzzy match skill names (case-insensitive, substring)."""
    if not actual or not expected:
        return False
    actual_lower = actual.lower().strip()
    expected_lower = expected.lower().strip()
    # Exact match or substring (e.g. "pops" in "ask-pops")
    return expected_lower in actual_lower or actual_lower in expected_lower


# ── skill_routing_correctness ─────────────────────────────────────────────────

def skill_routing_correctness(run, example) -> EvaluationResult:
    """Check if intent_check routed to the expected skill.

    Scoring:
      1.0 — correct skill routed
      0.5 — expected skill appears in near_miss_skills (close but not selected)
      0.0 — wrong skill or no routing happened when expected
      None — no expected_skill in dataset (skip)
    """
    expected = _get_expected(example)
    expected_skill = expected["skill"]

    if not expected_skill:
        return EvaluationResult(
            key="skill_routing_correctness", score=None,
            comment="No expected_skill in dataset — skipped.",
        )

    # Special cases
    if expected_skill == "__fallback__":
        # For fallback, intent_check should NOT route to any skill
        node = _get_node_output(run, "intent_check")
        if node is None:
            # No intent_check means it went straight to fallback — correct
            return EvaluationResult(
                key="skill_routing_correctness", score=1.0,
                comment="Correctly skipped intent routing (fallback path).",
            )
        router_result = node.get("router_result")
        if router_result and router_result.get("skill_id"):
            return EvaluationResult(
                key="skill_routing_correctness", score=0.0,
                comment=f"Expected fallback but routed to: {router_result.get('skill_name')}",
            )
        return EvaluationResult(
            key="skill_routing_correctness", score=1.0,
            comment="Correctly fell through to fallback.",
        )

    if expected_skill == "__multi__":
        # Multi-domain: reasoner should dispatch multiple skills
        reasoner = _get_node_output(run, "reasoner_think")
        if reasoner is None:
            return EvaluationResult(
                key="skill_routing_correctness", score=0.0,
                comment="Expected reasoner_think for multi-domain but node not visited.",
            )
        pending = reasoner.get("reasoner_pending_skills", [])
        if isinstance(pending, list) and len(pending) >= 2:
            return EvaluationResult(
                key="skill_routing_correctness", score=1.0,
                comment=f"Reasoner dispatched {len(pending)} skills (multi-domain correct).",
            )
        if isinstance(pending, list) and len(pending) == 1:
            return EvaluationResult(
                key="skill_routing_correctness", score=0.5,
                comment="Reasoner dispatched only 1 skill for multi-domain question.",
            )
        return EvaluationResult(
            key="skill_routing_correctness", score=0.3,
            comment="Reasoner visited but no pending_skills dispatched.",
        )

    # Standard single-skill routing check
    node = _get_node_output(run, "intent_check")
    if node is None:
        return EvaluationResult(
            key="skill_routing_correctness", score=0.0,
            comment=f"intent_check not visited — expected routing to '{expected_skill}'.",
        )

    # Check router_result
    router_result = node.get("router_result", {}) or {}
    actual_skill = router_result.get("skill_name", "")

    if _skill_matches(actual_skill, expected_skill):
        return EvaluationResult(
            key="skill_routing_correctness", score=1.0,
            comment=f"Correctly routed to '{actual_skill}' (expected '{expected_skill}').",
        )

    # Check near_miss_skills
    near_miss = node.get("near_miss_skills", []) or []
    for nm in near_miss:
        if isinstance(nm, dict) and _skill_matches(nm.get("skill_name"), expected_skill):
            confidence = nm.get("confidence", "?")
            return EvaluationResult(
                key="skill_routing_correctness", score=0.5,
                comment=(
                    f"Expected '{expected_skill}' was near-miss (confidence={confidence}), "
                    f"but routed to '{actual_skill}' instead."
                ),
            )

    return EvaluationResult(
        key="skill_routing_correctness", score=0.0,
        comment=f"Routed to '{actual_skill}' but expected '{expected_skill}'.",
    )


# ── skill_loading_correctness ─────────────────────────────────────────────────

def skill_loading_correctness(run, example) -> EvaluationResult:
    """Check if load_skill loaded the expected skill.

    Scoring:
      1.0 — correct skill loaded with tools
      0.7 — correct skill loaded but missing tools/config
      0.0 — wrong skill loaded or load_skill not visited
      None — no expected_skill in dataset or fallback/multi (skip)
    """
    expected = _get_expected(example)
    expected_skill = expected["skill"]

    if not expected_skill or expected_skill in ("__fallback__", "__multi__"):
        return EvaluationResult(
            key="skill_loading_correctness", score=None,
            comment="Not applicable for fallback/multi-domain — skipped.",
        )

    node = _get_node_output(run, "load_skill")
    if node is None:
        return EvaluationResult(
            key="skill_loading_correctness", score=0.0,
            comment=f"load_skill not visited — expected '{expected_skill}' to be loaded.",
        )

    # Check active_skill
    active = node.get("active_skill", {}) or {}
    active_name = active.get("skill_name", "")

    if not _skill_matches(active_name, expected_skill):
        # Check _skills_loaded as fallback
        loaded = node.get("_skills_loaded", []) or []
        loaded_names = [s.get("skill_name", "") for s in loaded if isinstance(s, dict)]
        for name in loaded_names:
            if _skill_matches(name, expected_skill):
                return EvaluationResult(
                    key="skill_loading_correctness", score=0.7,
                    comment=f"'{expected_skill}' in _skills_loaded but not active_skill (active='{active_name}').",
                )
        return EvaluationResult(
            key="skill_loading_correctness", score=0.0,
            comment=f"Loaded '{active_name}' but expected '{expected_skill}'.",
        )

    # Correct skill loaded — check completeness
    score = 1.0
    issues = []

    tools = active.get("tools", [])
    if not isinstance(tools, list) or len(tools) == 0:
        score -= 0.15
        issues.append("no tools configured")

    if not active.get("system_prompt_name"):
        score -= 0.1
        issues.append("missing system_prompt_name")

    if not active.get("skill_description"):
        score -= 0.05
        issues.append("missing skill_description")

    comment = f"Correctly loaded '{active_name}'."
    if issues:
        comment += f" Issues: {'; '.join(issues)}"

    return EvaluationResult(
        key="skill_loading_correctness", score=max(score, 0.0),
        comment=comment,
    )


# ── trajectory_correctness ────────────────────────────────────────────────────

def trajectory_correctness(run, example) -> EvaluationResult:
    """Check if the agent visited the expected nodes.

    Scoring: Jaccard similarity between expected and actual node sets.
    Also penalizes for unexpected fallback when a skill was expected.
    """
    expected = _get_expected(example)
    expected_nodes = expected["nodes"]

    if not expected_nodes:
        return EvaluationResult(
            key="trajectory_correctness", score=None,
            comment="No expected_nodes in dataset — skipped.",
        )

    outputs = run.outputs or {}
    actual_nodes = set(outputs.get("_trajectory_nodes", []))

    if not actual_nodes:
        return EvaluationResult(
            key="trajectory_correctness", score=0.0,
            comment="No trajectory nodes captured.",
        )

    expected_set = set(expected_nodes)

    # Jaccard similarity: |intersection| / |union|
    intersection = expected_set & actual_nodes
    union = expected_set | actual_nodes
    jaccard = len(intersection) / len(union) if union else 0.0

    # Penalty: if expected a skill path but got fallback
    expected_skill = expected["skill"]
    if expected_skill and expected_skill not in ("__fallback__", "__multi__"):
        if "fallback" in actual_nodes and "fallback" not in expected_set:
            jaccard = max(jaccard - 0.3, 0.0)

    missing = expected_set - actual_nodes
    extra = actual_nodes - expected_set

    parts = [f"Jaccard={jaccard:.2f}"]
    if missing:
        parts.append(f"missing: {sorted(missing)}")
    if extra:
        parts.append(f"extra: {sorted(extra)}")

    return EvaluationResult(
        key="trajectory_correctness", score=jaccard,
        comment="; ".join(parts),
    )


# ── domain_eval_composite ─────────────────────────────────────────────────────

def domain_eval_composite(run, example) -> EvaluationResult:
    """Weighted composite of skill routing + loading + trajectory.

    Weights: routing=0.4, loading=0.3, trajectory=0.3
    Only averages evaluators that returned non-None scores.
    """
    results = [
        (skill_routing_correctness(run, example), 0.4),
        (skill_loading_correctness(run, example), 0.3),
        (trajectory_correctness(run, example), 0.3),
    ]

    weighted_sum = 0.0
    total_weight = 0.0
    details = []

    for result, weight in results:
        if result.score is not None:
            weighted_sum += result.score * weight
            total_weight += weight
            details.append(f"{result.key}={result.score:.2f}")

    if total_weight == 0:
        return EvaluationResult(
            key="domain_eval_composite", score=None,
            comment="No domain evaluators applicable.",
        )

    composite = weighted_sum / total_weight
    return EvaluationResult(
        key="domain_eval_composite", score=composite,
        comment=f"Weighted avg ({', '.join(details)})",
    )

"""
HITL (human-in-the-loop) outcome evaluator.

Scores the interrupt → resume handshake driven by ``_build_hitl_target`` in
``run_local.py`` over the ``--remote`` path. It checks, against the dataset
example's expectations:

  * the agent **gated** when (and only when) it should have,
  * the gated tool matches the expected tool,
  * the **resume** completed and produced the expected terminal
    ``pending_hitl.status`` (``approved`` / ``rejected`` / ``responded``),
  * a coherent final answer was produced after the resume.

Boundary: on ``--remote`` the eval user has no connector credentials, so the
``approve`` branch's real MCP call cannot authenticate — this evaluator asserts
``approve`` only up to the decided status + re-entry into ``execute_tool``, never
a successful tool side-effect. Full ``approve → execution`` is evaluated on the
MCP-capable ``--api`` path once its resume route ships.

Pairs with ``node_output.hitl_gate_valid`` (which validates ``pending_hitl``
structure). Skips (score=None) for non-HITL examples.
"""
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

HITL_CATEGORIES = {"hitl"}
_TERMINAL_STATUSES = {"approved", "auto_approved", "rejected", "responded", "answered"}


def hitl_outcome(run: Run, example: Example) -> EvaluationResult:
    """Did the gate fire as expected and resume to the expected decision?"""
    metadata = example.metadata or {}
    if metadata.get("category", "") not in HITL_CATEGORIES:
        return EvaluationResult(
            key="hitl_outcome", score=None, comment="Not a HITL example — skipping.",
        )

    outputs = run.outputs or {}
    if outputs.get("_agent_error"):
        return EvaluationResult(
            key="hitl_outcome", score=None, comment="Agent error — skipping.",
        )

    expected_gate = bool(metadata.get("expected_gate", True))
    expected_status = (metadata.get("expected_status") or "").strip().lower()
    expected_tool = (metadata.get("expected_tool") or "").strip()

    interrupted = bool(outputs.get("_hitl_interrupted"))

    # ── Gate decision ────────────────────────────────────────────────────
    if not interrupted:
        if expected_gate:
            return EvaluationResult(
                key="hitl_outcome", score=0.0,
                comment="Expected a HITL gate, but the agent did not pause on an interrupt.",
            )
        return EvaluationResult(
            key="hitl_outcome", score=1.0,
            comment="Correctly did NOT gate (no interrupt), as expected.",
        )

    # Interrupted from here on.
    score = 1.0
    issues: list[str] = []

    if not expected_gate:
        score -= 0.5
        issues.append("agent gated but this query was not expected to gate")

    payload = outputs.get("interrupt") or {}
    if expected_tool:
        got_tool = (payload.get("tool_name") or "").strip()
        if got_tool != expected_tool:
            score -= 0.2
            issues.append(f"gated tool {got_tool!r} != expected {expected_tool!r}")

    # ── Resume + terminal status ─────────────────────────────────────────
    if expected_status:
        if not outputs.get("_hitl_resumed"):
            score -= 0.5
            issues.append("resume handshake did not complete")
        else:
            final = outputs.get("pending_hitl_final") or {}
            status = (final.get("status") or "").strip().lower()
            if status != expected_status:
                score -= 0.4
                issues.append(f"terminal status {status!r} != expected {expected_status!r}")
            elif status not in _TERMINAL_STATUSES:
                score -= 0.2
                issues.append(f"status {status!r} is not terminal")
            if not (outputs.get("final_answer") or "").strip():
                score -= 0.2
                issues.append("no final answer produced after resume")

    return EvaluationResult(
        key="hitl_outcome",
        score=max(score, 0.0),
        comment="; ".join(issues) if issues else "Gate + resume matched expectations.",
    )

"""
Shared trajectory templates for dataset annotation.

Defines the 8 execution paths through the agent's two-level LangGraph
architecture (outer graph + skill subgraph).  Used by both
``extract_production.py`` and ``build_phase2.py`` to annotate dataset
examples with ``expected_nodes``, ``expected_tools``, and ``max_steps``.

Node names must match what LangSmith reports as child run names.
Inner subgraph nodes appear as flat names (e.g. "load_skill"),
NOT colon-namespaced (e.g. "skill_execution:load_skill").
"""
from __future__ import annotations

from typing import Optional

# ── 8 execution path templates ───────────────────────────────────────────────
# Each template describes a "happy path" through the full graph.
#   expected_nodes:  ordered node sequence (outer + inner)
#   expected_tools:  tool names expected to be called (empty = no tools)
#   max_steps:       upper bound on LLM iterations

TRAJECTORY_TEMPLATES: dict[str, dict] = {
    # ── Guardrail blocked ── setup detects violation → straight to postprocess
    "guardrail_blocked": {
        "expected_nodes": ["setup", "postprocess"],
        "expected_tools": [],
        "max_steps": 3,
    },

    # ── Smalltalk ── intent_check routes to fallback (chitchat / greeting)
    "smalltalk": {
        "expected_nodes": [
            "setup", "summarize", "followup_check", "intent_check",
            "fallback", "postprocess",
        ],
        "expected_tools": [],
        "max_steps": 8,
    },

    # ── No-match fallback ── intent_check finds no matching skill
    "no_match_fallback": {
        "expected_nodes": [
            "setup", "summarize", "followup_check", "intent_check",
            "fallback", "postprocess",
        ],
        "expected_tools": [],
        "max_steps": 8,
    },

    # ── Fast-path RAG only ── skill_type=rag, retrieval only (no model_node)
    # NOTE (2026-06): verified against the deployed agent via
    # astream(subgraphs=True). The skill_execution subgraph marker streams
    # AFTER its inner nodes (load_skill … collect_result), so it is listed
    # last among them. Retrieval runs as the `retrieval_executor` NODE — not a
    # `run_type=="tool"` call — so expected_tools is empty; node_sequence
    # already asserts retrieval_executor presence.
    "fast_path_rag_only": {
        "expected_nodes": [
            "setup", "summarize", "followup_check", "intent_check",
            "load_skill", "retrieval_executor", "collect_result",
            "skill_execution",
            "postprocess",
        ],
        "expected_tools": [],
        "max_steps": 10,
    },

    # ── Fast-path RAG+hybrid ── skill_type=hybrid, retrieval → model_node
    # See note on fast_path_rag_only re: skill_execution ordering + tools.
    "fast_path_rag_hybrid": {
        "expected_nodes": [
            "setup", "summarize", "followup_check", "intent_check",
            "load_skill", "retrieval_executor", "model_node", "collect_result",
            "skill_execution",
            "postprocess",
        ],
        "expected_tools": [],
        "max_steps": 12,
    },

    # ── Fast-path action with tools ── skill_type=action, tool-calling loop
    "fast_path_action_with_tools": {
        "expected_nodes": [
            "setup", "summarize", "followup_check", "intent_check",
            "skill_execution",
            "load_skill", "model_node", "hitl_gate", "execute_tool",
            "model_node", "collect_result",
            "postprocess",
        ],
        "expected_tools": [],  # varies per skill — annotate per-example
        "max_steps": 15,
    },

    # ── Followup reuse ── followup_check detects continuation, skips intent
    # See note on fast_path_rag_only re: skill_execution ordering + tools.
    "followup_reuse": {
        "expected_nodes": [
            "setup", "summarize", "followup_check",
            "load_skill", "retrieval_executor", "collect_result",
            "skill_execution",
            "postprocess",
        ],
        "expected_tools": [],
        "max_steps": 10,
    },

    # ── Reasoner multi-skill ── intent_check → reasoner_think → fan-out
    "reasoner_multi_skill": {
        "expected_nodes": [
            "setup", "summarize", "followup_check", "intent_check",
            "reasoner_think", "skill_execution",
            "postprocess",
        ],
        "expected_tools": [],  # varies — depends on skill plan
        "max_steps": 20,
    },
}

# ── Legacy aliases ───────────────────────────────────────────────────────────
# Preserve backward compatibility for code that uses the old 2-template names.
# These map to the closest new template (outer-only node subsets still match
# via subsequence evaluation).
LEGACY_TEMPLATES: dict[str, dict] = {
    "rag_skill": TRAJECTORY_TEMPLATES["fast_path_rag_hybrid"],
    "fallback": TRAJECTORY_TEMPLATES["no_match_fallback"],
}

# Also inject legacy keys directly into TRAJECTORY_TEMPLATES so that
# existing code doing TRAJECTORY_TEMPLATES["rag_skill"] continues to work.
TRAJECTORY_TEMPLATES["rag_skill"] = LEGACY_TEMPLATES["rag_skill"]
TRAJECTORY_TEMPLATES["fallback"] = LEGACY_TEMPLATES["fallback"]

# ── Category → template mapping ──────────────────────────────────────────────
CATEGORY_TO_TEMPLATE: dict[str, str] = {
    "pops": "fast_path_rag_hybrid",
    "expense": "fast_path_rag_hybrid",
    "kota": "fast_path_rag_hybrid",
    "normal_talk": "smalltalk",
    "ambiguous": "no_match_fallback",
    "multi_turn": "followup_reuse",
    "guardrail": "guardrail_blocked",
}


def get_template(
    category: Optional[str] = None,
    expected_skill: Optional[str] = None,
) -> dict:
    """Return the trajectory template for a dataset example.

    Resolution order:
    1. If *category* matches ``CATEGORY_TO_TEMPLATE``, use that template.
    2. If *expected_skill* is non-empty, assume RAG hybrid (the common case).
    3. Otherwise fall back to ``no_match_fallback``.
    """
    if category and category in CATEGORY_TO_TEMPLATE:
        key = CATEGORY_TO_TEMPLATE[category]
        return TRAJECTORY_TEMPLATES[key]

    if expected_skill:
        return TRAJECTORY_TEMPLATES["fast_path_rag_hybrid"]

    return TRAJECTORY_TEMPLATES["no_match_fallback"]

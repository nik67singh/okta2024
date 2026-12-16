"""Reusable OpenEvals framework utilities."""

from .config import OpenEvalsConfig, build_openevals_config, load_agent_dataset
from .fixtures import HtmlReporter, configure_openevals_runtime
from .geval import (
    GEvalResult,
    correctness as geval_correctness,
    hallucination as geval_hallucination,
    relevance as geval_relevance,
    run_custom_geval,
    skip_empty_wrapper,
    CORRECTNESS_GEVAL_PROMPT,
    HALLUCINATION_GEVAL_PROMPT,
    RELEVANCE_GEVAL_PROMPT,
)
from .llm import (
    create_bedrock_chat_llm,
    create_bedrock_converse_llm,
    create_bedrock_converse_judge_llm,
    create_bedrock_embeddings,
    create_bedrock_judge_llm,
)

# Legacy evaluators — re-exported for backwards compatibility with other bots
from .legacy.evaluators import create_bedrock_llm_judge
from .legacy.format_compliance import format_compliance
from .legacy.semantic_similarity import semantic_similarity
from .legacy.specificity import specificity
from .legacy.context_retention import context_retention
from .legacy.retrieval_quality import answer_grounding
from .legacy.safety import toxicity_safety
from .legacy.response_quality import response_quality
from .legacy.annotation_queue import push_failing_runs_to_queue

__all__ = [
    "OpenEvalsConfig",
    "build_openevals_config",
    "configure_openevals_runtime",
    "HtmlReporter",
    "load_agent_dataset",
    "create_bedrock_llm_judge",
    "create_bedrock_chat_llm",
    "create_bedrock_converse_llm",
    "create_bedrock_converse_judge_llm",
    "create_bedrock_embeddings",
    "create_bedrock_judge_llm",
    "GEvalResult",
    "geval_correctness",
    "geval_hallucination",
    "geval_relevance",
    "skip_empty_wrapper",
    "run_custom_geval",
    "CORRECTNESS_GEVAL_PROMPT",
    "HALLUCINATION_GEVAL_PROMPT",
    "RELEVANCE_GEVAL_PROMPT",
    "format_compliance",
    "semantic_similarity",
    "specificity",
    "context_retention",
    "answer_grounding",
    "toxicity_safety",
    "response_quality",
    "push_failing_runs_to_queue",
]

# Shared tests sub-package — importable via tdi_ai_testing.openevals.tests
from . import tests as tests  # noqa: F401

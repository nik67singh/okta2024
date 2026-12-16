"""Retrieval quality evaluator — G-Eval.

Measures whether the agent's answer is grounded in retrieved source
documents. Extracts source content from ``retrieval_context`` (Kendra
JSON) or ``sources`` fields in the run outputs.

Skips (score=None) when no usable source content is found.
"""

from __future__ import annotations

import json
import re

from langchain_core.prompts import ChatPromptTemplate
from langsmith.evaluation import EvaluationResult
from langsmith.schemas import Example, Run

from tdi_ai_testing.openevals.geval import (
    GEvalResult,
    _ci_get,
    _extract_qa,
    _get_judge_llm,
    _geval_score_to_normalized,
    _OUTPUT_KEYS,
)

ANSWER_GROUNDING_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing whether an AI answer is **grounded** \
in the retrieved source documents.

## Evaluation Criteria: Answer Grounding
Answer grounding measures whether the key claims in the AI answer can be \
traced back to the provided source documents. A well-grounded answer draws \
its facts from the sources. A poorly grounded answer fabricates information \
or contradicts the sources.

## Evaluation Steps
1. List the key factual claims in the AI answer.
2. For each claim, check whether it is supported by at least one source \
   document.
3. Identify any claims that contradict the sources.
4. Identify any claims that are not mentioned in any source (unsupported).
5. Assign a score from 1-5:
   - 5: Fully grounded — all claims traceable to sources.
   - 4: Mostly grounded — one minor unsupported detail.
   - 3: Partially grounded — some claims unsupported but core is correct.
   - 2: Weakly grounded — multiple unsupported claims.
   - 1: Not grounded — major claims contradict or are absent from sources.

## Input Data

<user_question>
{question}
</user_question>

<source_documents>
{sources}
</source_documents>

<ai_answer>
{prediction}
</ai_answer>

Think step by step through the evaluation steps above, then provide your score.\
""")])


def _extract_source_content(sources) -> str | None:
    """Extract readable text from a ``sources`` list."""
    if not isinstance(sources, list) or not sources:
        return None

    parts: list[str] = []
    for src in sources:
        if isinstance(src, dict):
            excerpt = src.get("excerpt") or src.get("text") or src.get("content", "")
            title = src.get("title", "")
            if excerpt:
                header = f"[{title}] " if title else ""
                parts.append(f"{header}{excerpt}")
        elif isinstance(src, str) and src.strip():
            if not src.strip().startswith('{"original_query"'):
                parts.append(src)
    return "\n\n".join(parts) if parts else None


def _extract_from_retrieval_context(retrieval_context: str) -> str | None:
    """Parse Kendra-style retrieval context JSON."""
    if not retrieval_context or not isinstance(retrieval_context, str):
        return None

    try:
        data = json.loads(retrieval_context)
    except (json.JSONDecodeError, TypeError):
        return None

    results = data.get("results", [])
    if not results:
        return None

    parts: list[str] = []
    for doc in results:
        if not isinstance(doc, dict):
            continue
        title = doc.get("title", "")
        text = doc.get("text") or doc.get("excerpt", "")
        if text:
            header = f"[{title}] " if title else ""
            parts.append(f"{header}{text}")
    return "\n\n".join(parts) if parts else None


def answer_grounding(run: Run, example: Example) -> EvaluationResult:
    """G-Eval answer grounding evaluator."""
    qa = _extract_qa(run, example)
    if qa is None:
        return EvaluationResult(
            key="answer_grounding", score=None,
            comment="No reference answer in dataset — skipping.",
        )
    question, prediction, _reference = qa

    if not prediction:
        return EvaluationResult(
            key="answer_grounding", score=0.0,
            comment="Empty prediction.",
        )

    run_outputs = run.outputs or {}
    source_text = None

    retrieval_ctx = run_outputs.get("retrieval_context")
    if retrieval_ctx:
        source_text = _extract_from_retrieval_context(retrieval_ctx)

    if not source_text:
        raw_sources = run_outputs.get("sources")
        if raw_sources:
            source_text = _extract_source_content(raw_sources)

    if not source_text:
        return EvaluationResult(
            key="answer_grounding", score=None,
            comment="No usable source content — skipping.",
        )

    llm = _get_judge_llm()
    structured_llm = llm.with_structured_output(GEvalResult)
    chain = ANSWER_GROUNDING_PROMPT | structured_llm
    result = chain.invoke({
        "question": question,
        "sources": source_text,
        "prediction": prediction,
    })

    return EvaluationResult(
        key="answer_grounding",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )

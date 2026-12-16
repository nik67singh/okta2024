"""
Retrieval quality evaluator — G-Eval.

Measures whether the agent's answer is grounded in retrieved sources rather
than fabricated. Distinct from the hallucination evaluator (which compares
against a reference answer); answer_grounding checks whether the answer
references or aligns with the actual retrieved documents from Kendra.

Source extraction priority:
1. ``retrieval_context`` — the full Kendra response JSON embedded in the
   agent state at the ``after_skill_execution`` node.  Contains an array
   of ``results`` with ``text``, ``title``, ``uri``, ``confidence``.
2. ``sources`` (top-level) — falls back to excerpt-based extraction if
   the excerpts contain real document content (not query metadata).

Skips (score=None) when the dataset example has no ``final_answer`` or
when no usable source content could be extracted.
"""
import json
import re

from langchain_core.prompts import ChatPromptTemplate
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

from evals.evaluators.llm_judge import (
    _extract_qa,
    _get_judge_llm,
    _geval_score_to_normalized,
    _run_geval,
    GEvalResult,
)

ANSWER_GROUNDING_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing whether an AI-generated answer is \
**grounded** in the sources it retrieved.

## Evaluation Criteria: Answer Grounding
Grounding measures whether the claims in the answer can be traced back to \
the retrieved source documents listed below. An answer is well-grounded if \
its key statements are supported by the sources. An answer is poorly grounded \
if it makes claims that go beyond what the sources contain.

## Evaluation Steps
1. Review the retrieved sources provided to the agent.
2. Identify the key factual claims in the AI answer.
3. For each claim, determine whether it is supported by one of the sources.
4. Check whether the answer introduces information not present in any source.
5. Assign a score from 1-5:
   - 5: Fully grounded — all claims traceable to sources.
   - 4: Mostly grounded — one minor unsupported elaboration.
   - 3: Partially grounded — core facts from sources but some unsupported detail.
   - 2: Weakly grounded — answer loosely related to sources but mostly unsupported.
   - 1: Not grounded — answer contradicts or ignores the sources entirely.

## Input Data

<user_question>
{question}
</user_question>

<retrieved_sources>
{sources}
</retrieved_sources>

<ai_answer>
{prediction}
</ai_answer>

Think step by step through the evaluation steps above, then provide your score.\
""")])


def _extract_from_retrieval_context(retrieval_context: str) -> str | None:
    """Parse the ``retrieval_context`` state field to extract Kendra documents.

    The field comes in one of two formats:
    1. Markdown-wrapped: starts with "## Pre-Fetched Knowledge Base Context"
       and contains ``[N] Document N\\n{JSON blob}`` blocks where JSON has
       ``query`` + ``result`` (singular) array with text/title/uri/confidence.
    2. Raw JSON: a dict with ``results`` (plural) array directly.

    Returns formatted source text, or None if parsing fails or no results.
    """
    if not retrieval_context:
        return None

    parts = []

    # Strategy 1: Find all JSON blobs embedded in markdown-wrapped context.
    # Look for lines that start with '{' and try to parse them as Kendra responses.
    json_candidates = []
    lines = retrieval_context.split("\n")
    buf = ""
    brace_depth = 0
    for line in lines:
        if not buf and line.strip().startswith("{"):
            buf = line
            brace_depth = line.count("{") - line.count("}")
        elif buf:
            buf += "\n" + line
            brace_depth += line.count("{") - line.count("}")
            if brace_depth <= 0:
                json_candidates.append(buf)
                buf = ""
                brace_depth = 0

    if buf:
        json_candidates.append(buf)

    for candidate in json_candidates:
        try:
            parsed = json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
        if not isinstance(parsed, dict):
            continue
        # Handle both "result" (singular, Kendra format) and "results" (plural)
        results = parsed.get("result") or parsed.get("results") or []
        if not isinstance(results, list):
            continue
        for doc in results:
            if not isinstance(doc, dict):
                continue
            text = doc.get("text", "")
            if not text:
                continue
            title = doc.get("title", "Untitled")
            uri = doc.get("uri", "")
            confidence = doc.get("confidence", "")
            header = f"[{len(parts) + 1}] {title}"
            if uri:
                header += f"\n    URL: {uri}"
            if confidence:
                header += f"\n    Confidence: {confidence}"
            parts.append(f"{header}\n{text}")

    if parts:
        return "\n\n".join(parts)

    # Strategy 2: Try parsing the entire text as JSON (legacy format).
    for candidate in (retrieval_context, retrieval_context.split("\n", 1)[-1]):
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                results = parsed.get("results") or parsed.get("result") or []
                if isinstance(results, list) and results:
                    for doc in results:
                        if not isinstance(doc, dict):
                            continue
                        text = doc.get("text", "")
                        if not text:
                            continue
                        title = doc.get("title", "Untitled")
                        uri = doc.get("uri", "")
                        confidence = doc.get("confidence", "")
                        header = f"[{len(parts) + 1}] {title}"
                        if uri:
                            header += f"\n    URL: {uri}"
                        if confidence:
                            header += f"\n    Confidence: {confidence}"
                        parts.append(f"{header}\n{text}")
                    break
        except (json.JSONDecodeError, ValueError):
            continue

    return "\n\n".join(parts) if parts else None


def _extract_source_content(sources: list) -> str | None:
    """Extract meaningful text content from agent source objects.

    The agent may return sources with real document excerpts or with
    Kendra query metadata (JSON strings starting with ``{"original_query"``).
    Returns concatenated excerpt text if any source has real content,
    or None if all sources are metadata-only.
    """
    excerpts = []
    for src in sources:
        if not isinstance(src, dict):
            continue
        excerpt = src.get("excerpt", "")
        if not excerpt:
            continue
        # Kendra query metadata looks like: {"original_query":null,"queries":[...]}
        stripped = excerpt.strip()
        if stripped.startswith("{") and "original_query" in stripped[:50]:
            continue  # metadata, not real content
        excerpts.append(excerpt)
    return "\n\n".join(excerpts) if excerpts else None


def answer_grounding(run: Run, example: Example) -> EvaluationResult:
    """G-Eval answer grounding evaluator — is the answer supported by sources?"""
    qa = _extract_qa(run, example)
    if qa is None:
        return EvaluationResult(key="answer_grounding", score=None,
                                comment="No scorable output — skipping (agent error or missing reference).")
    question, prediction, _reference = qa

    run_outputs = run.outputs or {}

    # Priority 1: retrieval_context — full Kendra response with document text.
    retrieval_context = run_outputs.get("retrieval_context", "")
    sources_text = _extract_from_retrieval_context(retrieval_context)

    # Priority 2: top-level sources (only if excerpts have real content).
    if sources_text is None:
        sources = run_outputs.get("sources", [])
        if sources:
            sources_text = _extract_source_content(sources)

    if sources_text is None:
        return EvaluationResult(
            key="answer_grounding", score=None,
            comment="No usable source content in retrieval_context or sources — skipping.",
        )

    result = _run_geval(
        ANSWER_GROUNDING_PROMPT, question, prediction, reference="",
        sources=sources_text,
    )
    if result is None:
        return EvaluationResult(key="answer_grounding", score=None,
                                comment="LLM judge failed to produce valid output after retries — skipping.")

    return EvaluationResult(
        key="answer_grounding",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )

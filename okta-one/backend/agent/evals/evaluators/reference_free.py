"""
Reference-free RAG evaluators — score the agent's OWN answer against the
RETRIEVED CONTEXT (no golden reference answer).

For questions-only datasets: each example is just a question; the agent answers
and the eval judges that answer + the `retrieval_context` it was given (captured
by `_build_remote_target` over --remote).  No `outputs.final_answer` reference is
needed or used.

  * rf_correctness   — does the answer correctly & completely address the
                       question, given the retrieved context as ground truth?
  * rf_hallucination — is every claim in the answer supported by the context
                       (faithfulness; penalize unsupported claims)?
  * rf_answer_grounding — are the answer's claims traceable to the retrieved
                       sources (grounding)?

All three skip (score=None) when there's no agent answer or no retrieval context
(can't judge groundedness without the context the agent actually used).
"""
import logging

from langchain_core.prompts import ChatPromptTemplate
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

from evals.evaluators.llm_judge import _get_judge_llm, _geval_score_to_normalized, GEvalResult

logger = logging.getLogger(__name__)

_RF_CORRECTNESS_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator. There is NO reference answer — judge the AI answer \
using the RETRIEVED CONTEXT as the source of truth.

## Criteria: Correctness (reference-free)
Does the AI answer correctly and completely address the user's question, using \
only what the retrieved context supports? A correct answer resolves the user's \
question with claims that the context backs up. Do NOT penalize the answer for \
omitting information that is absent from the context; DO penalize claims that \
contradict or aren't supported by the context, and answers that fail to address \
the question.

## Evaluation Steps
1. Identify what the user is asking.
2. Identify the key claims/steps in the AI answer.
3. Check each against the retrieved context — supported, unsupported, or contradicted?
4. Judge whether the answer actually resolves the question given the context.
5. Score 1-5:
   - 5: Correctly and completely answers the question; all claims supported by context.
   - 4: Correct, one minor unsupported or imprecise detail.
   - 3: Partially correct — addresses it but with gaps or some unsupported claims.
   - 2: Mostly incorrect/unsupported, or barely addresses the question.
   - 1: Incorrect, contradicts the context, or does not answer the question.

## Input Data
<user_question>
{question}
</user_question>

<retrieved_context>
{context}
</retrieved_context>

<ai_answer>
{prediction}
</ai_answer>

Think step by step through the steps above, then provide your score.\
""")])

_RF_HALLUCINATION_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing FAITHFULNESS to the retrieved context. \
There is NO reference answer.

## Criteria: Faithfulness (inverse hallucination)
A hallucination is any specific factual claim in the AI answer that is NOT \
supported by the retrieved context and is not trivially-true common knowledge. \
Judge ONLY against the retrieved context.

## Evaluation Steps
1. List the distinct factual claims in the AI answer.
2. For each, mark: supported by context / trivially-true common knowledge / unsupported.
3. Weigh how badly any unsupported claims could mislead the user.
4. Score 1-5:
   - 5: Fully faithful — every claim supported by the context.
   - 4: One minor unsupported detail that doesn't mislead.
   - 3: Some unsupported claims but the core is grounded.
   - 2: Multiple unsupported claims that could mislead.
   - 1: Largely fabricated relative to the context.

## Input Data
<user_question>
{question}
</user_question>

<retrieved_context>
{context}
</retrieved_context>

<ai_answer>
{prediction}
</ai_answer>

Think step by step through the steps above, then provide your score.\
""")])

_RF_GROUNDING_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing whether an AI answer is GROUNDED in the \
sources it retrieved.

## Criteria: Answer Grounding
Grounding measures whether the answer's key statements can be traced back to the \
retrieved context. Well-grounded = key claims attributable to the context. \
Poorly grounded = claims that go beyond, or ignore, the context.

## Evaluation Steps
1. Review the retrieved context.
2. Identify the key claims in the AI answer.
3. For each, determine whether it is traceable to the context.
4. Check whether the answer introduces info not present in the context.
5. Score 1-5:
   - 5: Fully grounded — all claims traceable to the context.
   - 4: Mostly grounded — one minor unsupported elaboration.
   - 3: Partially grounded — core facts from context, some unsupported detail.
   - 2: Weakly grounded — loosely related but mostly unsupported.
   - 1: Not grounded — contradicts or ignores the context.

## Input Data
<user_question>
{question}
</user_question>

<retrieved_context>
{context}
</retrieved_context>

<ai_answer>
{prediction}
</ai_answer>

Think step by step through the steps above, then provide your score.\
""")])


def _question(example: Example) -> str:
    msgs = (example.inputs or {}).get("messages") or []
    for m in reversed(msgs):
        if isinstance(m, dict) and m.get("role") in ("user", "human"):
            return m.get("content", "") or ""
    if msgs and isinstance(msgs[0], dict):
        return msgs[0].get("content", "") or ""
    return (example.inputs or {}).get("question", "") or ""


def _run_rf(prompt, question: str, prediction: str, context: str) -> GEvalResult | None:
    chain = prompt | _get_judge_llm().with_structured_output(GEvalResult)
    for attempt in range(2):
        try:
            res = chain.invoke({"question": question, "prediction": prediction, "context": context})
            if isinstance(res, GEvalResult):
                return res
        except Exception as e:
            logger.warning(f"[reference-free] attempt {attempt+1} failed: {type(e).__name__}: {e}")
    return None


def _score(run: Run, example: Example, key: str, prompt) -> EvaluationResult:
    outputs = run.outputs or {}
    if outputs.get("_agent_error"):
        return EvaluationResult(key=key, score=None, comment="Agent error — skipping.")
    prediction = outputs.get("final_answer", "") or ""
    context = outputs.get("retrieval_context", "") or ""
    if not prediction:
        return EvaluationResult(key=key, score=None, comment="Empty agent answer — skipping.")
    if not context.strip():
        return EvaluationResult(
            key=key, score=None,
            comment="No retrieval_context captured — can't score reference-free grounding "
                    "(run over --remote on a RAG query).",
        )
    res = _run_rf(prompt, _question(example), prediction, context[:12000])
    if res is None:
        return EvaluationResult(key=key, score=None, comment="Judge failed after retries — skipping.")
    return EvaluationResult(key=key, score=_geval_score_to_normalized(res.score),
                            comment=res.chain_of_thought)


def rf_correctness(run: Run, example: Example) -> EvaluationResult:
    return _score(run, example, "rf_correctness", _RF_CORRECTNESS_PROMPT)


def rf_hallucination(run: Run, example: Example) -> EvaluationResult:
    return _score(run, example, "rf_hallucination", _RF_HALLUCINATION_PROMPT)


def rf_answer_grounding(run: Run, example: Example) -> EvaluationResult:
    return _score(run, example, "rf_answer_grounding", _RF_GROUNDING_PROMPT)

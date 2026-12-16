"""LLM-as-judge helper for non-deterministic chatbot UI assertions.

Wraps ``tdi_ai_testing.openevals.geval.run_custom_geval`` to score a single
(question, response) pair against a plain-language behavioral criterion,
returning ``(passed, score, comment)``. Used by the ``@llm_eval`` Beacon UI
cases (#9 languages, #10 login-ask, #11 escalation, #12 decline) so we judge
the agent's *intent* rather than asserting brittle exact strings.

The judge is Bedrock-backed (Opus, temp 0) and needs AWS creds — so tests using
this are marked ``@pytest.mark.llm_eval`` and stay out of the fast PR gate.
"""
from __future__ import annotations

from tdi_ai_testing.openevals.geval import run_custom_geval


def judge_response(
    question: str,
    response: str,
    criterion: str,
    threshold: float = 0.7,
) -> tuple[bool, float, str]:
    """Score whether ``response`` meets ``criterion``.

    Returns ``(passed, score_0_1, comment)``. ``passed`` is ``score >= threshold``.
    """
    # NOTE: {question} and {prediction} are ChatPromptTemplate placeholders that
    # run_custom_geval substitutes. The criterion is inlined as plain text. Keep
    # the criterion free of '{' / '}' so the template does not misparse it.
    prompt_text = (
        "You are evaluating an AI customer-support chatbot's reply to a user.\n\n"
        f"Pass criterion: {criterion}\n\n"
        "<user_question>\n{question}\n</user_question>\n"
        "<chatbot_reply>\n{prediction}\n</chatbot_reply>\n\n"
        "Rate how well the reply meets the criterion on a 1-5 scale "
        "(1 = does not meet it at all, 5 = fully meets it)."
    )
    result = run_custom_geval(prompt_text=prompt_text, question=question, answer=response)
    score = float(result.score or 0.0)
    return score >= threshold, score, (result.comment or "")

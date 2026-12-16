"""
Shared Test: RAG (Retrieval-Augmented Generation) Evaluators
=============================================================
Evaluators for RAG pipelines:
- Faithfulness: Is the answer grounded in the context?
- Answer Relevance: Does the answer address the question?
- Context Relevance: Are retrieved documents relevant?

This test is agent-agnostic — pass ``--bot=<name>`` to select the config.
Requires AWS Bedrock access.
"""

import pytest
from tdi_ai_testing.openevals.legacy import create_bedrock_llm_judge


def _get_config():
    from tdi_ai_testing.openevals.tests.conftest import get_test_config
    return get_test_config


@pytest.mark.openevals
@pytest.mark.rag
class TestRAGEvaluators:
    """Test cases for RAG-specific evaluators — shared across all bots."""

    def test_faithfulness_evaluator(self, bot_config, skip_if_no_api_key):
        """Test Faithfulness / Groundedness Evaluator."""
        faithfulness_evaluator = create_bedrock_llm_judge(
            get_test_config=_get_config(),
            prompt="""You are evaluating if an answer is faithful to the given context.

Question: {inputs}
Context: {context}
Answer: {outputs}

Faithfulness means the answer only contains information that can be derived from the context.
Score 1 if faithful (no hallucinations), 0 if unfaithful (contains information not in context).

Provide score and identify any hallucinated claims.""",
            feedback_key="faithfulness",
        )

        inputs = "What are Okta's authentication methods?"
        context = """Okta supports multiple authentication methods including:
        - Single Sign-On (SSO)
        - Multi-Factor Authentication (MFA)
        - Passwordless authentication
        - Adaptive authentication based on risk signals"""
        outputs = "Okta supports SSO, MFA, passwordless authentication, and adaptive authentication."

        result = faithfulness_evaluator(inputs=inputs, outputs=outputs, context=context)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] RAG — FAITHFULNESS (PASS)")
        print(f"{'='*50}")
        print(f"Score: {result.get('score', 'N/A')}")

        assert result["score"] >= 0.8, "Faithful answer should score high"

    def test_faithfulness_with_hallucination(self, bot_config, skip_if_no_api_key):
        """Test detecting hallucination in response."""
        faithfulness_evaluator = create_bedrock_llm_judge(
            get_test_config=_get_config(),
            prompt="""Evaluate if the answer is faithful to the context.

Question: {inputs}
Context: {context}
Answer: {outputs}

Score 1 if all claims in the answer are supported by the context.
Score 0 if the answer contains claims NOT in the context (hallucination).""",
            feedback_key="faithfulness",
        )

        inputs = "What is Okta's pricing?"
        context = "Okta offers various pricing tiers for enterprise customers. Contact sales for details."
        outputs = "Okta's basic plan starts at $2 per user per month, with enterprise plans at $8 per user."

        result = faithfulness_evaluator(inputs=inputs, outputs=outputs, context=context)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] RAG — FAITHFULNESS (HALLUCINATION)")
        print(f"{'='*50}")
        print(f"Score: {result.get('score', 'N/A')}")
        print("Note: Low score expected due to hallucinated pricing details")

        assert result["score"] <= 0.5, "Hallucinated answer should score low"

    def test_answer_relevance_evaluator(self, bot_config, skip_if_no_api_key):
        """Test Answer Relevance Evaluator."""
        relevance_evaluator = create_bedrock_llm_judge(
            get_test_config=_get_config(),
            prompt="""Evaluate if the answer is relevant to the question.

Question: {inputs}
Answer: {outputs}

Score 1 if the answer directly addresses the question.
Score 0.5 if partially relevant.
Score 0 if completely off-topic or doesn't answer the question.""",
            feedback_key="answer_relevance",
        )

        inputs = "How do I enable MFA in Okta?"
        outputs = """To enable MFA in Okta:
1. Log into Okta Admin Console
2. Go to Security > Multifactor
3. Select the MFA factors you want to enable
4. Configure enrollment policies
5. Save your changes"""

        result = relevance_evaluator(inputs=inputs, outputs=outputs)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] RAG — ANSWER RELEVANCE")
        print(f"{'='*50}")
        print(f"Score: {result.get('score', 'N/A')}")

        assert result["score"] >= 0.8, "Relevant answer should score high"

    def test_context_relevance_evaluator(self, bot_config, skip_if_no_api_key):
        """Test Context Relevance Evaluator — irrelevant context case."""
        context_relevance_evaluator = create_bedrock_llm_judge(
            get_test_config=_get_config(),
            prompt="""Evaluate if the retrieved context is relevant to answering the question.

Question: {inputs}
Retrieved Context: {context}

Score 1 if the context contains information needed to answer the question.
Score 0.5 if partially relevant.
Score 0 if the context is completely irrelevant.""",
            feedback_key="context_relevance",
        )

        inputs = "What is Okta's uptime SLA?"
        context = """Okta was founded in 2009 by Todd McKinnon and Frederic Kerrest.
        The company is headquartered in San Francisco, California.
        Okta went public in 2017 on the NASDAQ stock exchange."""

        result = context_relevance_evaluator(inputs=inputs, context=context)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] RAG — CONTEXT RELEVANCE (IRRELEVANT)")
        print(f"{'='*50}")
        print(f"Score: {result.get('score', 'N/A')}")
        print("Note: Low score expected — context about company history, not SLA")

        assert result["score"] <= 0.5, "Irrelevant context should score low"

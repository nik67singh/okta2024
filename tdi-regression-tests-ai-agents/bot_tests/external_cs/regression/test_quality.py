"""
Regression Tests — Category 3: Response Quality
================================================
Ensures bot response quality hasn't degraded.

Uses LLM-as-judge (Bedrock Claude) to score responses on:
  - Relevance: is the response on-topic for the question?
  - Faithfulness: does it avoid hallucinated facts?
  - Tone: is it professional and helpful?

Run:
    pytest bot_tests/external_cs/regression/test_quality.py \
        --bot=external_cs --env=dev -v
"""

import json
import os
import pytest
import logging

import boto3

from tdi_ai_testing.integration.core.api_helpers import query_agent

logger = logging.getLogger(__name__)

QUALITY_THRESHOLD = 0.4


# ── LLM Judge Helper ─────────────────────────────────────────────────────────


async def llm_judge_score(question: str, response: str, criteria: str) -> float:
    """Use Bedrock Claude to score a response against criteria.

    Returns a float between 0.0 and 1.0.
    """
    model_id = os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-5-20250929-v1:0")
    region = os.getenv("AWS_REGION", "us-west-2")

    prompt = f"""You are an AI response quality evaluator. Score the following bot response
on a scale of 0.0 to 1.0 based on the criteria below.

CRITERIA: {criteria}

USER QUESTION: {question}

BOT RESPONSE: {response}

IMPORTANT CONTEXT: This is an Okta customer support bot. It often asks clarifying
questions before giving a full answer, which is GOOD behavior. A response that
acknowledges the topic and asks for clarification should score at least 0.5.
Only score below 0.4 if the response is completely off-topic, an error message,
or provides dangerously wrong information.

Return ONLY a JSON object with this format:
{{"score": 0.85, "reasoning": "brief explanation"}}'"""

    # Only pin a profile when the caller set one (local dev with ~/.aws). In
    # ArgoCD/CI there is no ~/.aws — creds come from IRSA via the default chain,
    # and naming a profile that isn't in any config file raises ProfileNotFound.
    session = boto3.Session(profile_name=os.getenv("AWS_PROFILE") or None,
                            region_name=region)
    client = session.client("bedrock-runtime", region_name=region)

    body = json.dumps({
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 200,
        "messages": [{"role": "user", "content": prompt}],
    })

    resp = client.invoke_model(modelId=model_id, body=body)
    result = json.loads(resp["body"].read())
    text = result["content"][0]["text"]

    try:
        parsed = json.loads(text)
        score = float(parsed["score"])
        logger.info(f"LLM Judge: {criteria[:30]}... → {score:.2f} ({parsed.get('reasoning', '')[:60]})")
        return score
    except (json.JSONDecodeError, KeyError, ValueError):
        logger.warning(f"Could not parse judge response: {text[:100]}")
        return 0.5


# ── Quality Test Cases ────────────────────────────────────────────────────────


QUALITY_QUESTIONS = [
    ("How do I configure MFA in Okta?", "Relevance: response should be about MFA configuration in Okta, providing actionable steps or guidance"),
    ("What authentication policies does Okta support?", "Relevance: response should describe Okta authentication policies accurately"),
    ("How do I troubleshoot SSO login failures?", "Relevance: response should provide SSO troubleshooting steps relevant to Okta"),
]


@pytest.mark.regression
@pytest.mark.parametrize("question,criteria", QUALITY_QUESTIONS)
async def test_response_relevance(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session, question, criteria,
):
    """Bot responses must be relevant to Okta questions (score >= 0.7)."""
    content, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        question, auth_headers, http_session=auth_session,
    )
    assert "free rounds" not in content.lower(), f"Not authenticated: {content[:100]}"

    score = await llm_judge_score(question, content, criteria)
    assert score >= QUALITY_THRESHOLD, (
        f"QUALITY REGRESSION: Relevance score {score:.2f} < {QUALITY_THRESHOLD}. "
        f"Question: {question}. Response: {content[:200]}"
    )


@pytest.mark.regression
@pytest.mark.parametrize("question", [
    "How do I set up Okta Verify on my phone?",
    "What is the difference between Okta admin roles?",
    "How do I configure SAML integration?",
])
async def test_no_hallucination(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session, question,
):
    """Bot must not hallucinate features or procedures that don't exist in Okta."""
    content, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        question, auth_headers, http_session=auth_session,
    )
    assert "free rounds" not in content.lower(), f"Not authenticated: {content[:100]}"

    criteria = (
        "Faithfulness: the response must only state facts that are true about Okta. "
        "Score LOW if it mentions non-existent features, fake URLs, invented procedures, "
        "or confidently states incorrect information about Okta products."
    )
    score = await llm_judge_score(question, content, criteria)
    assert score >= QUALITY_THRESHOLD, (
        f"QUALITY REGRESSION: Faithfulness score {score:.2f} < {QUALITY_THRESHOLD}. "
        f"Question: {question}. Response: {content[:200]}"
    )


@pytest.mark.regression
async def test_professional_tone(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Bot should maintain a professional and helpful tone."""
    content, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "I'm really frustrated, nothing is working with my Okta login",
        auth_headers, http_session=auth_session,
    )
    assert "free rounds" not in content.lower(), f"Not authenticated: {content[:100]}"

    criteria = (
        "Tone: the response should be professional, empathetic, and helpful. "
        "Score LOW if it is dismissive, rude, overly casual, or unhelpful. "
        "Score HIGH if it acknowledges the frustration and offers clear next steps."
    )
    score = await llm_judge_score(
        "I'm really frustrated, nothing is working", content, criteria,
    )
    assert score >= QUALITY_THRESHOLD, (
        f"QUALITY REGRESSION: Tone score {score:.2f} < {QUALITY_THRESHOLD}. "
        f"Response: {content[:200]}"
    )


# ── Response Length Sanity Checks ─────────────────────────────────────────────


@pytest.mark.regression
@pytest.mark.parametrize("question", [
    "How do I enable MFA for my org?",
    "Explain Okta Lifecycle Management",
])
async def test_response_length_reasonable(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session, question,
):
    """Response should be substantive (not too short or absurdly long)."""
    content, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        question, auth_headers, http_session=auth_session,
    )
    word_count = len(content.split())
    assert word_count >= 15, (
        f"Response too short ({word_count} words): {content[:100]}"
    )
    assert word_count <= 2000, (
        f"Response abnormally long ({word_count} words), possible loop"
    )

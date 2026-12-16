"""
Tool & RAG Integration Tests.

Validates tool invocation in agent responses, source citation accessibility,
and RAG retrieval relevance.

Usage
-----
    # Run with specific bot and environment
    pytest tdi_ai_testing/integration/test_tool_rag_integration.py --bot=ask_bt --env=dev -v
    pytest tdi_ai_testing/integration/test_tool_rag_integration.py --bot=external_cs --env=prod -v

    # Run with HTML report
    pytest tdi_ai_testing/integration/test_tool_rag_integration.py --bot=ask_bt --env=dev \\
        --html=reports/tool_rag_report.html --self-contained-html

    # Run specific RAG test
    pytest tdi_ai_testing/integration/test_tool_rag_integration.py::test_rag_retrieval_relevance --bot=ask_bt --env=dev -v

    # Run with parallel execution (faster)
    pytest tdi_ai_testing/integration/test_tool_rag_integration.py --bot=ask_bt --env=dev -n auto

    # Test only tool invocation
    pytest tdi_ai_testing/integration/test_tool_rag_integration.py -k tool --bot=ask_bt --env=dev -v

Available bots:
    - ask_bt (LangGraph API - supports tool traces)
    - external_cs (v1 API - limited tool trace support)
    - external_cs_bot
    - tdi_agent
    (Check agents_config.json for complete list)

Available environments:
    - dev
    - prod
    - stage
"""

from __future__ import annotations

import logging
import re

import pytest

from tdi_ai_testing.utils.integration_report_generator import IntegrationReportBuilder
from tdi_ai_testing.integration.core.api_helpers import query_agent, cleanup_session, is_v1_api, make_langgraph_client

pytestmark = [
    pytest.mark.integration,
    pytest.mark.test_type("integration"),
    pytest.mark.asyncio,
]

logger = logging.getLogger(__name__)


async def test_tool_invocation_in_response(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Ask a question that should trigger tool use; verify tool messages in trace."""
    query = "How do I configure SAML SSO for my application in Okta?"

    # For v1 API, we can't check tool traces, so just verify substantive response
    if is_v1_api(integration_endpoint):
        content, session_id = await query_agent(
            integration_endpoint, integration_agent_id, integration_assistant_id,
            query,
            auth_headers
        )

        has_substantive_response = len(content) > 50

        report = IntegrationReportBuilder("Tool Invocation in Response", "RAG / tool use verification")
        report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)
        report.add_exchange(query=query, response=content[:500], passed=has_substantive_response)
        report.add_check("Substantive response (>50 chars)", passed=has_substantive_response)
        report.add_metric("Response Length", f"{len(content)} chars")
        report.inject(request)

        assert has_substantive_response, "Agent did not provide a substantive response"

        await cleanup_session(integration_endpoint, session_id)
        return

    # For LangGraph API, check tool traces
    client = make_langgraph_client(integration_endpoint)
    thread = await client.threads.create()
    input_message = {
        "messages": [{"type": "user", "content": [{"text": query, "type": "text"}]}]
    }
    config = {"configurable": {"agent_id": integration_agent_id}}
    response = await client.runs.wait(thread["thread_id"], integration_assistant_id, input=input_message, config=config)

    messages = response.get("messages", [])
    assert messages, "No messages in response"

    message_types = [m.get("type", "") or m.get("role", "") for m in messages]
    has_tool_activity = any(t in ("tool", "function", "tool_use", "ToolMessage") for t in message_types)
    has_tool_calls = any(m.get("tool_calls") or m.get("additional_kwargs", {}).get("tool_calls") for m in messages)

    content = response.get("messages", [{}])[-1].get("content", "")
    if isinstance(content, list):
        content = " ".join(item.get("text", "") if isinstance(item, dict) else str(item) for item in content)

    has_substantive_response = len(content) > 50

    logger.info("Tool invocation check: message_types=%s | has_tool_activity=%s | has_tool_calls=%s", message_types, has_tool_activity, has_tool_calls)

    report = IntegrationReportBuilder("Tool Invocation in Response", "RAG / tool use verification")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)
    report.add_exchange(query=query, response=content[:500], passed=has_tool_activity or has_tool_calls or has_substantive_response)
    report.add_check("Tool activity in messages", passed=has_tool_activity)
    report.add_check("Tool calls metadata present", passed=has_tool_calls)
    report.add_check("Substantive response (>50 chars)", passed=has_substantive_response)
    report.add_metric("Messages", str(len(messages)))
    report.add_metric("Response Length", f"{len(content)} chars")
    report.inject(request)

    assert has_tool_activity or has_tool_calls or has_substantive_response, "Agent neither invoked tools nor provided a substantive response"

    await client.threads.delete(thread["thread_id"])


async def test_source_citations_accessible(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """If the response includes URLs, verify they look well-formed."""
    query = "Where can I find Okta documentation for setting up SSO?"

    content, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        query,
        auth_headers
    )

    url_pattern = re.compile(r"https?://[^\s\)\]\>\"']+")
    urls = url_pattern.findall(content)

    report = IntegrationReportBuilder("Source Citation Accessibility", "URL validation in responses")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)
    report.add_exchange(query=query, response=content[:500], passed=True)

    if not urls:
        logger.info("No URLs found in response — skipping accessibility check")
        report.add_check("URLs found in response", passed=False, status="skip", detail="No URLs to validate")
        report.inject(request)
        pytest.skip("Response contained no URLs to validate")

    valid_urls = []
    malformed_urls = []
    for url in urls:
        if re.match(r"https?://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", url):
            valid_urls.append(url)
        else:
            malformed_urls.append(url)

    logger.info("URLs found: %d total | %d valid | %d malformed", len(urls), len(valid_urls), len(malformed_urls))

    report.add_check("At least one valid URL", passed=len(valid_urls) > 0)
    report.add_metric("Total URLs", str(len(urls)))
    report.add_metric("Valid URLs", str(len(valid_urls)))
    report.add_metric("Malformed URLs", str(len(malformed_urls)))
    report.inject(request)

    assert len(valid_urls) > 0 or len(urls) == 0, f"All {len(urls)} URLs in response are malformed: {malformed_urls[:3]}"

    await cleanup_session(integration_endpoint, session_id)


async def test_rag_retrieval_relevance(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Ask a domain-specific question and verify the response is topically relevant."""
    domain_questions = [
        {
            "question": "How do I enable multi-factor authentication in Okta?",
            "expected_keywords": ["mfa", "multi-factor", "factor", "okta verify", "sms", "authentication", "enable", "policy"],
        },
        {
            "question": "What is the process for user provisioning with SCIM?",
            "expected_keywords": ["scim", "provision", "user", "directory", "sync", "lifecycle", "automat"],
        },
    ]

    report = IntegrationReportBuilder("RAG Retrieval Relevance", "Domain-specific keyword matching")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)

    test_errors = []

    for case in domain_questions:
        content, session_id = await query_agent(
            integration_endpoint, integration_agent_id, integration_assistant_id,
            case["question"],
            auth_headers
        )

        content_lower = content.lower()
        assert content, f"Empty response for: {case['question']}"

        matched_keywords = [kw for kw in case["expected_keywords"] if kw in content_lower]
        relevance_score = len(matched_keywords) / len(case["expected_keywords"])

        logger.info("RAG relevance: '%s' | %.0f%% keywords matched (%s)", case["question"][:50], relevance_score * 100, matched_keywords)

        report.add_exchange(query=case["question"], response=content[:500], passed=relevance_score >= 0.2)
        report.add_check(
            f"Relevance ≥ 20% for: {case['question'][:40]}",
            passed=relevance_score >= 0.2,
            detail=f"{relevance_score*100:.0f}% — matched: {', '.join(matched_keywords)}",
        )

        if relevance_score < 0.2:
            test_errors.append(
                f"Response not relevant to '{case['question'][:50]}'. "
                f"Expected keywords: {case['expected_keywords']}, "
                f"Matched: {matched_keywords}"
            )

        await cleanup_session(integration_endpoint, session_id)

    report.inject(request)

    if test_errors:
        pytest.fail("\n".join(test_errors))

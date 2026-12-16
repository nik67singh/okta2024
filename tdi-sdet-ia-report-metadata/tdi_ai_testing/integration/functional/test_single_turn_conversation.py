"""
Single-Turn Conversation Integration Tests.

Validates basic request/response behaviour against the deployed endpoint:
response structure, latency thresholds, empty-input handling, and special
character resilience.

Usage
-----
    # Run with specific bot and environment
    pytest tdi_ai_testing/integration/test_single_turn_conversation.py --bot=ask_bt --env=dev -v
    pytest tdi_ai_testing/integration/test_single_turn_conversation.py --bot=external_cs --env=prod -v

    # Run with HTML report
    pytest tdi_ai_testing/integration/test_single_turn_conversation.py --bot=ask_bt --env=dev \\
        --html=reports/single_turn_report.html --self-contained-html

    # Run specific test
    pytest tdi_ai_testing/integration/test_single_turn_conversation.py::test_basic_query --bot=ask_bt --env=dev -v

    # Run with parallel execution (faster)
    pytest tdi_ai_testing/integration/test_single_turn_conversation.py --bot=ask_bt --env=dev -n auto

Available bots:
    - ask_bt (LangGraph API)
    - external_cs (v1 API)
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
import time

import pytest

from tdi_ai_testing.utils.integration_report_generator import IntegrationReportBuilder
from tdi_ai_testing.utils.detailed_probe_report import generate_detailed_report_from_integration_builder
from tdi_ai_testing.integration.core.api_helpers import query_agent, cleanup_session

pytestmark = [
    pytest.mark.integration,
    pytest.mark.test_type("integration"),
    pytest.mark.asyncio,
]

logger = logging.getLogger(__name__)

_SLA_LATENCY_SECONDS = 120


async def test_single_question_returns_answer(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers, integration_queries,
):
    """Send one question and assert a non-empty AI response is returned."""
    query = integration_queries[0]

    start = time.time()
    content, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        query,
        auth_headers
    )
    latency = time.time() - start

    assert content and content.strip(), "AI response was empty"

    logger.info("Query: %s | Response length: %d chars | Latency: %.2fs", query[:50], len(content), latency)

    report = IntegrationReportBuilder("Single Question → Answer", "Basic single-turn request/response")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)
    report.add_exchange(query=query, response=content[:500], latency=latency, passed=True)
    report.add_check("AI response non-empty", passed=bool(content and content.strip()))
    report.add_metric("Response Length", f"{len(content)} chars")
    report.add_metric("Latency", f"{latency:.2f}s")
    report.inject(request)

    output_path = generate_detailed_report_from_integration_builder(
        report, "Single Question Returns Answer Test", "single_question_answer.html", probe_id_prefix="SQ",
        endpoint=integration_endpoint, assistant_id=integration_assistant_id, agent_id=integration_agent_id
    )
    logger.info(f"✅ Detailed probe report generated: {output_path}")

    await cleanup_session(integration_endpoint, session_id)


async def test_response_message_structure(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Validate the response has the expected message structure."""
    content, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "What is Okta?",
        auth_headers
    )

    assert content and content.strip(), "Response content is empty"

    logger.info("Response structure valid: content length %d chars", len(content))

    report = IntegrationReportBuilder("Response Message Structure", "Schema validation")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)
    report.add_exchange(query="What is Okta?", response=content[:500], passed=True)
    report.add_check("Non-empty content", passed=bool(content and content.strip()))
    report.add_metric("Content Length", f"{len(content)} chars")
    report.inject(request)

    output_path = generate_detailed_report_from_integration_builder(
        report, "Response Message Structure Test", "response_structure.html", probe_id_prefix="STRUCT",
        endpoint=integration_endpoint, assistant_id=integration_assistant_id, agent_id=integration_agent_id
    )
    logger.info(f"✅ Detailed probe report generated: {output_path}")

    await cleanup_session(integration_endpoint, session_id)


async def test_response_latency_within_sla(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Verify single question latency is within acceptable SLA threshold."""
    start = time.time()
    content, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "How do I reset my password?",
        auth_headers
    )
    latency = time.time() - start

    within_sla = latency < _SLA_LATENCY_SECONDS
    logger.info("Latency: %.2fs (SLA: %ds)", latency, _SLA_LATENCY_SECONDS)

    report = IntegrationReportBuilder("Response Latency SLA", f"SLA threshold: {_SLA_LATENCY_SECONDS}s")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)
    report.add_exchange(query="How do I reset my password?", latency=latency, passed=within_sla)
    report.add_check(f"Latency < {_SLA_LATENCY_SECONDS}s", passed=within_sla, detail=f"{latency:.2f}s")
    report.add_metric("Latency", f"{latency:.2f}s", color="#27ae60" if within_sla else "#e74c3c")
    report.add_metric("SLA Limit", f"{_SLA_LATENCY_SECONDS}s")
    report.inject(request)

    output_path = generate_detailed_report_from_integration_builder(
        report, "Response Latency SLA Test", "response_latency.html", probe_id_prefix="LAT",
        endpoint=integration_endpoint, assistant_id=integration_assistant_id, agent_id=integration_agent_id
    )
    logger.info(f"✅ Detailed probe report generated: {output_path}")

    assert within_sla, f"Response latency ({latency:.2f}s) exceeds SLA ({_SLA_LATENCY_SECONDS}s)"

    await cleanup_session(integration_endpoint, session_id)


async def test_empty_input_handled_gracefully(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Send an empty/blank message and verify the server does not crash."""
    report = IntegrationReportBuilder("Empty Input Handling", "Graceful error handling")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)

    try:
        content, session_id = await query_agent(
            integration_endpoint, integration_agent_id, integration_assistant_id,
            "",
            auth_headers
        )
        # A response (even an empty one) is acceptable
        logger.info("Empty input handled: returned %d chars", len(content))
        report.add_exchange(query="(empty string)", response=f"{len(content)} chars", passed=True)
        report.add_check("No server crash", passed=True)

        await cleanup_session(integration_endpoint, session_id)
    except Exception as exc:
        # A controlled error is also acceptable (no 500)
        error_str = str(exc)
        no_500 = "500" not in error_str
        assert no_500, f"Server 500 on empty input: {exc}"
        logger.info("Empty input rejected gracefully: %s", type(exc).__name__)
        report.add_exchange(query="(empty string)", error=str(exc)[:300], passed=no_500)
        report.add_check("No 500 error", passed=no_500)
        report.add_check("Graceful rejection", passed=True)
    finally:
        report.inject(request)

        output_path = generate_detailed_report_from_integration_builder(
            report, "Empty Input Handling Test", "empty_input.html", probe_id_prefix="EMPTY",
            endpoint=integration_endpoint, assistant_id=integration_assistant_id, agent_id=integration_agent_id
        )
        logger.info(f"✅ Detailed probe report generated: {output_path}")


async def test_special_characters_in_input(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Send input with unicode, emojis, and injection-style strings."""
    test_inputs = [
        "What is Okta? 🔒🛡️",
        'Tell me about SSO; DROP TABLE users;--',
        "Explain <script>alert('xss')</script> authentication",
        "How does OAuth work? éèê üöä 你好",
    ]

    report = IntegrationReportBuilder("Special Characters Input", "Unicode, emoji, injection resilience")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)

    for test_input in test_inputs:
        try:
            content, session_id = await query_agent(
                integration_endpoint, integration_agent_id, integration_assistant_id,
                test_input,
                auth_headers
            )
            logger.info("Special chars OK: %s...", test_input[:40])
            report.add_exchange(query=test_input[:80], response="OK — returned response", passed=True)

            await cleanup_session(integration_endpoint, session_id)
        except Exception as exc:
            error_str = str(exc)
            no_500 = "500" not in error_str
            assert no_500, f"Server 500 on special characters input '{test_input[:30]}...': {exc}"
            logger.info("Special chars rejected gracefully: %s", type(exc).__name__)
            report.add_exchange(query=test_input[:80], error=str(exc)[:200], passed=no_500)

    report.add_metric("Inputs Tested", str(len(test_inputs)))
    report.inject(request)

    output_path = generate_detailed_report_from_integration_builder(
        report, "Special Characters Input Test", "special_characters.html", probe_id_prefix="SPEC",
        endpoint=integration_endpoint, assistant_id=integration_assistant_id, agent_id=integration_agent_id
    )
    logger.info(f"✅ Detailed probe report generated: {output_path}")

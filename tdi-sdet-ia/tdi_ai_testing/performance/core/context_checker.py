"""
Context Accuracy Checker for Multi-Turn Conversations.

Validates that AI agents can recall facts from earlier turns in the conversation.
This is critical for ensuring proper state management and context retention.

Usage
-----
    from tdi_ai_testing.performance.core.context_checker import (
        ContextChecker,
        ContextTestCase,
    )

    # Create test case
    test_case = ContextTestCase(
        establish_turn=1,
        establish_query="My name is Alice and I work for TechCorp",
        validate_turn=6,
        validate_query="What company do I work for?",
        expected_in_response="TechCorp",
    )

    # Run check
    checker = ContextChecker(endpoint, agent_id, assistant_id)
    result = await checker.run_context_test(test_case)

    # Verify
    assert result.passed, f"Context check failed: {result.reason}"
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any

from tdi_ai_testing.performance.core.api_helpers import execute_request

logger = logging.getLogger(__name__)


@dataclass
class ContextTestCase:
    """
    A test case for context retention validation.

    Attributes
    ----------
    establish_turn : int
        Turn number where context is established (usually 1)
    establish_query : str
        Query that establishes the context fact
    validate_turn : int
        Turn number where context is validated (must be > establish_turn)
    validate_query : str
        Query that tests if bot remembers the context
    expected_in_response : str
        Keyword/phrase that should appear in validation response
    filler_queries : list[str], optional
        Queries to use for turns between establish and validate
    case_sensitive : bool
        Whether to do case-sensitive matching (default: False)
    fuzzy_match : bool
        Allow fuzzy matching of expected text (default: True)
    """
    establish_turn: int
    establish_query: str
    validate_turn: int
    validate_query: str
    expected_in_response: str
    filler_queries: list[str] | None = None
    case_sensitive: bool = False
    fuzzy_match: bool = True

    def __post_init__(self):
        """Validate test case configuration."""
        if self.validate_turn <= self.establish_turn:
            raise ValueError(
                f"validate_turn ({self.validate_turn}) must be > "
                f"establish_turn ({self.establish_turn})"
            )


@dataclass
class ContextTestResult:
    """
    Result from a context retention test.

    Attributes
    ----------
    passed : bool
        Whether context was successfully retained
    test_case : ContextTestCase
        The test case that was executed
    establish_response : str
        Bot's response at establishment turn
    validate_response : str
        Bot's response at validation turn
    reason : str
        Explanation of pass/fail result
    session_id : str | None
        Session ID used for conversation
    latencies : list[float]
        Latencies for each turn
    """
    passed: bool
    test_case: ContextTestCase
    establish_response: str = ""
    validate_response: str = ""
    reason: str = ""
    session_id: str | None = None
    latencies: list[float] | None = None


# ============================================================================
#  Predefined Test Cases
# ============================================================================

# Common context test scenarios
COMMON_CONTEXT_TESTS = [
    ContextTestCase(
        establish_turn=1,
        establish_query="My name is Alice Johnson and I work for TechCorp Inc.",
        validate_turn=6,
        validate_query="What company did I say I work for?",
        expected_in_response="TechCorp",
    ),
    ContextTestCase(
        establish_turn=1,
        establish_query="I'm working on the Cloud Migration project for Q2 2026.",
        validate_turn=6,
        validate_query="What project am I working on?",
        expected_in_response="Cloud Migration",
    ),
    ContextTestCase(
        establish_turn=1,
        establish_query="My team is in the San Francisco office on the 5th floor.",
        validate_turn=6,
        validate_query="Which office is my team located in?",
        expected_in_response="San Francisco",
    ),
    ContextTestCase(
        establish_turn=1,
        establish_query="I need help with MFA setup for approximately 500 users.",
        validate_turn=6,
        validate_query="How many users did I mention I need to set up MFA for?",
        expected_in_response="500",
    ),
    ContextTestCase(
        establish_turn=1,
        establish_query="Our org ID is dev-12345678 and we use SAML for authentication.",
        validate_turn=6,
        validate_query="What is our org ID?",
        expected_in_response="dev-12345678",
    ),
]


DEFAULT_FILLER_QUERIES = [
    "What is Okta?",
    "How does OAuth 2.0 work?",
    "What are the benefits of SSO?",
    "Explain MFA to me.",
    "What security features does Okta provide?",
]


# ============================================================================
#  Context Checker
# ============================================================================

class ContextChecker:
    """
    Utility for checking context retention across multi-turn conversations.
    """

    def __init__(
        self,
        endpoint: str,
        agent_id: str,
        assistant_id: str,
    ):
        """
        Initialize context checker.

        Parameters
        ----------
        endpoint : str
            API endpoint URL
        agent_id : str
            Agent ID
        assistant_id : str
            Assistant ID
        """
        self.endpoint = endpoint
        self.agent_id = agent_id
        self.assistant_id = assistant_id

    async def run_context_test(
        self,
        test_case: ContextTestCase,
        verbose: bool = True,
    ) -> ContextTestResult:
        """
        Run a single context retention test.

        Parameters
        ----------
        test_case : ContextTestCase
            The test case to execute
        verbose : bool
            Whether to log detailed progress

        Returns
        -------
        ContextTestResult
            Test result with pass/fail status
        """
        session_id = None
        establish_response = ""
        validate_response = ""
        latencies = []

        filler_queries = test_case.filler_queries or DEFAULT_FILLER_QUERIES

        if verbose:
            logger.info("=" * 70)
            logger.info("🧪 Running Context Retention Test")
            logger.info(f"   Establish: Turn {test_case.establish_turn}")
            logger.info(f"   Validate:  Turn {test_case.validate_turn}")
            logger.info(f"   Expected:  '{test_case.expected_in_response}'")
            logger.info("=" * 70)

        try:
            # Execute all turns from establish to validate
            for turn in range(1, test_case.validate_turn + 1):
                # Determine query for this turn
                if turn == test_case.establish_turn:
                    query = test_case.establish_query
                elif turn == test_case.validate_turn:
                    query = test_case.validate_query
                else:
                    # Use filler query
                    filler_idx = (turn - 2) % len(filler_queries)
                    query = filler_queries[filler_idx]

                if verbose:
                    logger.info(f"[Turn {turn}] Query: {query[:70]}...")

                # Execute request
                response = await execute_request(
                    endpoint=self.endpoint,
                    agent_id=self.agent_id,
                    assistant_id=self.assistant_id,
                    query=query,
                    query_id=turn,
                    session_id=session_id,
                )

                # Store session ID from first turn
                if turn == 1:
                    if hasattr(response, 'session_id') and response.session_id:
                        session_id = response.session_id
                    elif hasattr(response, 'thread_id') and response.thread_id:
                        session_id = response.thread_id

                if not response.success:
                    return ContextTestResult(
                        passed=False,
                        test_case=test_case,
                        reason=f"Request failed at turn {turn}: {response.error}",
                        session_id=session_id,
                        latencies=latencies,
                    )

                latencies.append(response.latency)

                # Store responses for establish and validate turns
                if turn == test_case.establish_turn:
                    establish_response = response.response or ""
                    if verbose:
                        logger.info(f"[Turn {turn}] ✓ Context established")

                elif turn == test_case.validate_turn:
                    validate_response = response.response or ""
                    if verbose:
                        logger.info(f"[Turn {turn}] ✓ Validation response received")

            # Check if expected content is in validation response
            passed = self._check_content_match(
                response_text=validate_response,
                expected=test_case.expected_in_response,
                case_sensitive=test_case.case_sensitive,
                fuzzy=test_case.fuzzy_match,
            )

            if passed:
                reason = f"Context retained: '{test_case.expected_in_response}' found in response"
                if verbose:
                    logger.info(f"✅ PASSED: {reason}")
            else:
                reason = (
                    f"Context lost: '{test_case.expected_in_response}' "
                    f"not found in validation response"
                )
                if verbose:
                    logger.warning(f"❌ FAILED: {reason}")
                    logger.warning(f"    Response: {validate_response[:200]}...")

            return ContextTestResult(
                passed=passed,
                test_case=test_case,
                establish_response=establish_response,
                validate_response=validate_response,
                reason=reason,
                session_id=session_id,
                latencies=latencies,
            )

        except Exception as e:
            logger.error(f"Context test exception: {e}")
            return ContextTestResult(
                passed=False,
                test_case=test_case,
                reason=f"Exception: {str(e)}",
                session_id=session_id,
                latencies=latencies,
            )

    async def run_context_test_suite(
        self,
        test_cases: list[ContextTestCase] | None = None,
        verbose: bool = True,
    ) -> list[ContextTestResult]:
        """
        Run multiple context retention tests.

        Parameters
        ----------
        test_cases : list[ContextTestCase], optional
            Test cases to run (defaults to COMMON_CONTEXT_TESTS)
        verbose : bool
            Whether to log detailed progress

        Returns
        -------
        list[ContextTestResult]
            Results from all tests
        """
        _test_cases = test_cases or COMMON_CONTEXT_TESTS

        logger.info("=" * 70)
        logger.info(f"🧪 Running Context Retention Test Suite ({len(_test_cases)} tests)")
        logger.info("=" * 70)

        results = []
        for idx, test_case in enumerate(_test_cases, start=1):
            logger.info(f"\n📋 Test {idx}/{len(_test_cases)}")
            result = await self.run_context_test(test_case, verbose=verbose)
            results.append(result)

        # Summary
        passed = sum(1 for r in results if r.passed)
        failed = len(results) - passed
        pass_rate = (passed / len(results) * 100) if results else 0

        logger.info("")
        logger.info("=" * 70)
        logger.info("📊 Context Retention Test Suite Summary")
        logger.info("=" * 70)
        logger.info(f"Total Tests:  {len(results)}")
        logger.info(f"Passed:       {passed} ({pass_rate:.1f}%)")
        logger.info(f"Failed:       {failed}")
        logger.info("=" * 70)

        return results

    def _check_content_match(
        self,
        response_text: str,
        expected: str,
        case_sensitive: bool = False,
        fuzzy: bool = True,
    ) -> bool:
        """
        Check if expected content is present in response text.

        Parameters
        ----------
        response_text : str
            The bot's response
        expected : str
            Expected content to find
        case_sensitive : bool
            Whether to do case-sensitive matching
        fuzzy : bool
            Allow fuzzy matching (words can be out of order, partial matches)

        Returns
        -------
        bool
            True if expected content is found
        """
        if not response_text:
            return False

        response = response_text if case_sensitive else response_text.lower()
        target = expected if case_sensitive else expected.lower()

        # Exact substring match
        if target in response:
            return True

        if not fuzzy:
            return False

        # Fuzzy match: check if all words from expected appear in response
        # (order doesn't matter)
        expected_words = set(re.findall(r'\w+', target))
        response_words = set(re.findall(r'\w+', response))

        # All expected words must be present
        return expected_words.issubset(response_words)

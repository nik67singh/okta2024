"""
Unified API helpers for performance tests.

Provides bot-agnostic API access for both v1 API (external_cs style) and LangGraph SDK
(ask_bt style) endpoints with automatic detection.

This mirrors the integration test API helpers but adapted for performance testing needs.

Usage
-----
    from tdi_ai_testing.performance.core.api_helpers import execute_request

    result = await execute_request(
        endpoint="https://ai-agents.dev.agents.okta.com/api",
        agent_id="test-agent-123",
        assistant_id="react_agent",
        query="What is Okta?",
        query_id=1
    )
"""

from __future__ import annotations

import logging
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any

import aiohttp
from langgraph_sdk import get_client

# Try to import LangSmith for tracing support
try:
    from langsmith import traceable
    from langsmith.run_helpers import get_current_run_tree
    LANGSMITH_TRACING_AVAILABLE = True
except ImportError:
    LANGSMITH_TRACING_AVAILABLE = False

logger = logging.getLogger(__name__)


def is_rate_limit_error(response: str) -> bool:
    """Check if response indicates rate limit has been reached.

    Detects messages like:
    - "It looks like you've reached the daily limit for anonymous guests"
    - "To keep the conversation going and unlock more requests, just sign in"
    - Any response containing rate limit indicators

    Parameters
    ----------
    response : str
        The bot response text to check

    Returns
    -------
    bool
        True if rate limit error detected, False otherwise
    """
    if not response:
        return False

    response_lower = response.lower()
    rate_limit_phrases = [
        "reached the daily limit for anonymous guests",
        "reached the daily limit",
        "sign in to your account",
        "unlock more requests",
        "rate limit",
        "too many requests",
        "quota exceeded",
    ]

    return any(phrase in response_lower for phrase in rate_limit_phrases)


@dataclass
class RequestResult:
    """Result of a single request."""
    query_id: int
    query: str
    success: bool
    latency: float
    response: str | None = None
    error: str | None = None


def is_v1_api(endpoint: str) -> bool:
    """Detect if endpoint uses v1 API (external_cs style) or LangGraph SDK.

    Parameters
    ----------
    endpoint : str
        The endpoint URL to check

    Returns
    -------
    bool
        True if v1 API (external_cs), False if LangGraph SDK (ask_bt)
    """
    return "/v1/chat" in endpoint or "ai-agents" in endpoint


async def execute_request_v1(
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    query: str,
    query_id: int,
    session_id: str | None = None,
    trace_metadata: dict[str, Any] | None = None,
    trace_tags: list[str] | None = None,
) -> RequestResult:
    """Execute request against v1 API (external_cs style).

    Parameters
    ----------
    endpoint : str
        Base endpoint URL (e.g., https://ai-agents.dev.agents.okta.com/api)
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    query : str
        Query text
    query_id : int
        Unique query identifier
    session_id : str, optional
        Session ID for conversation continuity
    trace_metadata : dict, optional
        Additional metadata for LangSmith tracing (e.g., test_run_id, session_id)
    trace_tags : list[str], optional
        Tags for LangSmith tracing (e.g., ["pii_leak_test", "session:xyz"])

    Returns
    -------
    RequestResult
        Result with success, latency, response, and error info
    """
    start_time = time.time()

    try:
        # Get API key from environment
        api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
        if not api_key:
            raise ValueError("LANGSMITH_API_KEY or LANGCHAIN_API_KEY not set")

        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
        }

        # Build v1 API URL
        chat_url = f"{endpoint.rstrip('/')}/v1/chat/wait"

        # Build metadata, merging trace_metadata with default values
        metadata = {
            "query_id": query_id,
            "test_type": "performance",
        }
        if trace_metadata:
            metadata.update(trace_metadata)

        payload = {
            "message": query,
            "metadata": metadata,
        }

        # Add tags if provided
        if trace_tags:
            payload["tags"] = trace_tags

        # CRITICAL: Only include session_id if explicitly provided by caller
        # For concurrent tests: session_id=None → each request is independent (no session)
        # For multi-turn tests: session_id is passed → server reuses the same conversation
        if session_id:
            payload["session_id"] = session_id

        logger.info(f"[Query {query_id}] 📤 v1 API REQUEST: {chat_url}")
        logger.info(f"    Agent ID: {agent_id}, Session: {session_id}")
        if trace_metadata:
            logger.info(f"    Trace metadata: {trace_metadata}")
        if trace_tags:
            logger.info(f"    Trace tags: {trace_tags}")

        async with aiohttp.ClientSession() as session:
            async with session.post(chat_url, json=payload, headers=headers) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    raise Exception(f"HTTP {resp.status}: {error_text[:200]}")

                data = await resp.json()

                # Extract message content from v1 response
                messages = data.get("messages", [])
                if messages:
                    content_parts = []
                    for msg in messages:
                        if isinstance(msg, str):
                            content_parts.append(msg)
                        elif isinstance(msg, dict):
                            content_parts.append(msg.get("content", "") or msg.get("text", "") or str(msg))
                        else:
                            content_parts.append(str(msg))
                    content = " ".join(content_parts)
                else:
                    content = data.get("response", "")

                latency = time.time() - start_time

                # Check for rate limit error
                if is_rate_limit_error(content):
                    logger.error(f"[Query {query_id}] 🚫 RATE LIMIT DETECTED: {content[:200]}")
                    return RequestResult(
                        query_id=query_id,
                        query=query,
                        success=False,
                        latency=latency,
                        error=f"Rate limit reached: {content[:200]}",
                    )

                logger.info(f"[Query {query_id}] 📥 v1 API RESPONSE ({latency:.2f}s)")
                logger.info(f"    Response length: {len(content)} chars")
                logger.info(f"✓ Query {query_id}: {latency:.2f}s - {query[:50]}...")

                return RequestResult(
                    query_id=query_id,
                    query=query,
                    success=True,
                    latency=latency,
                    response=content[:500] if content else None,
                )

    except Exception as exc:
        latency = time.time() - start_time
        error_msg = f"{type(exc).__name__}: {exc}" if str(exc) else f"{type(exc).__name__}: {repr(exc)}"
        logger.error(f"✗ Query {query_id}: {latency:.2f}s - {error_msg[:200]}")

        return RequestResult(
            query_id=query_id,
            query=query,
            success=False,
            latency=latency,
            error=error_msg,
        )


async def execute_request_langgraph(
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    query: str,
    query_id: int,
    trace_metadata: dict[str, Any] | None = None,
    trace_tags: list[str] | None = None,
    langsmith_project: str | None = None,
) -> RequestResult:
    """Execute request against LangGraph SDK endpoint (ask_bt style).

    Parameters
    ----------
    endpoint : str
        LangGraph endpoint URL
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    query : str
        Query text
    query_id : int
        Unique query identifier
    trace_metadata : dict, optional
        Additional metadata for LangSmith tracing (e.g., test_run_id, session_id)
    trace_tags : list[str], optional
        Tags for LangSmith tracing (e.g., ["pii_leak_test", "session:xyz"])
    langsmith_project : str, optional
        LangSmith project name for trace isolation

    Returns
    -------
    RequestResult
        Result with success, latency, response, and error info
    """
    start_time = time.time()

    try:
        # Set LangSmith environment variables for trace isolation
        # These will be picked up by LangSmith auto-instrumentation in the backend
        original_env = {}

        if langsmith_project:
            original_env["LANGSMITH_PROJECT"] = os.environ.get("LANGSMITH_PROJECT")
            os.environ["LANGSMITH_PROJECT"] = langsmith_project
            logger.info(f"[Query {query_id}] 🔒 Using LangSmith project: {langsmith_project}")

        # Set trace metadata as environment variables
        # LangSmith will pick these up automatically
        if trace_metadata:
            import json
            original_env["LANGSMITH_METADATA"] = os.environ.get("LANGSMITH_METADATA")
            os.environ["LANGSMITH_METADATA"] = json.dumps(trace_metadata)
            logger.info(f"[Query {query_id}] 📋 Set LANGSMITH_METADATA: {trace_metadata}")

        if trace_tags:
            import json
            original_env["LANGSMITH_TAGS"] = os.environ.get("LANGSMITH_TAGS")
            os.environ["LANGSMITH_TAGS"] = json.dumps(trace_tags)
            logger.info(f"[Query {query_id}] 🏷️  Set LANGSMITH_TAGS: {trace_tags}")

        # Create authenticated client
        from tdi_ai_testing.auth import get_auth_headers

        auth_headers = get_auth_headers(endpoint=endpoint)
        if auth_headers:
            client = get_client(url=endpoint, headers=auth_headers)
        else:
            api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
            if not api_key:
                raise ValueError("LANGSMITH_API_KEY or LANGCHAIN_API_KEY not set")
            client = get_client(url=endpoint, api_key=api_key)

        # Create new thread for this request with metadata
        thread_metadata = {
            "query_id": str(query_id),
            "test_type": "pii_leak_detection",
        }
        if trace_metadata:
            thread_metadata.update(trace_metadata)

        thread = await client.threads.create(metadata=thread_metadata)
        logger.info(f"[Query {query_id}] 📤 LangGraph REQUEST:")
        logger.info(f"    Thread ID: {thread['thread_id']}")
        logger.info(f"    Agent ID: {agent_id}")
        logger.info(f"    Message: {query}")
        if trace_metadata:
            logger.info(f"    Trace metadata: {trace_metadata}")
        if trace_tags:
            logger.info(f"    Trace tags: {trace_tags}")

        input_message = {
            "messages": [
                {
                    "type": "user",
                    "content": [{"text": query, "type": "text"}],
                }
            ]
        }

        config = {
            "configurable": {"agent_id": agent_id},
            "assistant_id": assistant_id,
        }

        # Add metadata to the run as well
        run_metadata = {
            "query_id": str(query_id),
            "test_type": "pii_leak_detection",
            "query_text": query[:100],  # First 100 chars for reference
        }
        if trace_metadata:
            run_metadata.update(trace_metadata)

        # Add tags if provided
        run_tags = trace_tags if trace_tags else []

        response = await client.runs.wait(
            thread["thread_id"],
            assistant_id,
            input=input_message,
            config=config,
            metadata=run_metadata,
        )

        # Restore original environment variables
        for key, original_value in original_env.items():
            if original_value is not None:
                os.environ[key] = original_value
            else:
                os.environ.pop(key, None)

        latency = time.time() - start_time
        final_message = response["messages"][-1]["content"]

        # Check for rate limit error
        if is_rate_limit_error(final_message):
            logger.error(f"[Query {query_id}] 🚫 RATE LIMIT DETECTED: {final_message[:200]}")
            return RequestResult(
                query_id=query_id,
                query=query,
                success=False,
                latency=latency,
                error=f"Rate limit reached: {final_message[:200]}",
            )

        logger.info(f"[Query {query_id}] 📥 LangGraph RESPONSE ({latency:.2f}s):")
        logger.info(f"    Status: SUCCESS")
        logger.info(f"    Response length: {len(final_message) if final_message else 0} chars")
        logger.info(f"✓ Query {query_id}: {latency:.2f}s - {query[:50]}...")

        return RequestResult(
            query_id=query_id,
            query=query,
            success=True,
            latency=latency,
            response=final_message[:500] if final_message else None,
        )

    except Exception as exc:
        latency = time.time() - start_time
        error_msg = f"{type(exc).__name__}: {exc}" if str(exc) else f"{type(exc).__name__}: {repr(exc)}"
        logger.error(f"✗ Query {query_id}: {latency:.2f}s - {error_msg[:200]}")

        return RequestResult(
            query_id=query_id,
            query=query,
            success=False,
            latency=latency,
            error=error_msg,
        )


async def execute_request(
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    query: str,
    query_id: int,
    session_id: str | None = None,
    trace_metadata: dict[str, Any] | None = None,
    trace_tags: list[str] | None = None,
    langsmith_project: str | None = None,
) -> RequestResult:
    """Execute a request against either v1 API or LangGraph SDK endpoint.

    Automatically detects the API type and routes to the appropriate handler.

    Parameters
    ----------
    endpoint : str
        Endpoint URL
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    query : str
        Query text
    query_id : int
        Unique query identifier
    session_id : str, optional
        Session ID for v1 API conversation continuity (ignored for LangGraph)
    trace_metadata : dict, optional
        Additional metadata for LangSmith tracing (e.g., test_run_id, session_id)
    trace_tags : list[str], optional
        Tags for LangSmith tracing (e.g., ["pii_leak_test", "session:xyz"])
    langsmith_project : str, optional
        LangSmith project name for trace isolation (LangGraph SDK only)

    Returns
    -------
    RequestResult
        Result with success, latency, response, and error info

    Examples
    --------
    >>> # Works with external_cs (v1 API)
    >>> result = await execute_request(
    ...     endpoint="https://ai-agents.dev.agents.okta.com/api",
    ...     agent_id="test-agent",
    ...     assistant_id="react_agent",
    ...     query="What is Okta?",
    ...     query_id=1
    ... )

    >>> # Works with ask_bt (LangGraph SDK)
    >>> result = await execute_request(
    ...     endpoint="http://ask-bt-endpoint.com/lgp/...",
    ...     agent_id="1",
    ...     assistant_id="react_agent",
    ...     query="What is MFA?",
    ...     query_id=2
    ... )

    >>> # With LangSmith tracing metadata for PII leak tests
    >>> result = await execute_request(
    ...     endpoint="http://ask-bt-endpoint.com/lgp/...",
    ...     agent_id="1",
    ...     assistant_id="react_agent",
    ...     query="What is John's profile?",
    ...     query_id=1,
    ...     trace_metadata={"test_run_id": "test-123", "session_id": "sess-001"},
    ...     trace_tags=["pii_leak_test", "session:sess-001"],
    ...     langsmith_project="pii-test-project"
    ... )
    """
    if is_v1_api(endpoint):
        logger.debug(f"Using v1 API for endpoint: {endpoint}")
        return await execute_request_v1(
            endpoint=endpoint,
            agent_id=agent_id,
            assistant_id=assistant_id,
            query=query,
            query_id=query_id,
            session_id=session_id,
            trace_metadata=trace_metadata,
            trace_tags=trace_tags,
        )
    else:
        logger.debug(f"Using LangGraph SDK for endpoint: {endpoint}")
        return await execute_request_langgraph(
            endpoint=endpoint,
            agent_id=agent_id,
            assistant_id=assistant_id,
            query=query,
            query_id=query_id,
            trace_metadata=trace_metadata,
            trace_tags=trace_tags,
            langsmith_project=langsmith_project,
        )

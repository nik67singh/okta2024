"""
Shared API helpers for integration tests.

Provides unified API access for both v1 API (external_cs style) and LangGraph SDK
(v3/v4 API) endpoints with automatic detection.

Usage
-----
    from tdi_ai_testing.integration.api_helpers import query_agent

    content, session_id = await query_agent(
        endpoint="https://ai-agents.dev.agents.okta.com/api",
        agent_id="test-agent-123",
        assistant_id="react_agent",
        message="What is Okta?",
        headers=auth_headers,
        session_id=previous_session_id  # Optional, for conversation continuity
    )
"""

from __future__ import annotations

import logging
import os
import uuid

import aiohttp
from langgraph_sdk import get_client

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


def is_v1_api(endpoint: str) -> bool:
    """Detect if endpoint uses v1 API (external_cs style) or LangGraph SDK.

    Parameters
    ----------
    endpoint : str
        The endpoint URL to check

    Returns
    -------
    bool
        True if v1 API, False if LangGraph SDK
    """
    return "/v1/chat" in endpoint or "ai-agents" in endpoint


def make_langgraph_client(endpoint: str):
    """Create a LangGraph SDK client with authentication.

    Parameters
    ----------
    endpoint : str
        The LangGraph endpoint URL

    Returns
    -------
    LangGraph client instance
    """
    from tdi_ai_testing.auth import get_auth_headers

    auth_headers = get_auth_headers(endpoint=endpoint)
    if auth_headers:
        return get_client(url=endpoint, headers=auth_headers)
    else:
        api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
        return get_client(url=endpoint, api_key=api_key)


async def post_message_v1(
    session: aiohttp.ClientSession,
    endpoint: str,
    message: str,
    headers: dict,
    session_id: str | None = None,
    metadata: dict | None = None,
    timeout: int = 300,
) -> tuple[str, str]:
    """Send message to v1 API endpoint and return (content, session_id).

    This follows the exact pattern from test_edge_cases_boundary.py.

    Parameters
    ----------
    session : aiohttp.ClientSession
        Active aiohttp session
    endpoint : str
        Base endpoint URL
    message : str
        Message text to send
    headers : dict
        HTTP headers (should include x-api-key for v1 API)
    session_id : str, optional
        Session ID for conversation continuity
    metadata : dict, optional
        Additional metadata
    timeout : int, optional
        Request timeout in seconds (default: 300)

    Returns
    -------
    tuple[str, str]
        (bot_response_content, session_id)
    """
    timeout_config = aiohttp.ClientTimeout(total=timeout)

    # Build proper v1 endpoint URL
    if not endpoint.endswith("/v1/chat/wait"):
        if "/v1/chat" in endpoint:
            base = endpoint.split("/v1/chat")[0]
            url = f"{base}/v1/chat/wait"
        else:
            url = f"{endpoint}/v1/chat/wait" if not endpoint.endswith("/api") else f"{endpoint}/v1/chat/wait"
    else:
        url = endpoint

    payload = {"message": message}
    # CRITICAL: Only include session_id if explicitly provided
    # The external_cs bot returns 500 if session_id is set on first message
    if session_id:
        payload["session_id"] = session_id
    if metadata:
        payload["metadata"] = metadata

    async with session.post(url, json=payload, headers=headers, timeout=timeout_config) as resp:
        resp.raise_for_status()
        result = await resp.json()

    # Extract message content from v1 response
    messages = result.get("messages", [])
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
        # Try other formats
        if "output" in result:
            content = str(result["output"])
        elif "response" in result:
            content = str(result["response"])
        else:
            content = str(result)

    # Generate session_id if not provided (for return value consistency)
    if not session_id:
        session_id = result.get("session_id", str(uuid.uuid4()))

    # Check for rate limit error
    if is_rate_limit_error(content):
        logger.error(f"Rate limit detected in response: {content[:200]}")
        raise RuntimeError(f"Rate limit reached: {content[:200]}")

    return content, session_id


async def query_agent_langgraph(
    client,
    assistant_id: str,
    agent_id: str,
    message: str,
    thread_id: str | None = None,
) -> tuple[str, str]:
    """Send message using LangGraph SDK and return (content, thread_id).

    Parameters
    ----------
    client
        LangGraph SDK client
    assistant_id : str
        Assistant ID (e.g., "react_agent")
    agent_id : str
        Agent ID for configuration
    message : str
        Message text to send
    thread_id : str, optional
        Thread ID for conversation continuity

    Returns
    -------
    tuple[str, str]
        (bot_response_content, thread_id)
    """
    # Create thread if not provided
    if not thread_id:
        thread = await client.threads.create()
        thread_id = thread["thread_id"]

    input_message = {
        "messages": [
            {
                "type": "user",
                "content": [{"text": message, "type": "text"}],
            }
        ]
    }
    config = {"configurable": {"agent_id": agent_id}}
    response = await client.runs.wait(
        thread_id, assistant_id, input=input_message, config=config,
    )

    # Extract content from response
    content = response.get("messages", [{}])[-1].get("content", "")
    if isinstance(content, list):
        content = " ".join(
            item.get("text", "") if isinstance(item, dict) else str(item)
            for item in content
        )

    # Check for rate limit error
    if is_rate_limit_error(content):
        logger.error(f"Rate limit detected in response: {content[:200]}")
        raise RuntimeError(f"Rate limit reached: {content[:200]}")

    return content, thread_id


async def query_agent(
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    message: str,
    headers: dict | None,
    session_id: str | None = None,
    metadata: dict | None = None,
    timeout: int = 300,
    http_session: aiohttp.ClientSession | None = None,
) -> tuple[str, str]:
    """Generic query function that adapts to both v1 and LangGraph APIs.

    Automatically detects the API version based on the endpoint URL and uses
    the appropriate implementation.

    Parameters
    ----------
    endpoint : str
        Bot endpoint URL
    agent_id : str
        Agent ID for configuration
    assistant_id : str
        Assistant ID (e.g., "react_agent")
    message : str
        Message text to send
    headers : dict, optional
        HTTP headers (for auth)
    session_id : str, optional
        Session/thread ID for conversation continuity
    metadata : dict, optional
        Additional metadata
    timeout : int, optional
        Request timeout in seconds (default: 300)
    http_session : aiohttp.ClientSession, optional
        Pre-configured authenticated HTTP session (for external_cs)
        If provided, will be used instead of creating a new session

    Returns
    -------
    tuple[str, str]
        (bot_response_content, session_or_thread_id)

    Examples
    --------
    >>> # Works with external_cs bot (v1 API) - authenticated
    >>> async with authenticated_http_client() as session:
    ...     content, session_id = await query_agent(
    ...         endpoint="https://ai-agents.dev.agents.okta.com/api",
    ...         agent_id="test-agent",
    ...         assistant_id="react_agent",
    ...         message="What is Okta?",
    ...         headers=auth_headers,
    ...         http_session=session
    ...     )

    >>> # Works with ask_bt bot (LangGraph SDK)
    >>> content, thread_id = await query_agent(
    ...     endpoint="https://ask-bt.dev.agents.okta.com",
    ...     agent_id="ask-bt-agent",
    ...     assistant_id="react_agent",
    ...     message="What is Okta?",
    ...     headers=auth_headers
    ... )
    """
    headers = headers or {}

    if is_v1_api(endpoint):
        # Use v1 API with aiohttp
        if http_session:
            # Use provided authenticated session
            content, session_id = await post_message_v1(
                http_session, endpoint, message, headers, session_id=session_id, metadata=metadata, timeout=timeout
            )
            return content, session_id
        else:
            # Create new session (unauthenticated)
            async with aiohttp.ClientSession() as session:
                content, session_id = await post_message_v1(
                    session, endpoint, message, headers, session_id=session_id, metadata=metadata, timeout=timeout
                )
                return content, session_id
    else:
        # Use LangGraph SDK
        client = make_langgraph_client(endpoint)
        content, thread_id = await query_agent_langgraph(
            client, assistant_id, agent_id, message, thread_id=session_id
        )
        return content, thread_id


async def cleanup_session(endpoint: str, session_or_thread_id: str):
    """Clean up session/thread after test (only needed for LangGraph API).

    Parameters
    ----------
    endpoint : str
        Bot endpoint URL
    session_or_thread_id : str
        The session/thread ID to clean up
    """
    if not is_v1_api(endpoint):
        # Only LangGraph API needs cleanup
        client = make_langgraph_client(endpoint)
        await client.threads.delete(session_or_thread_id)

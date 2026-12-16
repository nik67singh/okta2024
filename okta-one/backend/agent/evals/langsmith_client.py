"""Authenticated LangSmith client factory.

Creates a ``langsmith.Client`` that uses Okta bearer-token auth
when talking to the self-hosted dev LangSmith server.
"""
import os

from langsmith import Client

from evals.auth import ensure_auth_token


def get_client() -> Client:
    """Return an authenticated LangSmith Client with Okta bearer token."""
    workspace_id = os.getenv("LANGSMITH_WORKSPACE_ID")
    # SDK reads LANGCHAIN_ENDPOINT, not LANGSMITH_ENDPOINT — pass explicitly.
    api_url = os.getenv("LANGSMITH_ENDPOINT") or os.getenv("LANGCHAIN_ENDPOINT")
    headers: dict[str, str] = {}

    token = ensure_auth_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    if workspace_id:
        headers["X-Tenant-Id"] = workspace_id

    kwargs: dict = {"headers": headers or None}
    if api_url:
        kwargs["api_url"] = api_url

    return Client(**kwargs)

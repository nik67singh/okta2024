"""
Configuration - Load settings from environment variables.

Responsibilities:
- Read infra/timeout/AWS env vars
- Provide a single cached config dict used across the app
- No business logic here - just settings

NOTE: LLM model IDs, temperatures, max_tokens, and prompts are in
      agent_core/core/prompt_config.py (PromptConfig class).
      Import PromptConfig directly for LLM settings — don't duplicate here.
"""
import os
from functools import lru_cache

from agent_core.core.prompt_config import PromptConfig
from agent_core.utils.env import env_bool


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"{name} environment variable is required")
    return value


@lru_cache
def get_config() -> dict:
    """Return a frozen configuration dict sourced from env vars.

    For LLM model settings (model IDs, temperatures, max_tokens), import
    PromptConfig directly instead of going through this dict.
    """
    return {
        # ── Timeouts (seconds) ────────────────────────────────
        "TOOL_TIMEOUT": int(os.getenv("TOOL_TIMEOUT", "60")),       # max wait for a skill tool call
        "LLM_TIMEOUT": int(os.getenv("LLM_TIMEOUT", "20")),         # boto3 per-chunk read_timeout for STREAMED Bedrock calls (time-to-next-token, not whole response)

        # ── Retry ─────────────────────────────────────────────
        "MAX_RETRIES": int(os.getenv("MAX_RETRIES", "3")),
        "RETRY_DELAY": float(os.getenv("RETRY_DELAY", "1.0")),

        # ── AWS / DB ──────────────────────────────────────────
        "AWS_REGION": os.getenv("AWS_REGION", "us-west-2"),
        "DB_SECRET_NAME": os.getenv("DB_SECRET_NAME"),
        "DB_PORT": int(os.getenv("DB_PORT", "5432")),

        # ── LangSmith ────────────────────────────────────────
        "LANGSMITH_API_KEY": os.getenv("LANGSMITH_API_KEY"),
        "LANGSMITH_ENDPOINT": os.getenv("LANGSMITH_ENDPOINT") or os.getenv("LANGCHAIN_ENDPOINT"),
        "LANGSMITH_PROJECT": os.getenv("LANGSMITH_PROJECT", "skills-agent-prod"),
        # Project for eval_runs / organic_testers traffic. Empty -> "<LANGSMITH_PROJECT>-sandbox".
        "LANGSMITH_SANDBOX_PROJECT": os.getenv("LANGSMITH_SANDBOX_PROJECT", ""),

        # ── Cache ─────────────────────────────────────────────
        "CACHE_TTL": int(os.getenv("CACHE_TTL", "300")),
        "CACHE_MAX_SIZE": int(os.getenv("CACHE_MAX_SIZE", "1000")),

        # ── Identity Gateway (IDGW) ──────────────────────────
        "IDGW_BASE_URL": _require_env("IDGW_BASE_URL"),
        "IDGW_TIMEOUT": int(os.getenv("IDGW_TIMEOUT", "10")),

        # ── Okta AI Agent Directory ────────────────────────
        # Uses the same internal API base URL as connector token resolution.
        "AGENT_DELEGATION_ENABLED": env_bool("AGENT_DELEGATION_ENABLED", False),
    }

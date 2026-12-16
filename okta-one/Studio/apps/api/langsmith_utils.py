"""LangSmith prompt push/pull helpers, shared by the Agents and Skills routers.

Neither domain owns these outright: agent creation and skill creation/update both need to
push a generated system prompt to LangSmith Hub, and `push_to_langsmith` itself needs
`_pull_langsmith_prompt` to check whether content actually changed before pushing.
"""
import re
from datetime import date
from typing import Optional

from fastapi import HTTPException, status

from config import LANGCHAIN_API_KEY, LANGSMITH_ENDPOINT, LANGSMITH_WORKSPACE
from observability import get_logger

logger = get_logger(__name__)


def slugify(name: str) -> str:
    """Convert agent name to url-friendly slug."""
    slug = name.lower().strip()
    slug = re.sub(r'[^a-z0-9\s-]', '', slug)
    slug = re.sub(r'[\s-]+', '-', slug)
    return slug.strip('-')


def build_prompt_name(name: str) -> str:
    """Auto-generate LangSmith prompt name: ai-studio-{slug}-{yyyymmdd}"""
    return f"ai-studio-{slugify(name)}-{date.today().strftime('%Y%m%d')}"


async def _pull_langsmith_prompt(prompt_name: str) -> Optional[str]:
    """Pull prompt content from LangSmith. Returns None if unavailable."""
    if not LANGCHAIN_API_KEY or not prompt_name:
        return None

    def _extract_content(template) -> Optional[str]:
        if hasattr(template, 'messages') and template.messages:
            msg = template.messages[0]
            if hasattr(msg, 'prompt') and hasattr(msg.prompt, 'template'):
                return msg.prompt.template
        return None

    from langsmith import Client
    client = Client(api_key=LANGCHAIN_API_KEY, api_url=LANGSMITH_ENDPOINT)
    is_self_hosted = "api.smith.langchain.com" not in LANGSMITH_ENDPOINT

    # Try with workspace prefix first (only for public LangSmith Hub)
    if LANGSMITH_WORKSPACE and not is_self_hosted:
        try:
            full_name = f"{LANGSMITH_WORKSPACE}/{prompt_name}"
            template  = client.pull_prompt(full_name)
            content   = _extract_content(template)
            if content:
                return content
        except Exception:
            pass  # fall through to try without prefix

    # Try without prefix (for self-hosted instances or prompts created via UI)
    try:
        template = client.pull_prompt(prompt_name)
        content  = _extract_content(template)
        if content:
            return content
    except Exception as e:
        logger.warning("langsmith_prompt_pull_failed", prompt_name=prompt_name, error=str(e))
    return None


async def push_to_langsmith(prompt_name: str, prompt_content: str) -> bool:
    """Push a prompt to LangSmith Hub — only if content has actually changed.

    Returns True when a new version was pushed, False when the content was unchanged.
    """
    if not LANGCHAIN_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="LANGCHAIN_API_KEY is not configured. Set it in the API environment to manage prompts via LangSmith."
        )
    try:
        # Check whether the prompt already exists with identical content
        existing = await _pull_langsmith_prompt(prompt_name)
        if existing is not None and existing.strip() == prompt_content.strip():
            logger.info("langsmith_push_skipped_unchanged", prompt_name=prompt_name)
            return False

        from langsmith import Client
        from langchain_core.prompts import ChatPromptTemplate
        client    = Client(api_key=LANGCHAIN_API_KEY, api_url=LANGSMITH_ENDPOINT)
        prompt    = ChatPromptTemplate.from_messages([("system", prompt_content)])
        # On self-hosted LangSmith the tenant is determined by the API key;
        # prepending a workspace name would target a different tenant.
        is_self_hosted = "api.smith.langchain.com" not in LANGSMITH_ENDPOINT
        if LANGSMITH_WORKSPACE and not is_self_hosted:
            full_name = f"{LANGSMITH_WORKSPACE}/{prompt_name}"
        else:
            full_name = prompt_name
        client.push_prompt(full_name, object=prompt)
        logger.info("langsmith_push_succeeded", prompt_name=full_name)
        return True
    except HTTPException:
        raise
    except Exception as e:
        logger.error("langsmith_push_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to push prompt to LangSmith: {str(e)}"
        )

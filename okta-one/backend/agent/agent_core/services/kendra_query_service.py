"""
Kendra Query Service - Generates multiple search queries before calling Kendra MCP.

Mirrors react_agent's RetrievalService.generate_search_queries() pattern:
  1. Pull a query-generation prompt+model from LangSmith Hub
  2. Invoke chain with {question, history} → LLM generates 3 diverse queries
  3. Parse response via QueryParser into a list of strings
  4. Fall back to [original_query] on any failure

Used by: ExecuteMCPToolNode when it detects a Kendra tool call.
"""
import asyncio
import random
from observability import get_logger
import os
import time
from typing import List

from langchain_core.messages import AnyMessage, HumanMessage
from langchain_core.load import load
from langsmith import Client

from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.utils.query_parser import QueryParser
from agent_core.utils.text import normalize_content
from agent_core.services.status import push_thinking_step, THINKING_MESSAGE_ID

logger = get_logger(__name__)


# Randomized filler variants. The parameterized "Generated N search queries…"
# f-string keeps its own phrasing since the count is the meaningful part.
_GENERATING_QUERIES_VARIANTS = [
    "Generating search queries for Kendra...",
    "Brewing up search queries to run against Kendra...",
    "Coming up with the best searches to try...",
    "Preparing search variations for retrieval...",
    "Building the queries we'll send to Kendra...",
    "Drafting search terms for the knowledge base...",
    "Figuring out how to phrase this for search...",
    "Composing search queries for the documents...",
    "Working out the right search phrasing...",
    "Setting up the queries for retrieval...",
]

_QUERY_GEN_FAILED_VARIANTS = [
    "Query generation failed — searching with original question",
    "Couldn't generate variations — using your question as-is",
    "Falling back to the raw question for search",
    "Query expansion didn't work — searching directly",
    "Skipping query variation — going with the original",
    "Using the plain question — variation step failed",
    "Query rewrite didn't succeed — searching as-is",
    "Retrying search with the original question",
    "Variation step failed — searching with your exact wording",
    "Search variation unavailable — using original query",
]


class KendraQueryService:
    """Generates multiple search queries from a user question for Kendra retrieval."""

    def __init__(self):
        langsmith_endpoint = os.getenv("LANGSMITH_ENDPOINT") or os.getenv("LANGCHAIN_ENDPOINT")
        if langsmith_endpoint:
            self._client = Client(api_url=langsmith_endpoint)
        else:
            self._client = Client()
        logger.info("KendraQueryService initialized (endpoint=%s)", langsmith_endpoint or "default")

    async def generate_queries(
        self,
        question: str,
        messages: List[AnyMessage],
        prompt_name: str,
        message_id: str = THINKING_MESSAGE_ID,
    ) -> List[str]:
        """
        Generate search queries using a LangSmith Hub prompt+model.

        Args:
            question:    The user's original question.
            messages:    Full conversation message history.
            prompt_name: LangSmith Hub prompt name (e.g. "kendra-query-gen").

        Returns:
            List of 1-3 search query strings. Falls back to [question] on failure.
        """
        if not question:
            logger.warning("Empty question — returning empty query list")
            return []

        push_thinking_step(
            "execute_mcp_tool",
            random.choice(_GENERATING_QUERIES_VARIANTS),
            message_id=message_id,
        )

        try:
            # 1. Pull prompt+model from LangSmith Hub
            chain = await self._pull_chain(prompt_name)

            # 2. Build history string from messages
            history = self._build_history(messages)

            # 3. Invoke
            current_timestamp = time.time()
            response = await chain.ainvoke(
                {
                    "question": question,
                    "history": history + f"\n[Timestamp: {current_timestamp}]",
                }
            )

            # 4. Parse
            raw_content = response.content if hasattr(response, "content") else str(response)
            response_text = normalize_content(raw_content)
            queries = QueryParser.parse_queries(response_text)
            logger.info(f"Generated {len(queries)} Kendra search queries from prompt '{prompt_name}'")

            push_thinking_step(
                "execute_mcp_tool",
                f"Generated {len(queries)} search queries — searching Kendra...",
                message_id=message_id,
            )
            return queries if queries else [question]

        except Exception as e:
            logger.exception("Query generation failed", prompt_name=prompt_name, **error_log_fields(e, default_code=ErrorCode.RETRIEVAL_FAILED))
            push_thinking_step(
                "execute_mcp_tool",
                random.choice(_QUERY_GEN_FAILED_VARIANTS),
                message_id=message_id,
            )
            return [question]

    # ── Internal helpers ───────────────────────────────────────────────────

    async def _pull_chain(self, prompt_name: str):
        """
        Pull prompt commit with model from LangSmith Hub and deserialize.

        Uses the same ChatBedrockConverse mapping workaround as react_agent.
        """
        prompt_commit = await asyncio.to_thread(
            self._client.pull_prompt_commit,
            prompt_name,
            include_model=True,
        )

        # ChatBedrockConverse may not be in the default allowlist — add mapping
        additional_mappings = {
            ("langchain_aws", "chat_models", "ChatBedrockConverse"): (
                "langchain_aws",
                "chat_models",
                "bedrock_converse",
                "ChatBedrockConverse",
            ),
        }

        chain = await asyncio.to_thread(
            load,
            prompt_commit.manifest,
            secrets_from_env=True,
            allowed_objects="all",
            additional_import_mappings=additional_mappings,
        )
        logger.debug(f"Pulled chain from LangSmith: {prompt_name}")
        return chain

    @staticmethod
    def _build_history(messages: List[AnyMessage], max_exchanges: int = 5) -> str:
        """Extract recent conversation history as a formatted string."""
        if not messages or len(messages) <= 1:
            return ""

        # Exclude the latest user message (already captured as 'question')
        history_messages = messages[:-1]
        if len(history_messages) > max_exchanges * 2:
            history_messages = history_messages[-(max_exchanges * 2) :]

        formatted: List[str] = []
        for msg in history_messages:
            role = "User" if isinstance(msg, HumanMessage) else "Assistant"
            if hasattr(msg, "type"):
                role_map = {"human": "User", "ai": "Assistant", "system": "System"}
                role = role_map.get(msg.type, "Unknown")
            content = _extract_content(msg)
            if content:
                formatted.append(f"{role}: {content}")

        return "\n".join(formatted) if formatted else ""


def _extract_content(msg: AnyMessage) -> str:
    """Safely extract text from a message."""
    if not hasattr(msg, "content"):
        return ""
    content = msg.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            item.get("text", "") if isinstance(item, dict) else str(item)
            for item in content
        ]
        return " ".join(parts)
    return str(content)

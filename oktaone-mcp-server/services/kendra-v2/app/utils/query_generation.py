"""
Query Generation Service — LLM-based search query expansion.

Uses boto3 Bedrock Runtime (Claude Sonnet 4.5) to expand a user question
into 1-3 diverse search queries optimized for Kendra retrieval.
"""

import asyncio
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from typing import List

import boto3
from botocore.config import Config

from utils.query_parser import QueryParser

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=4)

_PROMPT_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "prompts", "query_generator.txt")


def _load_prompt() -> str:
    """Read the query expansion prompt from the prompts/ directory."""
    with open(_PROMPT_FILE, "r") as f:
        return f.read()


QUERY_EXPANSION_PROMPT = _load_prompt()


class QueryGenerationService:
    """Generate multiple search queries from a user question + conversation history."""

    def __init__(self):
        region = os.getenv("AWS_REGION", "us-west-2")
        self._model_id = os.getenv(
            "QUERY_GENERATION_MODEL_ID",
            "us.anthropic.claude-sonnet-4-6",
        )
        self._client = boto3.client(
            "bedrock-runtime",
            region_name=region,
            config=Config(
                retries={"max_attempts": 1, "mode": "standard"},
                connect_timeout=5,
                read_timeout=8,
            ),
        )
        logger.info(
            "QueryGenerationService initialized (model=%s, region=%s)",
            self._model_id,
            region,
        )

    async def generate_queries(
        self,
        question: str,
        history: str = "",
    ) -> List[str]:
        """Generate 1-3 search queries using Claude Sonnet 4.5 via Bedrock.

        Args:
            question: The user's original question.
            history:  Formatted conversation history string (max 5 exchanges).

        Returns:
            List of search query strings.  Returns [] for non-informational input.
            Falls back to [question] on failure.
        """
        if not question:
            return []

        try:
            user_message = f"Question: {question}"
            if history:
                user_message = f"Conversation history:\n{history}\n\n{user_message}"

            body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 710,
                "temperature": 0.5,
                "system": QUERY_EXPANSION_PROMPT,
                "messages": [{"role": "user", "content": user_message}],
            }

            response = await asyncio.get_event_loop().run_in_executor(
                _executor,
                lambda: self._client.invoke_model(
                    modelId=self._model_id,
                    contentType="application/json",
                    accept="application/json",
                    body=json.dumps(body),
                ),
            )

            result = json.loads(response["body"].read())
            text = result["content"][0]["text"].strip()
            queries = QueryParser.parse_queries(text)

            # [] is intentional — the LLM classified input as non-informational
            logger.info("Generated %d search queries via Bedrock (%s)", len(queries), self._model_id)
            return queries

        except Exception as e:
            logger.error("Query generation failed (model=%s): %s", self._model_id, e, exc_info=True)
            return [question]

    async def warmup(self) -> None:
        """Make a minimal Bedrock invoke_model call to warm up the Claude Sonnet endpoint.

        Unlike generate_queries(), this propagates exceptions so callers can detect failure.
        """
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 10,
            "temperature": 0.0,
            "messages": [{"role": "user", "content": "hi"}],
        }
        await asyncio.get_event_loop().run_in_executor(
            _executor,
            lambda: self._client.invoke_model(
                modelId=self._model_id,
                contentType="application/json",
                accept="application/json",
                body=json.dumps(body),
            ),
        )

    @staticmethod
    def build_history(history_entries: List[dict], max_exchanges: int = 5) -> str:
        """Convert a list of {role, content} dicts into a formatted history string.

        Args:
            history_entries: List of dicts with ``role`` ("user"/"assistant") and ``content``.
            max_exchanges:  Max number of user/assistant pairs to include.

        Returns:
            Formatted string like ``User: …\\nAssistant: …``
        """
        if not history_entries:
            return ""

        # Take the last N*2 entries (N exchanges = N user + N assistant)
        recent = history_entries[-(max_exchanges * 2):]

        lines: List[str] = []
        for entry in recent:
            role = entry.get("role", "user")
            content = entry.get("content", "")
            if not content:
                continue
            label = "User" if role == "user" else "Assistant"
            lines.append(f"{label}: {content}")

        return "\n".join(lines)

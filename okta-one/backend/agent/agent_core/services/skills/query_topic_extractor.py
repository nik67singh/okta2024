"""
Query Topic Extractor — Reduces a user query to high-level topics (query time).

The query side of topic-to-topic routing. The user's message is reduced to the
same short topic form the skill descriptions were reduced to offline (see
``scripts/local/refresh_embeddings.py``), so the router can match query-topics against
skill-topics symmetrically.

Uses the smallest/fastest model (Nova Micro via get_topic_detection_llm) since this runs
on the request hot path. Structured output on the tiny models is flaky, so we
parse tolerant JSON (fence-stripping) like TopicClassifier rather than using
with_structured_output.

Fallback contract: on any failure, empty output, or timeout, return
``[question]`` so the router degrades to embedding the raw query. This function
never raises into the router.
"""
import json
from observability import get_logger
from typing import List

from langchain_core.messages import SystemMessage, HumanMessage

from agent_core.core.llm import get_topic_detection_llm
from agent_core.core.prompt_config import PromptConfig

logger = get_logger(__name__)


class QueryTopicExtractor:
    """LLM-backed query-to-topics extractor (lazy LLM init)."""

    def __init__(self):
        self._llm = None

    async def _get_llm(self):
        if self._llm is None:
            self._llm = await get_topic_detection_llm()
        return self._llm

    async def extract(self, question: str) -> List[str]:
        """Reduce a user query to a list of high-level topics.

        Returns the extracted topics, or ``[question]`` as a fallback so the
        topic search always has at least the raw query to embed. Never raises.
        """
        if not question or not question.strip():
            return []

        try:
            llm = await self._get_llm()
            response = await llm.ainvoke([
                SystemMessage(content=PromptConfig.QUERY_TOPIC_EXTRACTION_PROMPT),
                HumanMessage(content=question.strip()),
            ])
            raw = getattr(response, "content", "") or ""
            if isinstance(raw, list):  # Bedrock content-block responses
                raw = "".join(
                    part.get("text", "") if isinstance(part, dict) else str(part)
                    for part in raw
                )
            topics = self._parse_response(raw)
        except Exception as e:
            logger.warning(
                f"QueryTopicExtractor failed; falling back to raw query: {e}",
                event_type="query_topic_extractor_error",
            )
            return [question.strip()]

        if not topics:
            # Pure small-talk or unparseable → let the topic path embed the raw
            # query. The utterance path (raw query) runs regardless.
            return [question.strip()]

        logger.info(
            "Query topics extracted",
            event_type="query_topics_extracted",
            topics=topics,
        )
        return topics

    @staticmethod
    def _parse_response(raw: str) -> List[str]:
        """Parse the LLM's JSON output, tolerating optional markdown fences."""
        text = (raw or "").strip()
        if text.startswith("```"):
            parts = text.split("```")
            if len(parts) >= 2:
                inner = parts[1]
                if inner.lstrip().lower().startswith("json"):
                    inner = inner.split("\n", 1)[1] if "\n" in inner else ""
                text = inner.strip()

        try:
            data = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            logger.warning(
                "QueryTopicExtractor returned non-JSON output",
                raw_output=(raw or "")[:200],
            )
            return []

        topics = data.get("topics") if isinstance(data, dict) else None
        if not isinstance(topics, list):
            return []

        # Normalize: strip, drop blanks, dedup (case-insensitive), preserve order.
        seen: set = set()
        unique: List[str] = []
        for t in topics:
            t = str(t or "").strip()
            key = t.lower()
            if t and key not in seen:
                seen.add(key)
                unique.append(t)
        return unique

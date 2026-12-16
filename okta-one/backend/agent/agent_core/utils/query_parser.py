"""
Query parsing utilities for LLM responses.

Ported from react_agent — parses search queries from various LLM output formats.
Used by KendraQueryService to extract the list of generated search queries.
"""
import json
import re
import ast
from typing import List
from observability import get_logger

logger = get_logger(__name__)


class QueryParser:
    """Parse search queries from LLM responses."""

    @staticmethod
    def parse_queries(response_text: str) -> List[str]:
        """
        Parse queries from LLM response.

        Supports:
        - JSON arrays: ["query1", "query2"]
        - Python lists: ['query1', 'query2']
        - Newline separated: query1\\nquery2
        - Numbered lists: 1. query1\\n2. query2
        - Markdown bullets: - query1\\n- query2
        """
        # Try JSON / Python list extraction first
        queries = QueryParser._try_json_extraction(response_text)
        if queries:
            return queries

        # Fall back to line-by-line parsing
        return QueryParser._parse_lines(response_text)

    @staticmethod
    def _try_json_extraction(text: str) -> List[str]:
        """Extract queries from JSON or Python list format."""
        # Extract from code block if present
        match = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.DOTALL)
        if match:
            text = match.group(1)

        if not text.strip().startswith("["):
            return []

        # Try JSON parse (with size guard)
        try:
            raw = text.strip()
            if len(raw) > 50 * 1024:
                logger.warning("JSON payload too large, skipping JSON extraction")
                return []
            queries = json.loads(raw)
            if isinstance(queries, list):
                return [str(q).strip() for q in queries if str(q).strip()]
        except (json.JSONDecodeError, ValueError):
            pass

        # Try Python literal
        try:
            queries = ast.literal_eval(text.strip())
            if isinstance(queries, list):
                return [str(q).strip() for q in queries if str(q).strip()]
        except (ValueError, SyntaxError):
            pass

        return []

    @staticmethod
    def _parse_lines(text: str) -> List[str]:
        """Parse queries from newline-separated or numbered list."""
        queries: List[str] = []
        for line in text.strip().split("\n"):
            line = line.strip()
            if not line:
                continue

            # Remove numbering (1., 2., etc.)
            if line[0].isdigit() and "." in line[:5]:
                line = line.split(".", 1)[1].strip()

            # Remove markdown markers
            if line.startswith(("-", "*", "•")):
                line = line[1:].strip()

            # Remove surrounding quotes
            line = line.strip("\"'")

            if line:
                queries.append(line)

        return queries

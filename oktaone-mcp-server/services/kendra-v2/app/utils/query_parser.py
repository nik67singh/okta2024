"""Query parsing utilities for LLM responses.

Parses search queries from various LLM output formats (JSON arrays, numbered lists, bullet lists, etc.).
"""

import ast
import json
import logging
import re
from typing import List

logger = logging.getLogger(__name__)


class QueryParser:
    """Parse search queries from LLM responses."""

    @staticmethod
    def parse_queries(response_text: str) -> List[str]:
        """Parse queries from LLM response.

        Supports JSON arrays, Python lists, numbered lists,
        markdown bullets, and plain newline-separated strings.
        """
        queries = QueryParser._try_json_extraction(response_text)
        if queries:
            return queries
        return QueryParser._parse_lines(response_text)

    @staticmethod
    def _try_json_extraction(text: str) -> List[str]:
        """Extract queries from JSON or Python list format."""
        match = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.DOTALL)
        if match:
            text = match.group(1)

        if not text.strip().startswith("["):
            return []

        try:
            raw = text.strip()
            if len(raw) > 50 * 1024:
                return []
            queries = json.loads(raw)
            if isinstance(queries, list):
                return [str(q).strip() for q in queries if str(q).strip()]
        except (json.JSONDecodeError, ValueError):
            pass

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
            if line[0].isdigit() and "." in line[:5]:
                line = line.split(".", 1)[1].strip()
            if line.startswith(("-", "*", "\u2022")):
                line = line[1:].strip()
            line = line.strip("\"'")
            if line:
                queries.append(line)
        return queries

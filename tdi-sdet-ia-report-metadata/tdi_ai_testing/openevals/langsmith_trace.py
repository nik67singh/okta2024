"""LangSmith trace extractor for fetching instructions_content.

Queries the LangSmith API to retrieve the full hydrated system prompt
(including KB context) that was sent to the agent's LLM. This is used
as `instructions_content` for the A2A judge prompt.

Usage:
    extractor = LangSmithTraceExtractor(
        endpoint="https://langsmith.dev.agents.okta.com/api/v1",
        api_key="lsv2_pt_...",
        project_id="d9ba8482-...",
    )

    # Batch (after all agent calls complete)
    contents = extractor.batch_get_instructions(
        run_ids=["id1", "id2", ...],
        batch_start_time="2026-05-29T08:50:00Z",
    )
"""

from __future__ import annotations

import json
import logging
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass

logger = logging.getLogger(__name__)

_KB_MARKER = "Knowledge Base Context"


@dataclass
class TraceContent:
    run_id: str
    instructions_content: str
    has_kb: bool


class LangSmithTraceExtractor:

    def __init__(self, endpoint: str, api_key: str, project_id: str = "", project_name: str = ""):
        self.endpoint = endpoint.rstrip("/")
        self.api_key = api_key
        self.project_id = project_id
        self._ssl_ctx = ssl.create_default_context()
        self._ssl_ctx.check_hostname = False
        self._ssl_ctx.verify_mode = ssl.CERT_NONE

        if not self.project_id and project_name:
            self.project_id = self._resolve_project_id(project_name)

    def _resolve_project_id(self, project_name: str) -> str:
        """Resolve project name to project ID via LangSmith API."""
        req = urllib.request.Request(
            f"{self.endpoint}/sessions?name={project_name}",
            headers={"x-api-key": self.api_key},
        )
        try:
            with urllib.request.urlopen(req, context=self._ssl_ctx, timeout=10) as resp:
                data = json.loads(resp.read())
            if isinstance(data, list) and data:
                pid = data[0].get("id", "")
                logger.info("Resolved LangSmith project '%s' → %s", project_name, pid)
                return pid
        except Exception as exc:
            logger.warning("Failed to resolve project name '%s': %s", project_name, exc)
        return ""

    def _query_runs(self, filter_expr: str, limit: int = 200) -> list[dict]:
        payload = {
            "session": [self.project_id],
            "limit": limit,
            "run_type": "llm",
            "filter": filter_expr,
        }
        req = urllib.request.Request(
            f"{self.endpoint}/runs/query",
            data=json.dumps(payload).encode(),
            headers={
                "x-api-key": self.api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, context=self._ssl_ctx, timeout=15) as resp:
                data = json.loads(resp.read())
            runs = data.get("runs", []) if isinstance(data, dict) else data
            logger.info("LangSmith query returned %d runs", len(runs))
            return runs
        except urllib.error.HTTPError as exc:
            body = exc.read().decode() if exc.fp else ""
            logger.warning("LangSmith query HTTP %d: %s | payload: %s", exc.code, body[:200], json.dumps(payload)[:200])
            return []
        except Exception as exc:
            logger.warning("LangSmith query failed: %s", exc)
            return []

    def _extract_content(self, run: dict) -> str | None:
        """Extract the longest SystemMessage content from a run's inputs."""
        msgs = run.get("inputs", {}).get("messages", [])
        if not msgs:
            return None
        first_group = msgs[0] if isinstance(msgs[0], list) else msgs
        longest = ""
        for m in first_group:
            if isinstance(m, dict):
                content = m.get("kwargs", {}).get("content", "")
                if len(content) > len(longest):
                    longest = content
        return longest if longest else None

    def batch_get_instructions(
        self,
        run_ids: list[str],
        batch_start_time: str,
    ) -> dict[str, TraceContent]:
        """Fetch instructions_content for multiple traces in one LangSmith query.

        Args:
            run_ids: List of run_ids (trace_ids) from agent API responses.
            batch_start_time: ISO timestamp from before the first agent call.

        Returns:
            Dict keyed by run_id → TraceContent. Missing entries mean
            no LLM trace was found (hardcoded response / trace not propagated).
        """
        filter_expr = f'gte(start_time, "{batch_start_time}")'
        runs = self._query_runs(filter_expr, limit=100)

        if not runs:
            logger.warning("LangSmith returned 0 runs for batch query")
            return {}

        run_id_set = set(run_ids)
        results: dict[str, TraceContent] = {}

        for r in runs:
            trace_id = r.get("trace_id", "")
            if trace_id not in run_id_set:
                continue
            if trace_id in results and results[trace_id].has_kb:
                continue

            content = self._extract_content(r)
            if not content:
                continue

            has_kb = _KB_MARKER in content
            existing = results.get(trace_id)
            if not existing or (has_kb and not existing.has_kb):
                results[trace_id] = TraceContent(
                    run_id=trace_id,
                    instructions_content=content,
                    has_kb=has_kb,
                )

        found = len(results)
        with_kb = sum(1 for t in results.values() if t.has_kb)
        logger.info(
            "LangSmith batch: %d/%d traces found (%d with KB context)",
            found, len(run_ids), with_kb,
        )
        return results

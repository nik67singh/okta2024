import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Sequence, Tuple

logger = logging.getLogger(__name__)

def _tool_name(t) -> str:
    return getattr(t, "name", getattr(t, "name_", str(t)))

def _tool_desc(t) -> str:
    return (getattr(t, "description", "") or "")[:220]

def _brief_tools(tools: Sequence[Any]) -> List[Dict[str, str]]:
    return [{"name": _tool_name(t), "desc": _tool_desc(t)} for t in tools]

def _router_prompt(tool_briefs: List[Dict[str, str]], user_text: str, k: int) -> str:
    topics = [
        "latest product features",
        "latest features",
        "new features",
        "ideas",
        "community",
        "community questions",
        "community answers",
        "help",
        "help center",
        "support center",
        "knowledge articles",
        "knowledge base",
        "kb article",
    ]
    return (
            f"You are a tool router. Choose up to {k} tools by NAME that best solve the user request.\n"
            "Output ONLY valid JSON: {\"tools\": [\"name1\", \"name2\"]}. If no tool fits, output {\"tools\": []}.\n"
            f"Tools: {json.dumps(tool_briefs, ensure_ascii=False)}\n"
            f"User: {user_text}\n"
            "Routing rules:\n"
            "- Use tool \"Websearch\" ONLY if the user request is clearly about any of these topics (exact or close meaning):\n"
            f"  " + ", ".join(topics) + "\n"
                                        "- When using \"Websearch\", it must be for obtaining current or up-to-date info specifically from okta.com or auth0.com domains. Do NOT choose it for other domains.\n"
                                        "- If the request is NOT about those topics, prefer \"KendraAdvancedRAGQuery\" (internal structured/retrieval).\n"
                                        "- If ambiguous, choose \"KendraAdvancedRAGQuery\".\n"
                                        "- Never choose \"Websearch\" for generic product architecture, configuration, SDK usage, API details, code, or troubleshooting unless explicitly tied to one of the listed topics.\n"
                                        "- Do not invent tool names. Only return names from the provided tool list.\n"
                                        "Return only the JSON. No explanations."
    )


class _TTLCache:
    def __init__(self, ttl_s: int = 300, max_items: int = 1024):
        self.ttl_s = ttl_s
        self.max_items = max_items
        self._store: Dict[str, Tuple[float, Any]] = {}

    def get(self, key: str):
        now = time.monotonic()
        item = self._store.get(key)
        if not item:
            return None
        exp, val = item
        if exp < now:
            self._store.pop(key, None)
            return None
        return val

    def set(self, key: str, val: Any):
        if len(self._store) >= self.max_items:
            # simple eviction: drop an arbitrary item
            self._store.pop(next(iter(self._store)), None)
        self._store[key] = (time.monotonic() + self.ttl_s, val)

class ToolSelectService:
    """
    Explicit tool-selection service with timeout, small prompt, and TTL cache.

    llm_service: must expose get_llm(agent_id, config_type='question') returning a fast model.
    """
    def __init__(
        self,
        llm_service,
        top_k: int = 2,
        timeout_s: float = 8.0,
        cache_ttl_s: int = 300,
        enable_cache: bool = True,
    ):
        self.llm_service = llm_service  
        self.top_k = top_k
        self.timeout_s = timeout_s
        self.cache = _TTLCache(cache_ttl_s) if enable_cache else None

    def _cache_key(self, agent_id: str, user_text: str, tools: Sequence[Any]) -> str:
        tool_sig = ",".join(sorted(_tool_name(t) for t in tools))[:512]
        # coarse key on last message + tool signature
        u = (user_text or "")[:512]
        logger.info("ToolSelectService: cache key for agent %s: tools=%s user_text=%s", agent_id, tool_sig, u)
        return f"{agent_id}|{self.top_k}|{tool_sig}|{hash(str(u))}"

    async def _call_selector(self, agent_id: str, user_text: str, tools: Sequence[Any]) -> List[str]:
        llm_selector = await self.llm_service.get_llm(agent_id, config_type="question")
        briefs = _brief_tools(tools)
        prompt = _router_prompt(briefs, user_text, self.top_k)

        async def _invoke():
            # Prefer selector model with low max_tokens, temp=0, max_retries=0 in LLMService.
            resp = await llm_selector.ainvoke(prompt)
            txt = getattr(resp, "content", None) or str(resp)
            # extract JSON
            try:
                data = json.loads(txt)
            except Exception:
                start, end = txt.find("{"), txt.rfind("}") + 1
                data = json.loads(txt[start:end]) if (start != -1 and end > start) else {"tools": []}
            chosen = data.get("tools", []) or []
            if chosen == []:
                chosen = ['KendraAdvancedRAGQuery'] if any(_tool_name(t) for t in tools) else []
            names = {_tool_name(t) for t in tools}
            return [n for n in chosen if n in names][: self.top_k]

        try:
            return await asyncio.wait_for(_invoke(), timeout=self.timeout_s)
        except asyncio.TimeoutError:
            logger.warning("ToolSelectService: router timed out after %.1fs", self.timeout_s)
            return []
        except Exception as e:
            logger.exception("ToolSelectService: router failed: %s", e)
            return []

    async def select_tool_names(
        self, agent_id: str, tools: Sequence[Any], user_text: str, use_cache: bool = True
    ) -> List[str]:
        if use_cache and self.cache:
            key = self._cache_key(agent_id, user_text, tools)
            cached = self.cache.get(key)
            if cached is not None:
                return cached
        chosen = await self._call_selector(agent_id, user_text, tools)
        if use_cache and self.cache:
            self.cache.set(self._cache_key(agent_id, user_text, tools), chosen)
        return chosen

    async def select_tools(
        self, agent_id: str, tools: Sequence[Any], user_text: str, use_cache: bool = True
    ) -> List[Any]:
        names = await self.select_tool_names(agent_id, tools, user_text, use_cache=use_cache)
        idx = { _tool_name(t): t for t in tools }
        return [idx[n] for n in names if n in idx]
import httpx
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from litellm.integrations.custom_logger import CustomLogger

SEARXNG_URL = "http://searxng.litellm.svc.cluster.local:8080"
MAX_RESULTS = 5


def _is_web_search_tool(tool: dict) -> bool:
    name = tool.get("name", "")
    tool_type = tool.get("type", "")
    func_name = tool.get("function", {}).get("name", "")
    return (
        name in ("web_search", "litellm_web_search")
        or func_name in ("web_search", "litellm_web_search")
        or tool_type.startswith("web_search_")
    )


def _extract_query(messages: List[Dict]) -> str:
    for msg in reversed(messages):
        if msg.get("role") == "user":
            content = msg.get("content", "")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        return block.get("text", "")
    return ""


async def _search(query: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{SEARXNG_URL}/search",
                params={"q": query, "format": "json", "categories": "general"},
            )
            if resp.status_code != 200:
                return ""
            data = resp.json()
            results = data.get("results", [])[:MAX_RESULTS]
            if not results:
                return ""
            parts = [
                f"Title: {r.get('title', '')}\nURL: {r.get('url', '')}\nSummary: {r.get('content', '')}"
                for r in results
            ]
            return "\n\n---\n\n".join(parts)
    except Exception:
        return ""


class WebSearchPreInjectionHook(CustomLogger):
    """
    Intercepts requests with a web_search tool or web_search=true, queries
    SearXNG, and injects results into the system prompt before the model call.
    The model receives pre-fetched search context instead of needing to call a tool.
    """

    async def async_pre_call_hook(
        self, user_api_key_dict: Any, cache: Any, data: dict, call_type: str
    ) -> dict:
        tools = data.get("tools") or []
        has_web_search_tool = any(_is_web_search_tool(t) for t in tools)
        has_web_search_flag = bool(data.get("web_search"))

        if not has_web_search_tool and not has_web_search_flag:
            return data

        # Always remove web_search tools — must happen even if no query text is found,
        # otherwise the raw web_search_20250305 type reaches Bedrock and fails validation.
        filtered_tools = [t for t in tools if not _is_web_search_tool(t)]
        if filtered_tools:
            data["tools"] = filtered_tools
        else:
            data.pop("tools", None)
        data.pop("web_search", None)

        query = _extract_query(data.get("messages", []))
        if not query:
            return data

        search_results = await _search(query)
        if search_results:
            now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            system_msg = (
                f"Current time: {now_utc}\n\n"
                f"Web search results for: {query!r}\n\n"
                f"{search_results}\n\n"
                "Use the above search results to answer the user's question accurately. "
                "The current time above is authoritative — do not rely on timestamps in search results."
            )
            messages = data.get("messages", [])
            if messages and messages[0].get("role") == "system":
                messages[0]["content"] += "\n\n" + system_msg
            else:
                messages.insert(0, {"role": "system", "content": system_msg})
            data["messages"] = messages

        return data


# Module-level instance required: get_instance_fn() returns getattr(module, name),
# which is the class itself if only a class is defined. The proxy's pre_call_hook loop
# checks isinstance(_callback, CustomLogger) which fails for a class object.
# Reassigning to an instance makes get_instance_fn() return the instance correctly.
WebSearchPreInjectionHook = WebSearchPreInjectionHook()

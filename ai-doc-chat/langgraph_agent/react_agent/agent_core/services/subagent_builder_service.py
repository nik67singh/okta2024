from typing import Any, Dict, List, Optional, Callable, Tuple
import logging

from .prompt_builder import PromptBuilderService
from .llm_service import LLMService

logger = logging.getLogger(__name__)


# Guard middleware
from typing import Any, Callable
from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import AIMessage

class ToolSequenceGuard(AgentMiddleware):
    """
    Prevents sending a model request if the previous assistant message
    contains tool_calls that have not yet been resolved by ToolMessage(s).
    """
    async def awrap_model_call(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        msgs = getattr(request, "messages", None) or getattr(request, "input", None) or []
        if msgs and isinstance(msgs[-1], AIMessage) and getattr(msgs[-1], "tool_calls", None):
            raise RuntimeError(
                "Unresolved tool_calls detected. Expected ToolMessage(s) immediately "
                "after the last assistant tool_use. Aborting model call."
            )
        return await handler(request)

class SubagentBuilderService:
    """
    Builds DeepAgents subagents dynamically from MCP-discovered tools.
    - Separates Kendra vs WebSearch by metadata/name heuristics
    - Applies per-subagent middleware (e.g., tool call limits)
    - Provides a fingerprint for cache keys
    """

    def __init__(
        self,
        run_limit: int = 8,
        agnet_id: Optional[str] = None,
        llm_service: Optional[LLMService] = None,
        prompt_builder: Optional[PromptBuilderService] = None,
    ):
        
        logger.info("Initializing SubagentBuilderService")
        self.prompt_builder = prompt_builder
        self.agent_id = agnet_id
        self.llm_service = llm_service
        
        self.run_limit = run_limit
        
        

    def _match_groups(self, tools: List[Any]) -> Tuple[List[Any], List[Any]]:
        kendra_tools, web_tools = [], []
        for t in tools:
            meta = getattr(t, "metadata", {}) or {}
            server = str(meta.get("mcp_server") or meta.get("server") or "")
            name = str(getattr(t, "name", "")).lower()
            desc = str(getattr(t, "description", "")).lower()

            is_kendra = ("kendra" in server.lower()) or ("kendra" in name) or ("kendra" in desc)
            is_web = (
                ("web" in server.lower()) or ("search" in server.lower())
                or ("web" in name) or ("search" in name)
                or ("web" in desc) or ("search" in desc)
            )

            if is_kendra:
                kendra_tools.append(t)
            elif is_web:
                web_tools.append(t)
        return kendra_tools, web_tools

    async def build(self, tools: List[Any]) -> List[Dict[str, Any]]:
        # SUBAGENTS DISABLED - Return empty list
        logger.info("Subagents are disabled, returning empty list")
        return []
        
        # Original code (disabled):
        # kendra_tools, web_tools = self._match_groups(tools)
        # subagents: List[Dict[str, Any]] = []

        # # Get LLM instance asynchronously
        # # llm = await self.llm_service.get_llm(self.agent_id, config_type="question")
        # guard = ToolSequenceGuard()
        # if kendra_tools:
        #     self.kendra_system_prompt = self.prompt_builder.get_kendra_prompt() 
        
        #     subagents.append({
        #         "name": "kendra-researcher",
        #         "description": "Enterprise document search and synthesis (Kendra). MUST output KENDRA_EVAL with coverage score. If coverage < 1.0, the orchestrator will automatically route to web search.",
        #         "system_prompt": self.kendra_system_prompt
        #     })

        # if web_tools:
        #     self.web_system_prompt = self.prompt_builder.get_websearch_prompt()
        #     subagents.append({
        #         "name": "websearch-researcher",
        #         "description": "Web search for current/public information. Use when Kendra coverage < 1.0 or question is clearly external/public. Searches okta.com, auth0.com and other authoritative sources.",
        #         "system_prompt": self.web_system_prompt
        #     })

        # return subagents

    def fingerprint(self, tools: List[Any]) -> str:
        """
        Deterministic fingerprint for cache keys based on tool names and prompts.
        """
        ktools, wtools = self._match_groups(tools)

        def names(lst: List[Any]) -> Tuple[str, ...]:
            return tuple(sorted(str(getattr(t, "name", "")) for t in lst))
        
        fp_parts = []
        
        # Add Kendra subagent to fingerprint if Kendra tools are available
        if ktools:
            kendra_prompt = getattr(self, 'kendra_system_prompt', '')
            fp_parts.append(("kendra-researcher", names(ktools), kendra_prompt))
        
        # Add WebSearch subagent to fingerprint if web tools are available
        if wtools:
            web_prompt = getattr(self, 'web_system_prompt', '')
            fp_parts.append(("websearch-researcher", names(wtools), web_prompt))
        
        # Add run_limit to fingerprint
        fp_parts.append(self.run_limit)
        
        fp = tuple(fp_parts)
        return str(hash(fp))
    
    
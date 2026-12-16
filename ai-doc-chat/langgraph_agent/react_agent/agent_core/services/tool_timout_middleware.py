import asyncio
from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import ToolMessage

class ToolTimeoutMiddleware(AgentMiddleware):
    def __init__(self, timeout_s: float = 20.0, label: str = "TOOL_TIMEOUT"):
        self.timeout_s = timeout_s
        self.label = label

    async def awrap_tool_call(self, request, handler):
        try:
            return await asyncio.wait_for(handler(request), timeout=self.timeout_s)
        except asyncio.TimeoutError:
            tool_call_id = getattr(getattr(request, "tool_call", None), "id", None)
            return ToolMessage(
                content=f"{self.label}: exceeded {self.timeout_s}s; skipping.",
                tool_call_id=tool_call_id,
            )
        except Exception as e:
            tool_call_id = getattr(getattr(request, "tool_call", None), "id", None)
            return ToolMessage(content=f"TOOL_ERROR: {e}", tool_call_id=tool_call_id)

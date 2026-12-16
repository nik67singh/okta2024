"""Execute a routed A2A skill by sending the request to the remote agent."""

from typing import Optional

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime
from observability import get_logger

from agent_core.core.errors import ErrorCode
from agent_core.core.prompt_config import PromptConfig
from agent_core.graph.state import AgentState, UserContext
from agent_core.services.a2a.client import A2AClient, A2ACompleted, A2AInterrupted
from agent_core.services.tools.tool_auth import MCPNotConnectedError, is_user_not_connected

logger = get_logger(__name__)


def _failed(content: str, status: str = "error") -> dict:
    return {
        "pending_hitl": {},
        "subgraph_entry_action": "fresh",
        "skill_messages": [AIMessage(content=content)],
        "skill_status": status,
    }


def _unauthorized(error: MCPNotConnectedError, skill_name: str) -> Optional[dict]:
    """Fixed answer for a connector the user can't use; None when it's a system error.

    Mirrors execute_mcp_tool: no status or 404 means the user has to (re)connect;
    401/403 means IDGW refused this user, which reconnecting can't fix. Anything
    else (5xx) is an outage and keeps the generic failure.
    """
    if is_user_not_connected(error.status):
        return _failed(
            f"It seems your query requires {error.connector_id} and it's not connected. "
            "Could you connect this application? If already connected, please try "
            "reconnecting the app and/or try again after a few minutes!",
            status="unauthorized",
        )
    if error.status in (401, 403):
        return _failed(
            f"I couldn't get authorized to use {skill_name or error.connector_id} for you.",
            status="unauthorized",
        )
    return None


class A2ANode:
    def __init__(self, client: A2AClient, guardrails=None):
        self.client = client
        self.guardrails = guardrails

    async def _cancel(self, state: AgentState, user_context: dict, task_id: str, skill_id: str) -> bool:
        """Best-effort CancelTask. False when the remote task may still be open."""
        try:
            await self.client.send_message(
                "", state.get("a2a_config") or {}, user_context, task_id=task_id, cancel=True,
            )
            return True
        except Exception:
            logger.warning("A2A cancellation failed", event_type="a2a_cancel_failed", skill_id=skill_id)
            return False

    async def _screen_pii(self, text: str, state: AgentState) -> Optional[str]:
        """Apply the skill's PII policy to a reply; None when the policy blocks it.

        load_skill screens the first send, but a resume re-enters here directly,
        so the user's answer to a remote question is screened at this point.
        """
        guardrail_config = state.get("skill_guardrail_config") or {}
        policy = guardrail_config.get("pii_policy", "allow")
        if policy == "allow" or not self.guardrails:
            return text
        result = await self.guardrails.check_pii(text, policy, guardrail_config.get("pii_entities"))
        if not result.passed:
            return None
        return result.modified_content or text

    async def __call__(
        self,
        state: AgentState,
        config: Optional[RunnableConfig] = None,
        runtime: Optional[Runtime[UserContext]] = None,
    ) -> dict:
        skill_id = str((state.get("active_skill") or {}).get("skill_id", ""))
        pending = state.get("pending_hitl") or {}
        continuation = state.get("subgraph_entry_action") == "resume"
        configurable = (config or {}).get("configurable", {})
        auth_user = configurable.get("langgraph_auth_user")
        user_context = {
            "access_token": configurable.get("__access_token"),
            "user_id": auth_user.get("identity") if isinstance(auth_user, dict) else getattr(auth_user, "identity", None),
            "thread_id": configurable.get("thread_id"),
            "ref_id": runtime.context.get("ref_id") if runtime and runtime.context else None,
            "skill_id": skill_id,
            "agent_name": state.get("agent_name"),
        }
        if continuation and pending.get("status") == "rejected":
            cancelled = await self._cancel(state, user_context, pending["a2a_task_id"], skill_id)
            return {
                "pending_hitl": {},
                "subgraph_entry_action": "fresh",
                "skill_messages": [
                    AIMessage(
                        content="You rejected this action. The remote request was not continued."
                        if cancelled
                        else "You rejected this action, however there was an error cancelling the remote request. Cancellation may or may not have been processed."
                    )
                ],
                "skill_status": "rejected",
            }

        # Same selection as model_node: the reasoner's composed request, else the
        # raw question (fast path, where _reasoner_skill_query is never a str).
        skill_query = state.get("_reasoner_skill_query")
        text = skill_query if isinstance(skill_query, str) else state.get("question", "")
        if continuation:
            text = pending.get("resume_text") or ""
            if pending.get("status") != "answered" or not text.strip():
                return _failed("The remote task could not be resumed without an answer.")
            screened = await self._screen_pii(text, state)
            if screened is None:
                # Same outcome as a blocked first request: nothing reaches the remote
                # agent, and the task left waiting for this answer is released.
                logger.warning("PII detected in A2A reply — blocking", event_type="input_pii_blocked", skill_id=skill_id)
                await self._cancel(state, user_context, pending["a2a_task_id"], skill_id)
                return {
                    "pending_hitl": {},
                    "subgraph_entry_action": "fresh",
                    "skill_blocked": True,
                    "final_answer": PromptConfig.PII_BLOCKED_MESSAGE,
                }
            text = screened

        try:
            response = await self.client.send_message(
                text,
                state.get("a2a_config") or {},
                user_context,
                task_id=pending.get("a2a_task_id") if continuation else None,
                context_id=pending.get("a2a_context_id")
                if continuation
                else (state.get("a2a_contexts") or {}).get(skill_id),
            )
        except MCPNotConnectedError as e:
            skill_name = (state.get("active_skill") or {}).get("skill_name") or ""
            unauthorized = _unauthorized(e, skill_name)
            if unauthorized is None:
                # IDGW 5xx is an outage, not an authorization problem.
                logger.warning("A2A execution failed", event_type="a2a_failure", skill_id=skill_id, exc_info=True)
                return _failed("The remote agent could not complete this request.")
            # Expected per-user state, like execute_mcp_tool's not-connected path:
            # a warning without a traceback, and no failure event.
            logger.warning(
                "A2A skill skipped — connector not authorized",
                event_type="a2a_unauthorized",
                skill_id=skill_id,
                connector_id=e.connector_id,
                reason=e.reason,
                status=e.status,
            )
            return unauthorized
        except Exception:
            logger.warning("A2A execution failed", event_type="a2a_failure", skill_id=skill_id, exc_info=True)
            return _failed("The remote agent could not complete this request.")

        if not isinstance(response, (A2ACompleted, A2AInterrupted)):
            return _failed("The remote agent could not complete this request.")
        remembered = {"a2a_contexts": {skill_id: response.context_id}} if response.context_id else {}
        if isinstance(response, A2AInterrupted) and response.state == "auth_required":
            # A2A AUTH_REQUIRED asks for credentials delivered out-of-band, which Dex
            # can't supply yet. Fail closed: release the remote task, never reply in-band.
            logger.warning(
                "A2A auth_required is unsupported — failing closed",
                event_type="a2a_auth_required_unsupported",
                error_code=ErrorCode.A2A_AUTH_REQUIRED_UNSUPPORTED.value,
                skill_id=skill_id,
            )
            await self._cancel(state, user_context, response.task_id, skill_id)
            return {**remembered, **_failed(
                "The remote agent needs additional authorization that I can't provide yet.",
                status="unauthorized",
            )}
        if isinstance(response, A2AInterrupted):
            logger.info("A2A input required", event_type="a2a_input_required", skill_id=skill_id)
            return {
                **remembered,
                "pending_hitl": {
                    "kind": "a2a_input",
                    "status": "awaiting",
                    "a2a_task_id": response.task_id,
                    "a2a_context_id": response.context_id,
                    "question": response.question,
                    "anchor_step_id": state.get("_reasoner_step_id"),
                },
                "subgraph_entry_action": "fresh",
            }

        logger.info("A2A execution completed", event_type="a2a_completed", skill_id=skill_id)
        # The answer rides skill_messages; collect_result picks up the last AIMessage.
        return {
            **remembered,
            "pending_hitl": {},
            "subgraph_entry_action": "fresh",
            "skill_messages": [AIMessage(content=response.content)],
            "skill_status": "success",
        }

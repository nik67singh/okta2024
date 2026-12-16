"""Tests for agent observability instrumentation.

Covers:
- Resolution type classification
- System classification for agentic actions
- State schema fields
- Structured log events across instrumented nodes (via structlog.testing.capture_logs)

Note: core emit_metric / emit_counter behaviour is tested in
libs/python/observability/tests/test_observability.py — not duplicated here.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from structlog.testing import capture_logs

# ---------------------------------------------------------------------------
# Minimal environment for imports (logging_config requires these)
# ---------------------------------------------------------------------------
import os
os.environ.setdefault("SERVICE_NAME", "test-agent")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("AWS_REGION", "us-west-2")


# ── Resolution Type Classification Tests ──────────────────────────────────

class TestDeriveResolutionType:
    """Tests for PostprocessNode._derive_resolution_type."""

    @staticmethod
    def _classify(state_overrides: dict) -> str:
        from agent_core.graph.nodes.postprocess import PostprocessNode
        base_state = {
            "pending_hitl": None,
            "guardrail_status": "passed",
            "skill_blocked": None,
            "router_result": {"skill_id": "s1", "skill_name": "test"},
            "skill_status": "success",
        }
        base_state.update(state_overrides)
        return PostprocessNode._derive_resolution_type(base_state)

    def test_resolved(self):
        assert self._classify({}) == "resolved"

    def test_escalated_via_hitl(self):
        assert self._classify({"pending_hitl": {"status": "escalation_required"}}) == "escalated"

    def test_blocked_via_guardrail(self):
        assert self._classify({"guardrail_status": "blocked"}) == "blocked"

    def test_blocked_via_skill_topic(self):
        assert self._classify({"skill_blocked": True}) == "blocked"

    def test_fallback_no_router_result(self):
        assert self._classify({"router_result": None}) == "fallback"

    def test_fallback_empty_skill_id(self):
        assert self._classify({"router_result": {"skill_id": None}}) == "fallback"

    def test_escalated_via_skill_error(self):
        assert self._classify({"skill_status": "error"}) == "escalated"

    def test_escalated_via_skill_timeout(self):
        assert self._classify({"skill_status": "timeout"}) == "escalated"

    def test_escalated_via_skill_unauthorized(self):
        assert self._classify({"skill_status": "unauthorized"}) == "escalated"


# ── System Classification Tests ───────────────────────────────────────────

class TestClassifySystem:
    """Tests for execute_mcp_tool._classify_system."""

    def test_workday(self):
        from agent_core.graph.nodes.execute_mcp_tool import _classify_system
        assert _classify_system("workday-get-expenses") == "Workday"

    def test_servicenow(self):
        from agent_core.graph.nodes.execute_mcp_tool import _classify_system
        assert _classify_system("servicenow-create-ticket") == "ServiceNow"

    def test_snow_alias(self):
        from agent_core.graph.nodes.execute_mcp_tool import _classify_system
        assert _classify_system("snow-incidents") == "ServiceNow"

    def test_okta(self):
        from agent_core.graph.nodes.execute_mcp_tool import _classify_system
        assert _classify_system("okta-identity-verify") == "OktaIdentity"

    def test_kendra(self):
        from agent_core.graph.nodes.execute_mcp_tool import _classify_system
        assert _classify_system("KendraAdvancedRAGQuery") == "Kendra"

    def test_unknown_with_skill_config(self):
        from agent_core.graph.nodes.execute_mcp_tool import _classify_system
        assert _classify_system("custom-tool", {"category_name": "Finance"}) == "Finance"

    def test_unknown_without_skill_config(self):
        from agent_core.graph.nodes.execute_mcp_tool import _classify_system
        assert _classify_system("custom-tool") == "unknown"


# ── Setup Node Structured Log Tests ───────────────────────────────────────

class TestSetupNodeLogs:
    """Verify SetupNode emits structured session_start log."""

    @pytest.mark.asyncio
    async def test_session_start_log(self):
        from agent_core.graph.nodes.setup import SetupNode
        from langchain_core.messages import HumanMessage

        mock_guardrails = AsyncMock()
        mock_guardrails.check_input = AsyncMock(return_value=MagicMock(passed=True, modified_content=None))
        mock_db = MagicMock()
        mock_db.get_agent_name = MagicMock(return_value="Test Agent")

        node = SetupNode(guardrails=mock_guardrails, db=mock_db)
        state = {
            "messages": [HumanMessage(content="What is VPN?")],
            "user_id": "user123",
            "session_id": "sess456",
        }
        config = {"configurable": {"agent_id": "a1", "channel": "slack"}}

        # SetupNode reads user_id/ref_id from runtime.context (Runtime[UserContext])
        mock_runtime = MagicMock()
        mock_runtime.context = {"user_id": "user123", "ref_id": "ref456", "user_meta": {}}

        with capture_logs() as logs:
            result = await node(state, config, runtime=mock_runtime)

        # Find the session_start log (field renamed from `event` → `event_type`
        # to avoid collision with structlog's reserved `event` key).
        start_events = [e for e in logs if e.get("event_type") == "session_start"]
        assert len(start_events) == 1
        ev = start_events[0]
        # channel is not logged (always unknown from API) but IS kept in state
        assert "channel" not in ev
        assert ev["user_id"] == "user123"
        assert ev["agent_name"] == "Test Agent"

        # Verify state output includes _channel (kept for potential future use)
        assert result["_channel"] == "slack"
        assert result["_session_start_ms"] is not None


# ── Intent Check Structured Log Tests ─────────────────────────────────────

class TestIntentCheckLogs:
    """Verify IntentCheckNode emits structured routing_decision log."""

    @pytest.mark.asyncio
    async def test_routing_decision_fast_path(self):
        from agent_core.graph.nodes.intent_check import IntentCheckNode

        mock_registry = AsyncMock()
        mock_registry.get_enabled_skills = AsyncMock(return_value=[
            {"skill_id": "s1", "skill_name": "ask-bt", "skill_description": "IT help", "category_name": "IT"},
        ])
        mock_router = AsyncMock()
        mock_router.route = AsyncMock(return_value=[
            {"skill_id": "s1", "skill_name": "ask-bt", "confidence": 0.95, "category_name": "IT"},
        ])
        # IntentCheckNode.__init__ reads numeric thresholds from router._config
        mock_router._config = MagicMock(
            FAST_PATH_CONFIDENCE=0.82,
            FAST_PATH_GAP=0.15,
        )

        node = IntentCheckNode(registry=mock_registry, router=mock_router)
        state = {"question": "How do I connect VPN?", "agent_name": "Test Agent", "user_id": "u1", "session_id": "s1"}

        # The intent fast path is off by default; this test covers its log shape.
        with patch("agent_core.graph.nodes.intent_check.PromptConfig.ENABLE_INTENT_FAST_PATH", True), \
                capture_logs() as logs:
            result = await node(state)

        routing_events = [e for e in logs if e.get("event_type") == "routing_decision"]
        assert len(routing_events) == 1
        ev = routing_events[0]
        assert ev["routing_path"] == "fast_path"
        assert ev["confidence_score"] == 0.95
        assert ev["is_fast_path"] is True
        assert ev["domain"] == "IT"
        assert result["_domains_routed"] == ["IT"]

    @pytest.mark.asyncio
    async def test_routing_decision_fallback(self):
        from agent_core.graph.nodes.intent_check import IntentCheckNode

        mock_registry = AsyncMock()
        mock_registry.get_enabled_skills = AsyncMock(return_value=[])
        mock_router = AsyncMock()
        mock_router.route = AsyncMock(return_value=[])
        mock_router._config = MagicMock(
            FAST_PATH_CONFIDENCE=0.82,
            FAST_PATH_GAP=0.15,
        )

        node = IntentCheckNode(registry=mock_registry, router=mock_router)
        state = {"question": "Hello!", "agent_name": "Test Agent", "user_id": "u1", "session_id": "s1"}

        with capture_logs() as logs:
            result = await node(state)

        routing_events = [e for e in logs if e.get("event_type") == "routing_decision"]
        assert len(routing_events) == 1
        assert routing_events[0]["routing_path"] == "fallback"


# ── Execute MCP Tool Structured Log Tests ─────────────────────────────────

class TestExecuteMCPToolLogs:
    """Verify ExecuteMCPToolNode emits domain, system, and agentic_action logs."""

    @pytest.mark.asyncio
    async def test_successful_call_logs(self):
        from agent_core.graph.nodes.execute_mcp_tool import ExecuteMCPToolNode
        from langchain_core.messages import AIMessage

        mock_loader = AsyncMock()

        mock_tool = AsyncMock()
        mock_tool.name = "workday-get-expenses"
        mock_tool.ainvoke = AsyncMock(return_value='{"expenses": []}')
        mock_loader.load_tools_with_server_map = AsyncMock(
            return_value=([mock_tool], {"workday-get-expenses": "workday-mcp"}, [])
        )

        node = ExecuteMCPToolNode(loader=mock_loader)

        ai_msg = AIMessage(content="", tool_calls=[{
            "id": "tc1", "name": "workday-get-expenses", "args": {"employee_id": "123"},
        }])

        state = {
            "skill_messages": [ai_msg],
            "active_skill": {"skill_name": "EXPENSE", "skill_id": "s1", "category_name": "Finance"},
            "skill_tool_configs": [{"tool_server_name": "workday-mcp", "tool_server_url": "http://localhost"}],
            "agent_name": "Test",
            "user_id": "u1",
            "session_id": "sess1",
            "consecutive_errors": 0,
        }

        with capture_logs() as logs:
            result = await node(state)

        # Check mcp_call log has domain, system, and tool_server_name
        mcp_events = [e for e in logs if e.get("event_type") == "mcp_call"]
        assert len(mcp_events) == 1
        assert mcp_events[0]["domain"] == "Finance"
        assert mcp_events[0]["system"] == "Workday"
        assert mcp_events[0]["tool_server_name"] == "workday-mcp"

        # Check agentic_action log
        action_events = [e for e in logs if e.get("event_type") == "agentic_action"]
        assert len(action_events) == 1
        payload = action_events[0]["payload"]
        assert payload["system"] == "Workday"
        assert payload["success"] is True
        assert payload["tool_server_name"] == "workday-mcp"

    @pytest.mark.asyncio
    async def test_failed_call_increments_consecutive_errors(self):
        """MCP failure returns ToolMessage with error content and increments consecutive_errors."""
        from agent_core.core.prompt_config import PromptConfig
        from agent_core.graph.nodes.execute_mcp_tool import ExecuteMCPToolNode
        from langchain_core.messages import AIMessage, ToolMessage

        mock_loader = AsyncMock()
        mock_tool = AsyncMock()
        mock_tool.name = "workday-get-expenses"
        mock_tool.ainvoke = AsyncMock(side_effect=ConnectionError("MCP server unreachable"))
        mock_loader.load_tools_with_server_map = AsyncMock(
            return_value=([mock_tool], {"workday-get-expenses": "workday-mcp"}, [])
        )

        node = ExecuteMCPToolNode(loader=mock_loader)

        ai_msg = AIMessage(content="", tool_calls=[{
            "id": "tc1", "name": "workday-get-expenses", "args": {"employee_id": "123"},
        }])

        state = {
            "skill_messages": [ai_msg],
            "active_skill": {"skill_name": "EXPENSE", "skill_id": "s1", "category_name": "Finance"},
            "skill_tool_configs": [{"tool_server_name": "workday-mcp", "tool_server_url": "http://localhost"}],
            "agent_name": "Test",
            "user_id": "u1",
            "session_id": "sess1",
            "consecutive_errors": 0,
        }

        with patch("agent_core.graph.nodes.execute_mcp_tool.push_thinking_step") as mock_think, \
                capture_logs() as logs:
            result = await node(state)

        expected_msg = PromptConfig.MCP_FAILURE_MESSAGE.format(tool_name="workday-get-expenses")

        # Thinking step emitted for UI trail (graceful, not raw error)
        mock_think.assert_called_once_with("execute_tool", expected_msg)

        # ToolMessage nudges LLM to answer from context
        tool_msgs = result["skill_messages"]
        assert len(tool_msgs) == 1
        assert isinstance(tool_msgs[0], ToolMessage)
        assert "workday-get-expenses is temporarily unavailable" in tool_msgs[0].content

        # consecutive_errors incremented for loop-safety
        assert result["consecutive_errors"] == 1

        # mcp_call logged with status_code=500 and tool_server_name
        mcp_events = [e for e in logs if e.get("event_type") == "mcp_call"]
        assert len(mcp_events) == 1
        assert mcp_events[0]["status_code"] == 500
        assert mcp_events[0]["tool_server_name"] == "workday-mcp"


# ── Partial Success Resolution Tests ─────────────────────────────────────

class TestPartialSuccessResolution:
    """Tests for _derive_resolution_type with parallel skill partial success."""

    @staticmethod
    def _classify(state_overrides: dict) -> str:
        from agent_core.graph.nodes.postprocess import PostprocessNode
        base_state = {
            "pending_hitl": None,
            "guardrail_status": "passed",
            "skill_blocked": None,
            "router_result": {"skill_id": "s1", "skill_name": "test"},
            "skill_status": "success",
        }
        base_state.update(state_overrides)
        return PostprocessNode._derive_resolution_type(base_state)

    def test_partial_success_resolved(self):
        """Reasoner path: one skill succeeded + one failed + final_answer present → resolved."""
        assert self._classify({
            "is_fast_path": False,
            "skill_status": "error",
            "final_answer": "Based on HR policy...",
            "reasoning_steps": [
                {"skill": "hr-policy", "status": "success"},
                {"skill": "workday-lookup", "status": "error"},
            ],
        }) == "resolved"

    def test_all_failed_escalated(self):
        """Reasoner path: all skills failed → escalated (no success in steps)."""
        assert self._classify({
            "is_fast_path": False,
            "skill_status": "error",
            "final_answer": "I couldn't find...",
            "reasoning_steps": [
                {"skill": "workday-lookup", "status": "error"},
                {"skill": "snow-tickets", "status": "timeout"},
            ],
        }) == "escalated"

    def test_fast_path_error_still_escalated(self):
        """Fast path: single skill error → escalated (unchanged behavior)."""
        assert self._classify({
            "is_fast_path": True,
            "skill_status": "error",
        }) == "escalated"

    def test_partial_success_no_final_answer(self):
        """Reasoner path: success step but no final_answer → escalated."""
        assert self._classify({
            "is_fast_path": False,
            "skill_status": "error",
            "final_answer": None,
            "reasoning_steps": [
                {"skill": "hr-policy", "status": "success"},
            ],
        }) == "escalated"


# ── Setup Node run_id Tests ───────────────────────────────────────────────

class TestSetupNodeRunId:
    """Verify SetupNode binds run_id into the log context."""

    @pytest.mark.asyncio
    async def test_run_id_bound_from_config(self):
        import structlog
        from agent_core.graph.nodes.setup import SetupNode
        from langchain_core.messages import HumanMessage

        mock_guardrails = AsyncMock()
        mock_guardrails.check_input = AsyncMock(return_value=MagicMock(passed=True, modified_content=None))
        mock_db = MagicMock()
        mock_db.get_agent_name = MagicMock(return_value="Test Agent")

        node = SetupNode(guardrails=mock_guardrails, db=mock_db)
        state = {"messages": [HumanMessage(content="Hello")], "session_id": "s1"}
        config = {
            "run_id": "run-abc-999",
            "configurable": {"agent_id": "a1", "thread_id": "t1"},
        }
        mock_runtime = MagicMock()
        mock_runtime.context = {"user_id": "u1", "ref_id": "r1", "user_meta": {}}

        structlog.contextvars.clear_contextvars()
        await node(state, config, runtime=mock_runtime)

        ctx = structlog.contextvars.get_contextvars()
        assert ctx.get("run_id") == "run-abc-999"
        assert ctx.get("thread_id") == "t1"


# ── Load Skill Structured Log Tests ──────────────────────────────────────

class TestLoadSkillNodeLogs:
    """Verify LoadSkillNode emits skill_execution_start with all required fields."""

    @pytest.mark.asyncio
    async def test_skill_execution_start_log(self):
        from agent_core.graph.nodes.load_skill import LoadSkillNode
        from langchain_core.messages import HumanMessage

        mock_registry = AsyncMock()
        mock_registry.get_skill_config = AsyncMock(return_value={
            "skill_id": "sk-001",
            "skill_name": "expense-bot",
            "skill_type": "action",
            "category_name": "Finance",
            "system_prompt_name": "expense-bot-system-prompt",
            "tools": [],
            "guardrail_config": {},
        })
        mock_loader = AsyncMock()
        mock_loader.load_prompt_with_model = AsyncMock(return_value=("You are a helpful bot.", None))
        mock_loader.load_tools = AsyncMock(return_value=[])
        mock_loader.load_tools_with_server_map = AsyncMock(return_value=([], {}, []))
        mock_loader.prompt_service = AsyncMock()
        mock_loader.prompt_service.get_mcp_prompt = AsyncMock(return_value=None)

        node = LoadSkillNode(registry=mock_registry, loader=mock_loader)
        state = {
            "router_result": {"skill_id": "sk-001", "skill_name": "expense-bot"},
            "question": "What are my expenses?",
            "agent_name": "Test Agent",
            "user_id": "u1",
            "session_id": "s1",
            "_thinking_message_id": None,
        }

        with capture_logs() as logs:
            result = await node(state)

        start_events = [e for e in logs if e.get("event_type") == "skill_execution_start"]
        assert len(start_events) == 1
        ev = start_events[0]
        assert ev["skill_id"] == "sk-001"
        assert ev["skill_name"] == "expense-bot"
        assert ev["category_name"] == "Finance"
        assert ev["skill_type"] == "action"
        assert "system_prompt_name" in ev


# ── Followup Check Escalation Log Tests ──────────────────────────────────

class TestFollowupCheckEscalationLog:
    """Verify followup_check emits escalation_triggered event_type."""

    def test_escalation_triggered_event_type(self):
        """_handle_dissatisfied emits escalation_triggered when attempt_count reaches threshold."""
        from agent_core.graph.nodes.followup_check import FollowupCheckNode, FollowupResolution
        from agent_core.core.prompt_config import PromptConfig
        from langchain_core.messages import HumanMessage, AIMessage

        MAX_DISSATISFACTION_ATTEMPTS = PromptConfig.MAX_DISSATISFACTION_ATTEMPTS
        node = FollowupCheckNode()

        state = {
            "question": "This still doesn't work",
            "messages": [HumanMessage(content="q1"), AIMessage(content="a1"),
                         HumanMessage(content="This still doesn't work")],
            "session_id": "s1",
            "agent_name": "Test Agent",
            "user_id": "u1",
        }
        previous_skill = {"skill_id": "sk-1", "skill_name": "expense-bot", "skill_description": "", "category_name": "Finance"}
        dissat_ctx = {
            "attempt_count": MAX_DISSATISFACTION_ATTEMPTS - 1,
            "original_query": "How do I get expenses?",
            "awaiting_clarification": False,
            "accumulated_refinements": [],
            "excluded_skill_ids": [],
        }

        # emit_metric raises without EMF namespace configured (unrelated infra);
        # this test asserts the structlog escalation event, so stub it out.
        with capture_logs() as logs, \
                patch("agent_core.graph.nodes.followup_check.emit_metric"):
            result = node._handle_dissatisfied(
                state,
                FollowupResolution(relation="negative_feedback", handling="route"),
                dissat_ctx,
                previous_skill,
            )

        assert result["handling"] == "escalate"
        escalation_events = [e for e in logs if e.get("event_type") == "escalation_triggered"]
        assert len(escalation_events) == 1
        assert escalation_events[0]["attempt_count"] == MAX_DISSATISFACTION_ATTEMPTS


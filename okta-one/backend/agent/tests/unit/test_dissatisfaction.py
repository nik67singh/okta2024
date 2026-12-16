"""Tests for dissatisfaction recovery + heuristics in FollowupCheckNode,
FallbackNode, and IntentCheckNode — updated for the two-axis resolver.

Covers:
- FollowupResolution / Turn1Analysis schema shapes
- Dissatisfaction: obvious pre-LLM route, LLM clarify, escalation at MAX, coercion
- FallbackNode escalation mode (handling=="escalate") returns canned message + clears context
- IntentCheckNode routes on resolved_request; reroute fallback to previous skill
- _needs_analysis / _is_obvious_dissatisfaction heuristics (unchanged behavior)

The follow-up node returns the _CLEAR sentinel (truthy) for reset fields, so use
_absent() rather than `not x` when asserting a field is cleared.
"""
import os
os.environ.setdefault("SERVICE_NAME", "test-agent")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("AWS_REGION", "us-west-2")

from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from langchain_core.messages import HumanMessage, AIMessage

from agent_core.graph.state import _CLEAR
from agent_core.core.prompt_config import PromptConfig


def _absent(v) -> bool:
    """A reset/absent field is None, the _CLEAR sentinel, or empty string."""
    return v is None or v is _CLEAR or v == ""


def _mock_llm_factory(resolution_obj):
    """AsyncMock standing in for get_followup_classifier_llm; awaiting it yields
    an llm whose with_structured_output(...).ainvoke(...) returns resolution_obj.

    Mirrors the include_raw=True shape the node now requests from
    with_structured_output — {"raw": <AIMessage>, "parsed": ..., "parsing_error": None}.
    """
    mock_structured = MagicMock()
    mock_structured.ainvoke = AsyncMock(
        return_value={"raw": AIMessage(content=""), "parsed": resolution_obj, "parsing_error": None}
    )
    mock_llm = MagicMock()
    mock_llm.with_structured_output.return_value = mock_structured
    return AsyncMock(return_value=mock_llm)


def _base_state(**overrides) -> dict:
    """Minimal turn-2+ state for FollowupCheckNode tests (prior skill present)."""
    base = {
        "messages": [
            HumanMessage(content="What is the expense limit?"),
            AIMessage(content="The expense limit is $500 for meals."),
            HumanMessage(content="the earlier answer did not cover my situation at all"),
        ],
        # A >5-word, non-frustration-regex question so it goes through the LLM
        # rather than the pre-LLM obvious-dissatisfaction shortcut.
        "question": "the earlier answer did not cover my situation at all",
        "previous_skill": {
            "skill_id": "EXPENSE",
            "skill_name": "Expense & Travel",
            "skill_description": "Handles expense policies and travel reimbursement.",
        },
        "agent_name": "test-agent",
        "dissatisfaction_context": None,
    }
    base.update(overrides)
    return base


# ── Schema tests ──────────────────────────────────────────────────────────

class TestFollowupResolutionSchema:
    """The two-axis resolver schema accepts the expected shapes."""

    def test_route_continuation(self):
        from agent_core.graph.nodes.followup_check import FollowupResolution
        obj = FollowupResolution(
            relation="continuation", handling="route",
            resolved_request="Open a People Ops case about the Connect to Lead programme.",
        )
        assert obj.relation == "continuation"
        assert obj.handling == "route"
        assert obj.resolved_request.startswith("Open a People Ops case")
        assert obj.is_multi_intent is False
        assert obj.sub_questions is None

    def test_direct_conversation_only(self):
        from agent_core.graph.nodes.followup_check import FollowupResolution
        obj = FollowupResolution(relation="conversation_only", handling="direct")
        assert obj.handling == "direct"
        assert obj.resolved_request is None

    def test_negative_feedback_clarify(self):
        from agent_core.graph.nodes.followup_check import FollowupResolution
        obj = FollowupResolution(
            relation="negative_feedback", handling="clarify",
            clarifying_question="What specifically were you hoping to find?",
        )
        assert obj.relation == "negative_feedback"
        assert obj.handling == "clarify"
        assert obj.clarifying_question is not None

    def test_multi_intent_sub_questions(self):
        from agent_core.graph.nodes.followup_check import FollowupResolution
        obj = FollowupResolution(
            relation="new_topic", handling="route",
            is_multi_intent=True,
            sub_questions=["Reset my Okta password", "What is my PTO balance?"],
        )
        assert obj.is_multi_intent is True
        assert len(obj.sub_questions) == 2


class TestTurn1AnalysisSchema:
    """Turn1Analysis is unchanged; verify defaults + populated shapes."""

    def test_default(self):
        from agent_core.graph.nodes.followup_check import Turn1Analysis
        obj = Turn1Analysis()
        assert obj.is_direct is False
        assert obj.is_ambiguous is False
        assert obj.is_multi_intent is False

    def test_multi_intent(self):
        from agent_core.graph.nodes.followup_check import Turn1Analysis
        obj = Turn1Analysis(is_multi_intent=True, sub_questions=["a", "b"])
        assert obj.is_multi_intent is True
        assert obj.sub_questions == ["a", "b"]

    def test_ambiguous(self):
        from agent_core.graph.nodes.followup_check import Turn1Analysis
        obj = Turn1Analysis(is_ambiguous=True, clarifying_question="What do you need help with?")
        assert obj.is_ambiguous is True
        assert obj.clarifying_question


# ── Dissatisfaction flow ──────────────────────────────────────────────────

class TestDissatisfaction:
    """FollowupCheckNode negative_feedback handling → route / clarify / escalate."""

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_negative_feedback_routes_on_resolved_request(
        self, mock_factory, _ctx, _metric, _think,
    ):
        from agent_core.graph.nodes.followup_check import FollowupCheckNode, FollowupResolution
        mock_factory.return_value = _mock_llm_factory(FollowupResolution(
            relation="negative_feedback", handling="route",
            resolved_request="Explain the sick-leave accrual policy.",
        )).return_value
        result = await FollowupCheckNode()(_base_state())
        assert result["relation"] == "negative_feedback"
        assert result["handling"] == "route"
        assert result["resolved_request"] == "Explain the sick-leave accrual policy."
        assert result["dissatisfaction_context"]["attempt_count"] == 1

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_negative_feedback_clarify_sets_pending_hitl(
        self, mock_factory, _ctx, _metric, _think,
    ):
        from agent_core.graph.nodes.followup_check import FollowupCheckNode, FollowupResolution
        mock_factory.return_value = _mock_llm_factory(FollowupResolution(
            relation="negative_feedback", handling="clarify",
            clarifying_question="Which policy did you mean?",
        )).return_value
        result = await FollowupCheckNode()(_base_state())
        assert result["handling"] == "clarify"
        assert result["pending_hitl"]["status"] == "awaiting"
        assert result["pending_hitl"]["kind"] == "clarification"
        assert _absent(result["resolved_request"])

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_escalation_at_max_attempts(
        self, mock_factory, _ctx, _metric, _think,
    ):
        from agent_core.graph.nodes.followup_check import FollowupCheckNode, FollowupResolution
        mock_factory.return_value = _mock_llm_factory(FollowupResolution(
            relation="negative_feedback", handling="route", resolved_request="x",
        )).return_value
        # attempt_count starts at MAX-1; the increment on this turn trips escalation.
        ctx = {"attempt_count": PromptConfig.MAX_DISSATISFACTION_ATTEMPTS - 1,
               "excluded_skill_ids": [], "original_query": "orig", "accumulated_refinements": []}
        result = await FollowupCheckNode()(_base_state(dissatisfaction_context=ctx))
        assert result["handling"] == "escalate"
        assert result["relation"] == "negative_feedback"
        assert result["dissatisfaction_context"]["attempt_count"] == PromptConfig.MAX_DISSATISFACTION_ATTEMPTS

    @pytest.mark.asyncio
    @pytest.mark.parametrize("reply", [
        "My PTO balance is wrong by five days.",           # an answer containing "wrong"
        "The VPN client doesn't work after the update.",   # an answer containing "doesn't work"
        "That's still wrong, you're missing the point",    # a repeated complaint
    ])
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_clarification_reply_is_never_counted_as_a_complaint(
        self, mock_factory, _ctx, _metric, _think, reply,
    ):
        """The reply to our own clarifying question routes and never escalates,
        whatever its wording — even one attempt short of the escalation limit."""
        from agent_core.graph.nodes.followup_check import FollowupCheckNode, FollowupResolution
        mock_factory.return_value = _mock_llm_factory(FollowupResolution(
            relation="negative_feedback", handling="route", resolved_request=f"orig. {reply}",
        )).return_value
        ctx = {"attempt_count": PromptConfig.MAX_DISSATISFACTION_ATTEMPTS - 1,
               "excluded_skill_ids": [], "original_query": "orig", "accumulated_refinements": []}
        state = _base_state(
            question=reply,
            dissatisfaction_context=ctx,
            clarification_context={"question": "What did you want to know?", "reply": reply,
                                   "origin_question": "orig", "attempt_count": 1},
        )
        result = await FollowupCheckNode()(state)
        assert result["handling"] == "route"
        assert result["resolved_request"] == f"orig. {reply}"
        assert result["dissatisfaction_context"]["attempt_count"] == PromptConfig.MAX_DISSATISFACTION_ATTEMPTS - 1
        assert _absent(result["clarification_context"])

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_complaint_after_clarification_reply_still_escalates(
        self, mock_factory, _ctx, _metric, _think,
    ):
        """A complaint on the NEXT turn (no clarification context) counts as usual."""
        from agent_core.graph.nodes.followup_check import FollowupCheckNode, FollowupResolution
        mock_factory.return_value = _mock_llm_factory(FollowupResolution(
            relation="negative_feedback", handling="route", resolved_request="x",
        )).return_value
        ctx = {"attempt_count": PromptConfig.MAX_DISSATISFACTION_ATTEMPTS - 1,
               "excluded_skill_ids": [], "original_query": "orig", "accumulated_refinements": []}
        result = await FollowupCheckNode()(_base_state(dissatisfaction_context=ctx))
        assert result["handling"] == "escalate"

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_no_previous_skill_coerces_to_new_topic_route(
        self, mock_factory, _ctx, _metric, _think,
    ):
        from agent_core.graph.nodes.followup_check import FollowupCheckNode, FollowupResolution
        mock_factory.return_value = _mock_llm_factory(FollowupResolution(
            relation="negative_feedback", handling="route", resolved_request="do the thing",
        )).return_value
        state = _base_state(previous_skill={}, previous_skills=[])
        result = await FollowupCheckNode()(state)
        assert result["relation"] == "new_topic"
        assert result["handling"] == "route"

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_obvious_dissatisfaction_skips_llm(
        self, mock_factory, _ctx, _metric, _think,
    ):
        """A short frustrated message routes via the pre-LLM heuristic → the
        classifier LLM is never awaited, and it re-routes (retry) as negative_feedback."""
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        result = await FollowupCheckNode()(_base_state(question="that's wrong"))
        assert result["relation"] == "negative_feedback"
        assert result["handling"] == "route"
        # LLM factory must not have been awaited on the obvious-dissatisfaction path.
        mock_factory.assert_not_awaited()


# ── Fallback escalation ─────────────────────────────────────────────────────

class TestFallbackEscalation:
    """FallbackNode returns the canned escalation message when handling=='escalate'."""

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.fallback.ensure_request_context")
    async def test_escalate_returns_canned_message(self, _ctx):
        from agent_core.graph.nodes.fallback import FallbackNode
        node = FallbackNode(loader=MagicMock())
        state = {
            "question": "still not working",
            "handling": "escalate",
            "dissatisfaction_context": {"attempt_count": 2},
            "agent_name": "test-agent",
        }
        result = await node(state)
        assert result["final_answer"] == PromptConfig.ESCALATION_MESSAGE
        assert _absent(result["dissatisfaction_context"])


# ── IntentCheck routes on resolved_request ──────────────────────────────────

class TestIntentCheckResolvedRequest:
    """IntentCheckNode uses resolved_request as the routing query when present."""

    def _router(self, route_return):
        router = MagicMock()
        router.route = AsyncMock(return_value=route_return)
        cfg = MagicMock()
        cfg.FAST_PATH_CONFIDENCE = 0.82
        cfg.FAST_PATH_GAP = 0.15
        cfg.TOPIC_FAST_PATH_CONFIDENCE = 0.62
        router._config = cfg
        return router

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.intent_check.push_thinking_step")
    @patch("agent_core.graph.nodes.intent_check.emit_metric")
    @patch("agent_core.graph.nodes.intent_check.ensure_request_context")
    async def test_routes_on_resolved_request(self, _ctx, _metric, _think):
        from agent_core.graph.nodes.intent_check import IntentCheckNode
        skills = [{"skill_id": "S1", "skill_name": "ServiceNow", "skill_description": "cases",
                   "category_name": "People", "skill_type": "action"}]
        registry = MagicMock()
        registry.get_enabled_skills = AsyncMock(return_value=skills)
        router = self._router([
            {"skill_id": "S1", "skill_name": "ServiceNow", "confidence": 0.9,
             "category_name": "People", "source": "topic"},
        ])
        node = IntentCheckNode(registry=registry, router=router)
        state = {
            "question": "yes please",
            "resolved_request": "Open a People Ops case about Connect to Lead.",
            "dissatisfaction_context": None,
        }
        await node(state)
        # The router must have been called with the resolved request, not "yes please".
        assert router.route.call_args[0][0] == "Open a People Ops case about Connect to Lead."

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.intent_check.push_thinking_step")
    @patch("agent_core.graph.nodes.intent_check.emit_metric")
    @patch("agent_core.graph.nodes.intent_check.ensure_request_context")
    async def test_falls_back_to_question_when_no_resolved_request(self, _ctx, _metric, _think):
        from agent_core.graph.nodes.intent_check import IntentCheckNode
        skills = [{"skill_id": "S1", "skill_name": "ServiceNow", "skill_description": "cases",
                   "category_name": "People", "skill_type": "action"}]
        registry = MagicMock()
        registry.get_enabled_skills = AsyncMock(return_value=skills)
        router = self._router([])
        node = IntentCheckNode(registry=registry, router=router)
        state = {"question": "reset my password", "dissatisfaction_context": None}
        await node(state)
        assert router.route.call_args[0][0] == "reset my password"

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.intent_check.push_thinking_step")
    @patch("agent_core.graph.nodes.intent_check.emit_metric")
    @patch("agent_core.graph.nodes.intent_check.ensure_request_context")
    async def test_includes_pinned_skill_ids_in_similarity_search(self, _ctx, _metric, _think):
        from agent_core.graph.nodes.intent_check import IntentCheckNode

        skills = [{"skill_id": "draft-1", "skill_name": "Legal", "skill_description": "contracts",
                   "category_name": "Legal", "skill_type": "action"}]
        registry = MagicMock()
        registry.get_skills_by_ids = AsyncMock(return_value=skills)
        router = self._router([
            {"skill_id": "draft-1", "skill_name": "Legal", "confidence": 0.9,
             "category_name": "Legal", "source": "utterance"},
        ])
        node = IntentCheckNode(registry=registry, router=router)

        await node({
            "question": "Does this contract clause waive our rights?",
            "_pinned_skill_ids": ["draft-1"],
            "dissatisfaction_context": None,
        })

        registry.get_skills_by_ids.assert_awaited_once_with(["draft-1"])
        assert router.route.call_args.kwargs["candidate_skill_ids"] == ["draft-1"]


# ── Heuristic gates (unchanged behavior — preserved verbatim) ───────────────

class TestNeedsAnalysis:
    """Test _needs_analysis heuristic gate for Turn 1 LLM gating."""

    def test_short_simple_query_analysed(self):
        from agent_core.graph.nodes.followup_check import _needs_analysis
        # 4 words — below _MAX_WORDS_VAGUE threshold, too vague to route
        assert _needs_analysis("What's the VPN setup?") is True

    def test_single_word_analysed(self):
        from agent_core.graph.nodes.followup_check import _needs_analysis
        # 1 word — always analyse
        assert _needs_analysis("Help?") is True

    def test_mid_length_single_topic_skipped(self):
        from agent_core.graph.nodes.followup_check import _needs_analysis
        # 12 words, one clause, no "?" — no complexity signal → skip the LLM
        assert _needs_analysis("How do I check my current PTO balance in the Workday portal") is False

    def test_multi_intent_with_also(self):
        from agent_core.graph.nodes.followup_check import _needs_analysis
        assert _needs_analysis("How do I fix my VPN? Also what's the laptop policy?") is True

    def test_multiple_question_marks(self):
        from agent_core.graph.nodes.followup_check import _needs_analysis
        assert _needs_analysis("How do I fix VPN? What's the laptop policy?") is True

    def test_very_long_query(self):
        from agent_core.graph.nodes.followup_check import _needs_analysis
        long_q = "I need help with my VPN connection that keeps dropping and also I want to know about the work from home reimbursement policy for internet"
        assert _needs_analysis(long_q) is True

    def test_short_with_and_below_vague_threshold(self):
        from agent_core.graph.nodes.followup_check import _needs_analysis
        # 3 words — below _MAX_WORDS_VAGUE, always analyse regardless of "and"
        assert _needs_analysis("VPN and wifi") is True

    def test_multi_sentence_above_threshold(self):
        from agent_core.graph.nodes.followup_check import _needs_analysis
        assert _needs_analysis("I need help fixing my VPN connection. My laptop also needs a software update.") is True

    def test_single_topic_with_subparts_not_triggered(self):
        from agent_core.graph.nodes.followup_check import _needs_analysis
        # 10 words, one clause, no "?" — a single topic with sub-parts is skipped
        assert _needs_analysis("Expense reimbursement limit for meals and lodging when travelling domestically") is False


class TestIsObviousDissatisfaction:
    """Test the pre-LLM heuristic that deterministically detects obvious dissatisfaction."""

    def _fn(self, text: str) -> bool:
        from agent_core.graph.nodes.followup_check import _is_obvious_dissatisfaction
        return _is_obvious_dissatisfaction(text)

    # ── Positive matches (short, frustrated, no question) ─────────────────

    def test_thats_wrong(self):
        assert self._fn("That's wrong") is True

    def test_completely_useless(self):
        assert self._fn("Completely useless") is True

    def test_not_helpful(self):
        assert self._fn("Not helpful") is True

    def test_this_is_wrong(self):
        assert self._fn("This is wrong") is True

    def test_thats_not_what_i_asked(self):
        assert self._fn("That's not what I asked") is True

    def test_doesnt_help(self):
        assert self._fn("Doesn't help") is True

    def test_didnt_answer(self):
        assert self._fn("Didn't answer") is True

    def test_totally_unhelpful(self):
        assert self._fn("Totally unhelpful") is True

    # ── Word boundary: exactly 5 words matches, 6+ does not ──────────────

    def test_five_words_matches(self):
        # "That is still completely wrong" = 5 words
        assert self._fn("That is still completely wrong") is True

    def test_six_words_does_not_match(self):
        # 6 words — exceeds the ≤5 word gate
        assert self._fn("That is still completely totally wrong") is False

    # ── Question mark exclusion ───────────────────────────────────────────

    def test_question_mark_excludes(self):
        assert self._fn("That's wrong?") is False

    def test_question_with_frustration_word(self):
        assert self._fn("Not helpful?") is False

    # ── Non-matches (not frustration or too long) ─────────────────────────

    def test_neutral_short(self):
        assert self._fn("I need more help") is False

    def test_new_question(self):
        assert self._fn("Can you try again?") is False

    def test_empty_string(self):
        assert self._fn("") is False

    def test_single_non_frustration_word(self):
        assert self._fn("hello") is False

    def test_long_frustrated_message_excluded(self):
        # Contains frustration but >5 words — should go through LLM
        assert self._fn("That answer was completely wrong and unhelpful to me") is False

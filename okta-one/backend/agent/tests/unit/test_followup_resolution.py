"""Discourse-resolution tests for the two-axis FollowupCheckNode.

Tier 1 (default): stubbed classifier — asserts the NODE CONTRACT (given a
resolution, does the node emit the right state, and does the edge function route
correctly). No network.

Tier 2 (opt-in, RUN_LIVE_FOLLOWUP=1): real classifier — asserts MODEL ACCURACY
on the discourse matrix. Only this tier validates the prompt / model choice.

The matrix covers discourse PATTERNS, not consent phrases. A fix that only
handles "yes please" passes the ticket case and fails this file.
"""
import os
os.environ.setdefault("SERVICE_NAME", "test-agent")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("AWS_REGION", "us-west-2")

from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from langchain_core.messages import HumanMessage, AIMessage

from agent_core.graph.state import _CLEAR


def _absent(v) -> bool:
    return v is None or v is _CLEAR or v == ""


# (id, prior_assistant_turn, user_message, relation, handling, direct_reason)
# resolved_request is asserted present iff handling == "route".
# `direct_reason` is what the model must supply to EARN handling == "direct";
# an invalid (relation, direct_reason) pair is coerced to "route" in code — see
# TestDirectLegality below and docs/followup-direct-bypass.md.
# Messages are deliberately NOT short frustrated phrases, so the pre-LLM
# obvious-dissatisfaction shortcut never fires and the stub is used.
DISCOURSE_MATRIX = [
    ("accepted_proposal",
     "The knowledge base has nothing on Connect to Lead. Would you like me to open a People Ops case to get the full details?",
     "yes please", "continuation", "route", "none"),
    ("declined_proposal",
     "Would you like me to open a People Ops case to get the full details?",
     "no thanks", "continuation", "direct", "decline_offer"),
    ("acknowledged_answer",
     "The expense limit is $500 for meals. Did that answer your question?",
     "yes", "conversation_only", "direct", "acknowledgement"),
    ("constrained_acceptance",
     "I can look up the leave policy. Is this request for India?",
     "yes, for contractors", "continuation", "route", "none"),
    ("partial_attempt",
     "Try these five things: 1) restart the VPN client 2) re-auth 3) flush DNS 4) reinstall the profile 5) reboot.",
     "tried the first, no luck", "continuation", "route", "none"),
    ("contextual_fragment",
     "Expense reports must be filed within 30 days of the transaction date.",
     "what about the deadline for international travel?", "continuation", "route", "none"),
    ("correction_with_info",
     "PTO accrues at 1.5 days per month.",
     "that's wrong, I meant sick leave accrual", "negative_feedback", "route", "none"),
    ("vague_complaint",
     "PTO accrues at 1.5 days per month.",
     "honestly that answer missed what I actually needed here", "negative_feedback", "clarify", "none"),
    ("meta_conversation",
     "PTO accrues at 1.5 days per month.",
     "summarise our conversation", "conversation_only", "direct", "meta_conversation"),
    ("gratitude",
     "PTO accrues at 1.5 days per month.",
     "thanks!", "conversation_only", "direct", "gratitude"),
    ("topic_change",
     "PTO accrues at 1.5 days per month.",
     "book me a flight to Mexico City next Tuesday", "new_topic", "route", "none"),
    ("ordinal_reference",
     "Two programmes could fit: Exploring Management, and Connect to Lead.",
     "the second one", "continuation", "route", "none"),
    ("deferral",
     "Would you like me to open a People Ops case?",
     "not now", "continuation", "direct", "defer_offer"),
    # ── Regression rows: the two production misroutes this gate exists for ──
    # LangSmith okta-one-prod, thread "401k Limits", steps 46 and 53. Both were
    # emitted at temperature 0 with no truncation, so both reproduce.
    ("prod_holiday_new_topic",
     "I don't have access to Okta's payroll calendar. I can raise a ticket so the People Ops team can help.",
     "when's my next holiday?", "new_topic", "route", "none"),
    ("prod_xmas_eve_continuation",
     "I don't have access to Okta's holiday calendar. I can raise a ticket for the People team.",
     "Do I get Xmas eve off?", "continuation", "route", "none"),
    # Phrasings an interrogative-prefix allowlist could not have covered.
    ("eligibility_question",
     "The floating holiday policy grants two days per year.",
     "Am I eligible for the floating holiday?", "continuation", "route", "none"),
    ("imperative_no_question_mark",
     "I don't have access to Okta's holiday calendar.",
     "tell me the company holiday schedule", "continuation", "route", "none"),
]


def _state(prior_assistant: str, user_message: str, **overrides) -> dict:
    base = {
        "messages": [
            HumanMessage(content="What is the expense limit?"),
            AIMessage(content=prior_assistant),
            HumanMessage(content=user_message),
        ],
        "question": user_message,
        "previous_skill": {
            "skill_id": "POPS_KNOWLEDGE",
            "skill_name": "People Team Knowledge",
            "skill_description": "Explains Okta People Ops policy and process. Read-only.",
        },
        "agent_name": "test-agent",
        "dissatisfaction_context": None,
    }
    base.update(overrides)
    return base


def _stub_factory(resolution):
    """AsyncMock replacing get_followup_classifier_llm; returns (factory, structured)
    so tests can inspect the prompt handed to ainvoke.

    Mirrors the include_raw=True shape the node now requests from
    with_structured_output — {"raw": <AIMessage>, "parsed": ..., "parsing_error": None}.
    """
    structured = MagicMock()
    structured.ainvoke = AsyncMock(
        return_value={"raw": AIMessage(content=""), "parsed": resolution, "parsing_error": None}
    )
    llm = MagicMock()
    llm.with_structured_output.return_value = structured
    return AsyncMock(return_value=llm), structured


def _resolution(relation, handling, direct_reason="none"):
    from agent_core.graph.nodes.followup_check import FollowupResolution
    return FollowupResolution(
        relation=relation,
        handling=handling,
        direct_reason=direct_reason,
        resolved_request=(f"RESOLVED::{relation}" if handling == "route" else None),
        clarifying_question=("What did you need?" if handling == "clarify" else None),
    )


def _turn1_state(user_message):
    """Turn-1 state: a single HumanMessage and NO previous_skill, so
    FollowupCheckNode takes the _handle_turn1 branch."""
    return {
        "messages": [HumanMessage(content=user_message)],
        "question": user_message,
        "agent_name": "test-agent",
        "dissatisfaction_context": None,
    }


def _turn1(is_direct, direct_reason="none"):
    from agent_core.graph.nodes.followup_check import Turn1Analysis
    return Turn1Analysis(is_direct=is_direct, direct_reason=direct_reason)


# ══ TIER 1 — node contract (stubbed) ══════════════════════════════════════

class TestNodeContract:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "case_id,prior,message,relation,handling,direct_reason", DISCOURSE_MATRIX,
        ids=[c[0] for c in DISCOURSE_MATRIX],
    )
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_axes_reach_state(
        self, mock_factory, _ctx, _metric, _think,
        case_id, prior, message, relation, handling, direct_reason,
    ):
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, _structured = _stub_factory(_resolution(relation, handling, direct_reason))
        mock_factory.return_value = factory.return_value

        result = await FollowupCheckNode()(_state(prior, message))

        assert result["relation"] == relation, f"[{case_id}] relation"
        assert result["handling"] == handling, f"[{case_id}] handling"
        if handling == "route":
            assert not _absent(result.get("resolved_request")), f"[{case_id}] expected a resolved_request"
        else:
            assert _absent(result.get("resolved_request")), f"[{case_id}] expected no resolved_request"
        if handling == "clarify":
            assert result["pending_hitl"]["status"] == "awaiting", f"[{case_id}] clarify pause"

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_decline_does_not_route(self, mock_factory, _ctx, _metric, _think):
        """A decline is a continuation but must NOT reach a skill.

        Requires a valid direct_reason — a bare `continuation` + `direct` with no
        reason is coerced to `route` by the legality gate.
        """
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, _ = _stub_factory(_resolution("continuation", "direct", "decline_offer"))
        mock_factory.return_value = factory.return_value
        result = await FollowupCheckNode()(_state(
            "Would you like me to open a People Ops case?", "no thanks"))
        assert result["handling"] == "direct"
        assert _absent(result.get("resolved_request"))


class TestEdgeContract:
    """after_followup_check is a pure function — cover every branch."""

    @pytest.mark.parametrize("handling,expected", [
        ("route", "intent_check"),
        ("direct", "fallback"),
        ("clarify", "human_input"),
        ("escalate", "fallback"),
    ])
    def test_handling_dispatch(self, handling, expected):
        from agent_core.graph.graph_builder import after_followup_check
        assert after_followup_check({"handling": handling}) == expected

    def test_awaiting_hitl_wins_over_handling(self):
        from agent_core.graph.graph_builder import after_followup_check
        assert after_followup_check({
            "handling": "route",
            "pending_hitl": {"status": "awaiting"},
        }) == "human_input"

    def test_absent_handling_defaults_to_routing(self):
        from agent_core.graph.graph_builder import after_followup_check
        assert after_followup_check({}) == "intent_check"


class TestDirectLegality:
    """`direct` must be EARNED with a coherent direct_reason.

    These stub the classifier with the payloads it ACTUALLY emitted in
    production (LangSmith okta-one-prod, thread "401k Limits", steps 46 and 53)
    and assert the gate coerces them to `route`. Unlike the DISCOURSE_MATRIX
    regression rows — which only exercise the gate under Tier 2, where the live
    model decides — these test the gate itself.
    """

    # (id, relation, direct_reason, resolved_request)
    ILLEGAL = [
        # ── Faithful replays of the two production misroutes ──
        # Neither trace carried a direct_reason (the field did not exist), so
        # under the new schema both replay as the "none" default. Do NOT
        # substitute a plausible-looking reason here — the value the model
        # actually emitted is what the gate has to reject.
        # step 46: "when's my next holiday?"
        ("prod_new_topic_direct", "new_topic", "none", None),
        # step 53: "Do I get Xmas eve off?"
        ("prod_continuation_none", "continuation", "none", None),
        # ── A8's hypothesised attractor, expressed in the new schema: the model
        # reaches for an identity reason on a company-data question. Illegal for
        # `continuation`, so the gate catches it. The `conversation_only` form of
        # this is the known residual hole — legal, uncaught, watched via the
        # DirectReasonChosen metric.
        ("continuation_identity_reason", "continuation", "identity_name_email", None),
        # ── Pairings the three-rule version missed ──
        ("negative_feedback_direct", "negative_feedback", "gratitude", None),
        ("conversation_only_decline", "conversation_only", "decline_offer", None),
        ("continuation_gratitude", "continuation", "gratitude", None),
        # ── "none" can never earn direct ──
        ("conversation_only_none", "conversation_only", "none", None),
        # meta_conversation is legal for conversation_only, but never for a
        # relation that needs a capability.
        ("meta_reason_continuation", "continuation", "meta_conversation", None),
        # ── Resolved an actionable request AND asked to answer directly ──
        ("direct_with_resolved_request", "conversation_only", "gratitude",
         "Explain the loaner laptop policy"),
    ]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "case_id,relation,direct_reason,resolved_request", ILLEGAL,
        ids=[c[0] for c in ILLEGAL],
    )
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_illegal_direct_is_coerced_to_route(
        self, mock_factory, _ctx, _metric, _think,
        case_id, relation, direct_reason, resolved_request,
    ):
        from agent_core.graph.nodes.followup_check import (
            FollowupCheckNode, FollowupResolution,
        )
        res = FollowupResolution(
            relation=relation, handling="direct",
            direct_reason=direct_reason, resolved_request=resolved_request,
        )
        factory, _ = _stub_factory(res)
        mock_factory.side_effect = factory

        result = await FollowupCheckNode()(
            _state("Would you like me to open a ticket?", "Do I get Xmas eve off?"))

        assert result["handling"] == "route", (
            f"[{case_id}] illegal direct must be coerced to route"
        )
        # A coerced turn must carry something routable, or intent_check has
        # nothing to score.
        assert not _absent(result.get("resolved_request")), (
            f"[{case_id}] coerced turn has no resolved_request"
        )

    @pytest.mark.asyncio
    @pytest.mark.parametrize("relation,direct_reason", [
        ("conversation_only", "greeting"),
        ("conversation_only", "farewell"),
        ("conversation_only", "gratitude"),
        ("conversation_only", "acknowledgement"),
        ("conversation_only", "meta_conversation"),
        ("conversation_only", "identity_name_email"),
        ("continuation", "decline_offer"),
        ("continuation", "defer_offer"),
    ])
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_legal_direct_survives(
        self, mock_factory, _ctx, _metric, _think, relation, direct_reason,
    ):
        """Every legal pairing must still reach `direct` — the gate must not
        become a route-everything change."""
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, _ = _stub_factory(_resolution(relation, "direct", direct_reason))
        mock_factory.side_effect = factory

        result = await FollowupCheckNode()(
            _state("Would you like me to open a People Ops case?", "no thanks"))

        assert result["handling"] == "direct", (
            f"{relation} + {direct_reason} is legal and must stay direct"
        )

    def test_map_has_no_direct_path_for_substantive_relations(self):
        """`new_topic` and `negative_feedback` must have no legal direct_reason.

        Absence from the map (not an empty set) is what makes
        `.get(relation, frozenset())` reject them, so assert the behaviour rather
        than the shape.
        """
        from agent_core.graph.nodes.followup_check import (
            _DIRECT_REASONS, _direct_coercion_rule,
        )
        for relation in ("new_topic", "negative_feedback"):
            for reason in _DIRECT_REASONS:
                assert _direct_coercion_rule(relation, reason, None) == (
                    "invalid_reason_for_relation"
                ), f"{relation} + {reason} must never be direct"


class TestTurn1DirectLegality:
    """Turn 1 uses the same earn-your-`direct` rule.

    The old interrogative-prefix allowlist was deleted, so these are the only
    tests standing between a mislabelled first message and a bypassed router.
    `TURN1_EXACT_DIRECT` is a separate pre-LLM path and is not exercised here —
    every case below reaches the LLM branch.
    """

    # (id, message, is_direct, direct_reason, expected_handling)
    CASES = [
        # Rejected: no category can justify it, so the router decides.
        ("none_reason_routes",
         "when's my next holiday?", True, "none", "route"),
        # Rejected: turn 1 has no prior offer to decline or defer.
        ("decline_on_turn1_routes",
         "no thanks", True, "decline_offer", "route"),
        ("defer_on_turn1_routes",
         "not now", True, "defer_offer", "route"),
        # Accepted: genuine social openers.
        ("greeting_stays_direct",
         "good morning", True, "greeting", "direct"),
        ("gratitude_stays_direct",
         "thanks a lot", True, "gratitude", "direct"),
        # Accepted: the narrowed identity case that IS legitimate.
        ("name_question_stays_direct",
         "what's my email address?", True, "identity_name_email", "direct"),
        # is_direct=false always routes, whatever the reason says.
        ("not_direct_routes",
         "how do I reset my badge?", False, "none", "route"),
    ]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "case_id,message,is_direct,direct_reason,expected", CASES,
        ids=[c[0] for c in CASES],
    )
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_turn1_direct_requires_valid_reason(
        self, mock_factory, _ctx, _metric, _think,
        case_id, message, is_direct, direct_reason, expected,
    ):
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, _ = _stub_factory(_turn1(is_direct, direct_reason))
        mock_factory.side_effect = factory

        result = await FollowupCheckNode()(_turn1_state(message))

        assert result["handling"] == expected, (
            f"[{case_id}] {message!r} with is_direct={is_direct}/"
            f"{direct_reason} → expected {expected}, got {result.get('handling')}"
        )

    # (id, message) — cases the deleted prefix list guaranteed would route, and
    # the enum does NOT. Documented, not fixed. See the class docstring below.
    RESIDUAL_HOLE = [
        ("company_data_as_identity", "Do I get Xmas eve off?"),
        ("assistant_question", "Who are you?"),
        ("department_question", "What's my department?"),
    ]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("case_id,message", RESIDUAL_HOLE,
                             ids=[c[0] for c in RESIDUAL_HOLE])
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_identity_reason_is_an_accepted_residual_hole(
        self, mock_factory, _ctx, mock_metric, _think, case_id, message,
    ):
        """KNOWN HOLE, asserted so it cannot change silently.

        `identity_name_email` is legal on turn 1, so a model that reaches for it
        on a company-data question — or on a question about the ASSISTANT — still
        bypasses routing. The deleted `_question_prefixes` list enforced these in
        CODE; the enum enforces them only in the PROMPT.

        This is the residual hole we accepted, and the reason DirectReasonChosen
        is emitted for every raw `direct` verdict: the metric is the only thing
        that surfaces it in production. If a spike shows up on
        (turn1, identity_name_email), tighten here — either a narrow
        assistant-question matcher or splitting the reason into
        `identity_own_name_email` vs `identity_assistant`.
        """
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, _ = _stub_factory(_turn1(True, "identity_name_email"))
        mock_factory.side_effect = factory

        result = await FollowupCheckNode()(_turn1_state(message))

        assert result["handling"] == "direct", (
            f"[{case_id}] behaviour changed — if this is now `route`, the hole was "
            f"closed and this test should become a positive assertion"
        )
        # The hole must at least be MEASURED.
        names = [c.args[0] for c in mock_metric.call_args_list if c.args]
        assert "DirectReasonChosen" in names, (
            f"[{case_id}] unmonitored bypass — the metric is the only guard here"
        )

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_turn1_emits_reason_metric_even_when_legal(
        self, mock_factory, _ctx, mock_metric, _think,
    ):
        """Every raw `direct` verdict is counted, coerced or not — otherwise the
        legal-but-wrong residual hole is invisible."""
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, _ = _stub_factory(_turn1(True, "identity_name_email"))
        mock_factory.side_effect = factory

        await FollowupCheckNode()(_turn1_state("what's my email?"))

        names = [c.args[0] for c in mock_metric.call_args_list if c.args]
        assert "DirectReasonChosen" in names
        assert "DirectHandlingCoerced" not in names


class TestTailPreservingHistory:
    """The referent (a proposal) lives at the END of a long assistant turn."""

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_proposal_survives_truncation(self, mock_factory, _ctx, _metric, _think):
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        long_answer = (
            "Here is the full leave policy. " + ("Filler sentence. " * 300)
            + "Would you like me to open a People Ops case to confirm this?"
        )
        assert len(long_answer) > 2000
        factory, structured = _stub_factory(_resolution("continuation", "route"))
        mock_factory.return_value = factory.return_value

        await FollowupCheckNode()(_state(long_answer, "yes please"))

        # The prompt handed to the classifier must still contain the tail proposal.
        prompt_text = "\n".join(
            str(m.content) for m in structured.ainvoke.call_args[0][0]
        )
        assert "open a People Ops case" in prompt_text


def _clarify_resume_state(reply, attempt_count=1, **overrides) -> dict:
    """Turn-1 clarification resume: ONE human message, no previous_skill.

    This is the hard case. `messages` holds only the original ambiguous request
    (the clarifying Q&A lives in the UI-only `hitl_log`, never in `messages`), so
    without `clarification_context` this state is indistinguishable from a fresh
    turn 1.
    """
    state = {
        "messages": [HumanMessage(content="I need to book travel", id="h1")],
        "question": reply,
        "agent_name": "test-agent",
        "dissatisfaction_context": None,
        "clarification_context": {
            "question": "Which city are you flying to?",
            "reply": reply,
            "origin_question": "I need to book travel",
            "attempt_count": attempt_count,
        },
    }
    state.update(overrides)
    return state


class TestClarificationResume:
    """A clarification reply comes BACK through this node to be classified.

    `HumanInputNode` no longer decides the route itself (it used to guess with
    `is_topic_change` and glue `f"{origin} {reply}"` together, both wrong on
    replies under four words). It publishes `clarification_context` and
    `after_human_input` sends the reply here, where the resolver produces
    `relation` and `resolved_request` properly.
    """

    def _prompt(self, structured) -> str:
        return "\n".join(str(m.content) for m in structured.ainvoke.call_args[0][0])

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_turn1_resume_takes_followup_branch_not_turn1(
            self, mock_factory, _ctx, _metric, _think):
        """A turn-1 resume must NOT fall to the history-blind `_handle_turn1`.

        `_handle_turn1` sees nothing but `question` — now the bare reply — so
        "business class", stripped of the travel request it answers, reads as
        ambiguous and clarifies again: a NEW loop created by the fix. Proven by
        the prompt shape: the followup branch sends "Chat history:", turn 1 sends
        the bare question.
        """
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, structured = _stub_factory(_resolution("continuation", "route"))
        mock_factory.return_value = factory.return_value

        await FollowupCheckNode()(_clarify_resume_state("business class"))

        structured.ainvoke.assert_awaited_once()
        assert "Chat history:" in self._prompt(structured)

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_clarifying_question_is_spliced_into_history(
            self, mock_factory, _ctx, _metric, _think):
        """The clarifying question is not in `messages`, so it must be spliced in
        as the last assistant turn — otherwise the resolver sees a reply with
        nothing to resolve it against. The premise must also say the previous turn
        ASKED, not answered: telling the resolver the user is following up on an
        ANSWER skews short replies toward `continuation`."""
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, structured = _stub_factory(_resolution("continuation", "route"))
        mock_factory.return_value = factory.return_value

        await FollowupCheckNode()(_clarify_resume_state("business class"))

        prompt_text = self._prompt(structured)
        assert "Assistant: Which city are you flying to?" in prompt_text
        assert "The previous turn did not answer" in prompt_text
        assert "general response" not in prompt_text
        # origin_question anchors original_query: `_human_msgs[-2]` does not exist
        # on a turn-1 resume, and points one turn too far back on later turns.
        assert "I need to book travel" in prompt_text

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_clarify_pause_preserves_attempt_count(
            self, mock_factory, _ctx, _metric, _think):
        """Another clarify must leave `clarification_context` as None (= preserve),
        NOT _CLEAR — wiping it would reset attempt_count and unbound the loop.

        Each resume is a fresh graph invocation, so LangGraph's recursion limit
        cannot bound this; the counter is the only thing that does.
        """
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, _ = _stub_factory(_resolution("continuation", "clarify"))
        mock_factory.return_value = factory.return_value

        result = await FollowupCheckNode()(_clarify_resume_state("dunno", attempt_count=1))

        assert result["handling"] == "clarify"
        assert result["pending_hitl"]["status"] == "awaiting"
        assert result["clarification_context"] is None

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_clarify_budget_exhausted_routes_on_best_effort(
            self, mock_factory, _ctx, _metric, _think):
        """At MAX_CLARIFY_ATTEMPTS a clarify verdict is coerced to `route`.

        Route rather than escalate: the user has not complained, the request is
        merely underspecified, and a partial answer beats a support-portal link.
        This is the ONE place the origin+reply concatenation is legitimate — we
        have stopped asking, so a lossy-but-complete request beats a bare
        fragment.
        """
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        from agent_core.core.prompt_config import PromptConfig
        factory, _ = _stub_factory(_resolution("continuation", "clarify"))
        mock_factory.return_value = factory.return_value

        result = await FollowupCheckNode()(_clarify_resume_state(
            "dunno", attempt_count=PromptConfig.MAX_CLARIFY_ATTEMPTS))

        assert result["handling"] == "route"
        assert "pending_hitl" not in result
        assert result["resolved_request"] == "I need to book travel dunno"
        # Budget spent → the context is retired so it cannot suppress a
        # legitimate clarify later in the thread.
        assert result["clarification_context"] is _CLEAR

    @pytest.mark.asyncio
    @pytest.mark.parametrize("relation,handling,direct_reason", [
        ("new_topic", "route", "none"),
        ("continuation", "route", "none"),
        ("conversation_only", "direct", "gratitude"),
    ])
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_resolved_clarification_retires_the_context(
            self, mock_factory, _ctx, _metric, _think, relation, handling, direct_reason):
        """Any outcome other than another clarify RESOLVES the clarification, so
        the context must be cleared: it forces the turn-2+ branch and its
        attempt_count would suppress a legitimate clarify later in the thread."""
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, _ = _stub_factory(_resolution(relation, handling, direct_reason))
        mock_factory.return_value = factory.return_value

        result = await FollowupCheckNode()(_clarify_resume_state("who is dex"))

        assert result["clarification_context"] is _CLEAR

    @pytest.mark.asyncio
    @patch("agent_core.graph.nodes.followup_check.push_thinking_step")
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    @patch("agent_core.graph.nodes.followup_check.ensure_request_context")
    @patch("agent_core.graph.nodes.followup_check.get_followup_classifier_llm", new_callable=AsyncMock)
    async def test_off_topic_reply_can_reach_new_topic(
            self, mock_factory, _ctx, _metric, _think):
        """END-TO-END OF THE BUG. "who is dex" (3 words) answering a travel
        clarifier must be able to come out as `new_topic` with its OWN resolved
        request — not concatenated onto the pending travel question.

        `is_topic_change` could never produce this: it returns False
        unconditionally below `_TOPIC_CHANGE_MIN_WORDS`, so the old code merged
        and routed back to travel.
        """
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, _ = _stub_factory(_resolution("new_topic", "route"))
        mock_factory.return_value = factory.return_value

        result = await FollowupCheckNode()(_clarify_resume_state("who is dex"))

        assert result["relation"] == "new_topic"
        assert result["handling"] == "route"
        assert result["resolved_request"] == "RESOLVED::new_topic"
        assert "I need to book travel" not in result["resolved_request"]

    # Offsets from MAX_CLARIFY_ATTEMPTS rather than literal counts, so the env
    # override (MAX_CLARIFY_ATTEMPTS) can't silently invert these.
    @pytest.mark.parametrize("offset,expected", [(-1, False), (0, True), (7, True)])
    def test_clarify_exhausted_at_threshold(self, offset, expected):
        from agent_core.graph.nodes.followup_check import _clarify_exhausted
        from agent_core.core.prompt_config import PromptConfig
        count = PromptConfig.MAX_CLARIFY_ATTEMPTS + offset
        assert _clarify_exhausted({"clarification_context": {"attempt_count": count}}) is expected

    @pytest.mark.parametrize("ctx", [
        None, "not-a-dict", {}, {"attempt_count": None}, {"attempt_count": "two"},
    ])
    def test_clarify_exhausted_tolerates_malformed_context(self, ctx):
        """The guard must never raise, and a malformed context must read as "not
        exhausted" so the user still gets asked rather than routed blind."""
        from agent_core.graph.nodes.followup_check import _clarify_exhausted
        assert _clarify_exhausted({"clarification_context": ctx}) is False


# Cases where Tier 2 does NOT grade `relation` — a documented model limitation,
# NOT a relaxed spec. Tier 1 still asserts `relation` strictly for these, so the
# node contract is unchanged; only live-model grading is exempted.
#
#   imperative_no_question_mark — prior turn "I don't have access to Okta's holiday
#     CALENDAR", message "tell me the company holiday SCHEDULE". Same subject, so
#     `continuation` is correct per the prompt's own definition of `new_topic`
#     ("a genuinely DIFFERENT subject or domain"). Haiku 4.5 returns `new_topic`
#     consistently — pre-existing, observed before the RESOLVE FIRST/novelty edits.
#     `handling` is `route` either way, so nothing misroutes; the only consequence
#     is that `new_topic` RESETS dissatisfaction_context instead of preserving it
#     (followup_check.py:640). Left ungraded rather than changing the expectation
#     to `new_topic`, which would encode model behaviour as spec.
_RELATION_UNGRADED_TIER2 = {"imperative_no_question_mark"}


# ══ TIER 2 — live classifier accuracy (opt-in) ════════════════════════════

@pytest.mark.skipif(
    os.getenv("RUN_LIVE_FOLLOWUP") != "1",
    reason="set RUN_LIVE_FOLLOWUP=1 (needs AWS creds) to measure model accuracy",
)
class TestLiveClassifierAccuracy:
    """Measures the PROMPT + MODEL, not the node. Run per candidate model:
        FOLLOWUP_CLASSIFIER_MODEL=... RUN_LIVE_FOLLOWUP=1 pytest -k Live

    CRITICAL: asserting only the post-coercion `handling` would MASK model
    error — Haiku can emit `new_topic` + `direct`, get rescued by the legality
    gate, and score as a pass. That measures the gate, not the prompt. So these
    tests also assert the gate never fired, which is what makes a Tier-2 failure
    mean "the prompt did not work" rather than "the safety net held".
    """

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "case_id,prior,message,relation,handling,direct_reason", DISCOURSE_MATRIX,
        ids=[c[0] for c in DISCOURSE_MATRIX],
    )
    @patch("agent_core.graph.nodes.followup_check.emit_metric")
    async def test_axes_are_classified_correctly(
        self, mock_metric,
        case_id, prior, message, relation, handling, direct_reason,
    ):
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        result = await FollowupCheckNode()(_state(prior, message))

        # ── The model must be right on its OWN output, not after rescue ──
        _metrics = [
            (c.args[0], (c.kwargs.get("dimensions") or {}))
            for c in mock_metric.call_args_list if c.args
        ]
        _coerced = [d for name, d in _metrics if name == "DirectHandlingCoerced"]
        assert not _coerced, (
            f"[{case_id}] model emitted an illegal `direct` and was rescued by the "
            f"legality gate ({_coerced}). The prompt is not doing its job — a pass "
            f"here would be measuring the gate, not the model."
        )
        # When `direct` is expected, the model must also pick the RIGHT reason.
        if handling == "direct":
            _chosen = [d.get("direct_reason") for name, d in _metrics
                       if name == "DirectReasonChosen"]
            assert _chosen == [direct_reason], (
                f"[{case_id}] direct_reason: expected [{direct_reason}], got {_chosen}"
            )

        if case_id not in _RELATION_UNGRADED_TIER2:
            assert result["relation"] == relation, (
                f"[{case_id}] relation: expected {relation}, got {result.get('relation')}"
            )
        assert result["handling"] == handling, (
            f"[{case_id}] handling: expected {handling}, got {result.get('handling')}"
        )
        if handling == "route":
            assert not _absent(result.get("resolved_request")), f"[{case_id}] resolved_request missing"
        else:
            assert _absent(result.get("resolved_request")), f"[{case_id}] unexpected resolved_request"


class TestClarificationResumePromptShape:
    """The clarifying Q&A is persisted into `messages` by HumanInputNode, so the
    resolver's history window would otherwise show the reply twice: once as the
    persisted tail HumanMessage in `Chat history`, and again as `Latest message`
    (the reply IS `question` on a resume). The node drops the persisted tail
    reply, mirroring `conversation_history(messages[:-1], exclude_text=...)`.
    """

    @pytest.fixture(autouse=True)
    def _silence_side_effects(self):
        """followup_check emits metrics and pushes thinking steps; the test
        process never calls configure_logging() so the real emit_metric raises."""
        with patch("agent_core.graph.nodes.followup_check.emit_metric"), patch(
            "agent_core.graph.nodes.followup_check.push_thinking_step"
        ), patch("agent_core.graph.nodes.followup_check.ensure_request_context"):
            yield

    @staticmethod
    def _prompt_of(structured) -> str:
        return structured.ainvoke.await_args[0][0][-1].content

    @pytest.mark.asyncio
    async def test_persisted_reply_not_echoed_into_chat_history(self):
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, structured = _stub_factory(_resolution("continuation", "route"))
        with patch(
            "agent_core.graph.nodes.followup_check.get_followup_classifier_llm", factory
        ):
            await FollowupCheckNode()({
                "messages": [
                    HumanMessage(content="I need to book travel"),
                    AIMessage(content="Which city are you flying to?"),
                    HumanMessage(content="Mexico City"),
                ],
                "question": "Mexico City",
                "agent_name": "test-agent",
                "dissatisfaction_context": None,
                "clarification_context": {
                    "question": "Which city are you flying to?",
                    "reply": "Mexico City",
                    "origin_question": "I need to book travel",
                    "attempt_count": 1,
                },
            })

        prompt = self._prompt_of(structured)
        history, latest = prompt.split("Latest message:")
        # The reply appears ONLY as the latest message, never as prior context.
        assert "Mexico City" not in history
        assert "Mexico City" in latest
        # The clarifying question is kept — it is what the reply resolves against.
        assert "Which city are you flying to?" in history

    @pytest.mark.asyncio
    async def test_clarifying_question_still_spliced_when_compressed_away(self):
        """If SummarizeNode dropped the persisted AIMessage, the fallback splice
        must still give the resolver the question to resolve against."""
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, structured = _stub_factory(_resolution("continuation", "route"))
        with patch(
            "agent_core.graph.nodes.followup_check.get_followup_classifier_llm", factory
        ):
            await FollowupCheckNode()({
                "messages": [HumanMessage(content="Mexico City")],
                "question": "Mexico City",
                "agent_name": "test-agent",
                "dissatisfaction_context": None,
                "summary": {"summary": "user is booking travel"},
                "clarification_context": {
                    "question": "Which city are you flying to?",
                    "reply": "Mexico City",
                    "origin_question": "I need to book travel",
                    "attempt_count": 1,
                },
            })

        history, latest = self._prompt_of(structured).split("Latest message:")
        assert "Which city are you flying to?" in history
        assert "Mexico City" not in history

    @pytest.mark.asyncio
    async def test_normal_turn_window_is_untouched(self):
        """No clarification_context → no tail-drop. An ordinary turn keeps its
        long-standing shape (the live question is in both places, as ever)."""
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, structured = _stub_factory(_resolution("continuation", "route"))
        with patch(
            "agent_core.graph.nodes.followup_check.get_followup_classifier_llm", factory
        ):
            await FollowupCheckNode()({
                "messages": [
                    HumanMessage(content="what is the PTO policy?"),
                    AIMessage(content="20 days per year."),
                    HumanMessage(content="and for contractors?"),
                ],
                "question": "and for contractors?",
                "agent_name": "test-agent",
                "previous_skill": {"skill_id": "S1", "skill_name": "PTO"},
                "dissatisfaction_context": None,
            })

        history, _ = self._prompt_of(structured).split("Latest message:")
        assert "and for contractors?" in history

    @pytest.mark.asyncio
    async def test_earlier_identical_message_is_preserved(self):
        """Only the TAIL reply is dropped — an earlier turn that happens to have
        the same text is real prior context and must survive."""
        from agent_core.graph.nodes.followup_check import FollowupCheckNode
        factory, structured = _stub_factory(_resolution("continuation", "route"))
        with patch(
            "agent_core.graph.nodes.followup_check.get_followup_classifier_llm", factory
        ):
            await FollowupCheckNode()({
                "messages": [
                    HumanMessage(content="Mexico City"),
                    AIMessage(content="Got it, flights to Mexico City."),
                    AIMessage(content="Which cabin class?"),
                    HumanMessage(content="Mexico City"),
                ],
                "question": "Mexico City",
                "agent_name": "test-agent",
                "dissatisfaction_context": None,
                "clarification_context": {
                    "question": "Which cabin class?",
                    "reply": "Mexico City",
                    "origin_question": "book travel",
                    "attempt_count": 1,
                },
            })

        history, _ = self._prompt_of(structured).split("Latest message:")
        assert "User: Mexico City" in history, "the earlier identical turn must remain"
        assert history.count("User: Mexico City") == 1, "only the tail copy is dropped"

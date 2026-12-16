"""
Follow-up Check Node — Conversational request resolver.

Emits two ORTHOGONAL axes plus a faithful request, instead of a single
conflated classification:

  relation — the discourse fact: how the latest message relates to the
             conversation. "conversation_only" absorbs greetings/thanks/meta.
  handling — what the graph should do next: route | direct | clarify | escalate.
             "escalate" is decided in CODE from attempt_count, never by the model.
  resolved_request — a self-contained statement of what the user wants done NOW,
             preserving operation, polarity, referents, and constraints. This is
             NOT a search query. It replaces the old per-turn rewrite field, and is
             consumed by intent_check (routing), retrieval_executor (RAG), the
             reasoner, and load_skill (escalation ticket text).

Dispatch (explicit if/elif state machine):
  1. Turn 2+ (prior skill / prior skills / ≥2 human msgs / summary) → LLM
     FollowupResolution, then _handle_dissatisfied (negative_feedback) or
     _handle_resolution (everything else).
  2. Turn 1 → exact frozenset fast-path + LLM Turn1Analysis, mapped to the
     (relation, handling) axes (turn 1 has no prior turn → relation is
     "new_topic", or "conversation_only" for greetings/identity).

Dissatisfaction recovery:
  - Attempt tracking via dissatisfaction_context.attempt_count.
  - attempt_count >= MAX_DISSATISFACTION_ATTEMPTS → handling="escalate" (code).
  - Otherwise the model's handling ("route" to re-route on the faithful
    resolved_request, or "clarify" to pause and ask).

Pre-routing clarification (RFD outer HITL):
  - handling=="clarify" surfaces clarifying_question via pending_hitl (kind
    "clarification"); the outer human_input node pauses, then routes the reply
    BACK HERE in the same run with ``clarification_context`` set.
  - On that resume the reply is classified like any other message: `relation`
    decides continuation vs. topic change, `resolved_request` states the request.
    Neither is guessed lexically — human_input used to decide both itself, and
    got replies under four words wrong every time.
  - MAX_CLARIFY_ATTEMPTS answered pauses per turn, then route on best effort
    rather than ask again.

Injected: nothing — uses get_followup_classifier_llm() factory.
"""
import random
import re
from observability import get_logger, ensure_request_context, emit_metric
import time
from typing import Literal, Optional

from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langgraph.runtime import Runtime
from pydantic import BaseModel, Field

from agent_core.graph.state import AgentState, UserContext, _CLEAR
from agent_core.core.llm import get_followup_classifier_llm
from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.core.prompt_config import PromptConfig
from agent_core.services.status import push_thinking_step, get_all_thinking_steps, team_label
from agent_core.services.tools.ask_user import build_ask_user_form
from agent_core.utils.text import normalize_content, without_disclaimer_block

logger = get_logger(__name__)


# Fallback shown when the LLM flags ambiguity / requests clarification but omits
# the question text. Keeps the pause well-formed without a separate LLM call.
_AMBIGUITY_FALLBACK_QUESTION = "Could you tell me a bit more about what you need help with?"

# Assistant-turn truncation budget for the history window handed to the
# classifier. Tail-preserving (see _truncate_turn).
_HISTORY_TURN_MAX = 2000


# Randomized variants for pure-filler followup_check labels.
_CLARIFY_VARIANTS = [
    "Let me ask a quick question so I can point you to the right place.",
    "Let me ask a quick question so I can get this right for you.",
    "Quick clarification will help me route this correctly...",
    "One quick question before I dig in...",
    "I need a bit more info before I can help — asking now.",
    "Let me ask something quick to make sure I answer the right thing.",
    "Pausing to ask a clarifying question...",
    "One moment — let me confirm what you're after.",
    "Need to check one thing with you before I proceed.",
    "Asking a quick clarifier so I don't guess wrong.",
]

_NEW_TOPIC_VARIANTS = [
    "Seems like this is a new topic, let me think...",
    "New topic — thinking about how to handle this...",
    "Looks like a fresh question — planning my approach...",
    "Switching gears to a new topic...",
    "Different topic — evaluating what to do...",
    "This is a new direction — figuring out the best path...",
    "New question at hand — considering options...",
    "Changing topics — thinking through this one...",
    "A fresh query — sorting out where to look...",
    "Different subject — planning the response...",
]

_ESCALATE_VARIANTS = [
    "Seems I'm unable to handle this query, I should escalate this to human support",
    "This one's beyond me — flagging for human support...",
    "I'm not equipped to handle this — routing to a human agent...",
    "Escalating this to human support — outside my capabilities.",
    "Handing this off to human support...",
    "Better to loop in a human on this one...",
    "This needs a human touch — escalating.",
    "Passing this along to human support for a proper answer.",
    "Marking this for human follow-up.",
    "Not something I can solve — asking a person to help.",
]

# The user pushed back on the last answer, so we go around again. Team-framed to
# match the reasoner's "Checking with {team}…" open; naming the skill instead
# would tell the user about an internal slug they never asked about.
_RECHECK_TEAM_VARIANTS = [
    "Going back to {team} on this…",
    "Checking with {team} again…",
    "Taking another run at this with {team}…",
]

_RECHECK_UNTEAMED_VARIANTS = [
    "Taking another look at this…",
    "Checking on this again…",
    "Having another go at this…",
]


def _recheck_step(team: str) -> str:
    """Pick the re-route thinking step, team-framed when a team is known."""
    if team:
        return random.choice(_RECHECK_TEAM_VARIANTS).format(team=team)
    return random.choice(_RECHECK_UNTEAMED_VARIANTS)


def _clarification_pending(question_text: str, origin_question: str) -> dict:
    """Build a pending_hitl `clarification` payload for the outer human_input pause.

    Includes a structured ``form`` so the wire payload is identical to an
    in-skill ``ask_user`` pause — clarification is conceptually the same
    (ask the user one text question) and clients render both the same way.

    Also snapshots the current run's thinking trail into ``thinking_steps`` so
    the pre-pause reasoning survives the run boundary at ``interrupt()`` and
    can be attached to the ``hitl_log`` AI entry when the pause resolves — the
    module-level accumulator in ``status.py`` is keyed by ``run_id``, which
    changes on resume, so we must persist it into checkpointed state here.
    """
    text = (question_text or "").strip() or _AMBIGUITY_FALLBACK_QUESTION
    return {
        "kind": "clarification",
        "question": text,
        "origin_question": origin_question,
        # Clarification uses a distinct CTA — ``Complete`` (secondary) instead
        # of the in-skill ask_user ``Submit`` (primary) — so the pre-routing
        # pause reads differently from a tool-bound answer form.
        "form": build_ask_user_form(
            questions=[text],
            submit_label="Complete",
            submit_variant="secondary",
        ),
        "status": "awaiting",
        "thinking_steps": get_all_thinking_steps(),
    }


def _needs_analysis(question: str) -> bool:
    """Heuristic gate: return True if the question warrants an LLM call.

    Very short (≤9 words) and very long (≥20 words) queries always go to
    the LLM. Mid-length queries trigger analysis if they contain multiple
    question marks or multiple meaningful sentences.
    """
    words = question.split()
    word_count = len(words)

    if word_count <= 9:
        return True

    if word_count >= 20:
        return True

    if question.count("?") >= 2:
        return True

    sentences = [s.strip() for s in re.split(r"[.!?]+", question) if s.strip()]
    meaningful = [s for s in sentences if len(s.split()) >= 3]
    if len(meaningful) >= 2:
        return True

    return False


def _truncate_turn(content: str) -> str:
    """Truncate a long assistant turn while PRESERVING the tail.

    Proposals, offers, and clarifying questions live at the END of assistant
    turns (the POPS skill prompt mandates a closing follow-up line). A pure
    head truncation would drop exactly the referent a follow-up like
    "yes please" resolves against — so keep head + tail.
    """
    if not isinstance(content, str) or len(content) <= _HISTORY_TURN_MAX:
        return content
    head = _HISTORY_TURN_MAX // 2
    tail = _HISTORY_TURN_MAX - head
    return content[:head] + " … " + content[-tail:]


# ── Dissatisfaction heuristic ──────────────────────────────────────────────
# Regex patterns for messages that are unambiguously dissatisfied, regardless
# of LLM classification.  These are short expressions of frustration that add
# no new information (if they contained a new question, the LLM would route
# correctly).  Matching here avoids an LLM round-trip AND removes the
# non-determinism that causes the same message to sometimes classify as
# "followup".
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)


def _is_url_input(question: str) -> bool:
    """Return True when the message is exactly a URL (no surrounding text)."""
    return bool(_URL_RE.fullmatch(question.strip()))


_DIRECT_REASONS = (
    "greeting",
    "farewell",
    "gratitude",
    "acknowledgement",
    "meta_conversation",
    "identity_name_email",
    "decline_offer",
    "defer_offer",
    "none",
)

# ── Legality map for `direct` ───────────────────────────────────────────────
# `direct` bypasses skill routing, retrieval, and every skill, so it has to be
# EARNED: the model must name a conversational category that actually fits, and
# that category must be coherent with the discourse relation it also reported.
# Anything else is coerced to "route" and the router decides on evidence.
#
# Deliberately NOT keyword-based. The prompt does the semantic work; this map
# only rejects self-contradictory output. An interrogative-prefix allowlist can
# only ever cover phrasings someone already watched fail — "do i" was in the old
# turn-1 list, "when's my" was not, and both misclassified in production.
# See docs/followup-direct-bypass.md.
_VALID_DIRECT: dict[str, frozenset[str]] = {
    "conversation_only": frozenset({
        "greeting", "farewell", "gratitude",
        "acknowledgement", "meta_conversation", "identity_name_email",
    }),
    "continuation": frozenset({"decline_offer", "defer_offer"}),
    # "new_topic" and "negative_feedback" are absent ON PURPOSE. A genuinely
    # different subject and an expression of dissatisfaction both always need a
    # capability, so no direct_reason can justify skipping routing. Absence here
    # means _VALID_DIRECT.get(relation, frozenset()) rejects them outright.
}

# Turn 1 has no prior assistant turn, so there is no offer to decline or defer.
_VALID_DIRECT_TURN1: frozenset[str] = _VALID_DIRECT["conversation_only"]


def _direct_coercion_rule(
    relation: str,
    direct_reason: Optional[str],
    resolved_request: Optional[str],
) -> Optional[str]:
    """Return the name of the rule forbidding `direct`, or None if it stands.

    Two independent causes, named separately so the metric can tell them apart:

    • ``invalid_reason_for_relation`` — the (relation, direct_reason) pair is not
      in ``_VALID_DIRECT``. Covers "none", an unrecognised reason, `new_topic`,
      `negative_feedback`, and cross-relation mismatches such as
      `continuation` + `gratitude` or `conversation_only` + `decline_offer`.
    • ``resolved_request_present`` — the model resolved an actionable request AND
      asked to answer directly. The request is the stronger signal; routing it
      loses nothing, while honouring `direct` would discard it.
    """
    if direct_reason not in _VALID_DIRECT.get(relation, frozenset()):
        return "invalid_reason_for_relation"
    if resolved_request and resolved_request.strip():
        return "resolved_request_present"
    return None


_DISSATISFACTION_RE = re.compile(
    r"""
    (?:
        (?:that(?:'s|s|\s+is)\s+)?
        (?:completely\s+|totally\s+|absolutely\s+|still\s+)?
        (?:wrong|unhelpful|useless|terrible|awful|horrible|garbage|rubbish|nonsense)
        |
        (?:not\s+(?:helpful|useful|what\s+i\s+(?:asked|need|want)))
        |
        (?:doesn(?:'t|t)\s+(?:help|answer|work))
        |
        (?:didn(?:'t|t)\s+(?:help|answer|work))
        |
        (?:you(?:'re|re|\s+are)\s+(?:completely\s+)?missing\s+the\s+point)
        |
        (?:this\s+is\s+(?:completely\s+|totally\s+)?(?:useless|unhelpful|wrong))
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)


def _is_obvious_dissatisfaction(question: str) -> bool:
    """Return True if the message is unambiguously expressing dissatisfaction.

    Only matches short messages (≤5 words) that express frustration without
    asking a new question — longer messages with actual new queries should
    still go through the LLM for proper classification.
    """
    words = question.split()
    if len(words) > 5:
        return False
    # If the message ends with a question mark it might be a new question
    if question.strip().endswith("?"):
        return False
    return bool(_DISSATISFACTION_RE.search(question))


# ── Pydantic schemas for structured LLM output ────────────────────────────

class Turn1Analysis(BaseModel):
    """LLM output for Turn 1 classification (mapped to relation/handling by the node)."""
    is_direct: bool = Field(
        default=False,
        description="True for greetings, farewells, thanks, chitchat, or a question about the user's own NAME or EMAIL. Anything else about the user (holidays, time off, payday, balances, manager, title, location, department, compensation) is live company data — set false. Mutually exclusive with is_multi_intent.",
    )
    direct_reason: Literal[_DIRECT_REASONS] = Field(  # type: ignore[valid-type]
        default="none",
        description=(
            "WHY no workplace capability is needed. Required when is_direct=true; "
            "'none' otherwise. is_direct=true with 'none' is rejected in code and "
            "the message is routed anyway, so pick the category that genuinely "
            "fits or set is_direct=false. 'decline_offer'/'defer_offer' are "
            "impossible on turn 1 — there is no prior offer."
        ),
    )
    is_ambiguous: bool = Field(
        default=False,
        # This description is LOAD-BEARING, and it is the whole fix for the
        # `who is dex` clarify loop. It previously read "...names no identifiable
        # workplace topic and CANNOT BE ROUTED", which made ambiguity a property of
        # the classifier's own knowledge — true for any unfamiliar token — and
        # directly contradicted §3 of turn1_analysis.txt. Field descriptions are
        # compiled into the tool schema and sit adjacent to the value being
        # generated, so the schema won that contradiction and Haiku 4.5 emitted the
        # exact clarifying question the prompt forbids. Keep this in step with §3.
        description=(
            "True ONLY when the message names NOTHING to act on. This is a property "
            "of the MESSAGE, never of your own knowledge: unfamiliar names, "
            "codenames, products, tools and people ARE subjects, so 'who is X' and "
            "'what is X' route and are NOT ambiguous. Mutually exclusive with "
            "is_direct and is_multi_intent."
        ),
    )
    clarifying_question: Optional[str] = Field(
        default=None,
        description="A short, natural question asking what the user needs. Required when is_ambiguous=true.",
    )
    is_multi_intent: bool = Field(
        default=False,
        description="True if the question contains 2+ genuinely different workplace domains",
    )
    sub_questions: Optional[list[str]] = Field(
        default=None,
        description="Self-contained sub-questions (max 3), one per distinct domain. Required when is_multi_intent=true.",
    )


class FollowupResolution(BaseModel):
    """Two orthogonal axes + a faithful request. The classifier returns exactly
    this on turn 2+."""
    relation: Literal["continuation", "new_topic", "conversation_only", "negative_feedback"] = Field(
        description=(
            "How the latest message relates to the conversation. "
            "'continuation' = refines/drills into the same topic (incl. short "
            "contextual references and bare retries). 'new_topic' = a different "
            "subject/domain. 'conversation_only' = greetings, thanks, chitchat, "
            "the user's own NAME or EMAIL only, or meta-conversation "
            "(summaries/recaps) — no skill needed. Anything else about the user "
            "(holidays, time off, payday, balances, manager, job title, location, "
            "department, compensation) is live company data and is NOT "
            "conversation_only. 'negative_feedback' = the user is dissatisfied "
            "with the prior answer."
        )
    )
    handling: Literal["route", "direct", "clarify", "escalate"] = Field(
        description=(
            "What the system should do NOW. 'route' = send the resolved_request "
            "to skill routing. 'direct' = answer immediately with no skill — "
            "REQUIRES a matching direct_reason. 'clarify' = ask one clarifying "
            "question. NEVER return 'escalate' — escalation is decided in code "
            "from attempt_count."
        )
    )
    direct_reason: Literal[_DIRECT_REASONS] = Field(  # type: ignore[valid-type]
        default="none",
        description=(
            "WHY no capability is needed. Required when handling=='direct'; "
            "'none' otherwise. Must be coherent with `relation`: only "
            "'decline_offer'/'defer_offer' are valid for 'continuation', and the "
            "conversational reasons are valid for 'conversation_only'. 'new_topic' "
            "and 'negative_feedback' can NEVER be direct. An invalid pairing, or "
            "'none', is coerced to handling='route' in code — so pick the reason "
            "that genuinely fits, or choose 'route' yourself."
        ),
    )
    resolved_request: Optional[str] = Field(
        default=None,
        description=(
            "A complete, self-contained statement of what the user wants done NOW, "
            "resolved against the prior assistant turn. Preserve the OPERATION "
            "(e.g. open a case vs. explain a policy), POLARITY (accept vs. decline), "
            "REFERENTS (replace 'it'/'the second one' with the antecedent), and "
            "CONSTRAINTS (e.g. 'for contractors', 'in India'). This is NOT a search "
            "query and NOT a topic summary. Required when handling=='route'; null when handling=='direct'."
        ),
    )
    is_multi_intent: bool = Field(
        default=False,
        description="True if the message contains 2+ genuinely different topics/domains.",
    )
    sub_questions: Optional[list[str]] = Field(
        default=None,
        description="Self-contained sub-questions (max 3) when is_multi_intent=true.",
    )
    clarifying_question: Optional[str] = Field(
        default=None,
        description="A short, natural question to ask the user. Required when handling=='clarify'.",
    )


def _clarify_exhausted(state: AgentState) -> bool:
    """True when this turn has already spent its clarification budget.

    Counted by human_input on each ANSWERED pause, so this only trips after the
    user really did reply and the resolver still wants to ask. Bounds the
    clarify→reply→clarify loop: every resume is a separate graph invocation, so
    LangGraph's recursion limit cannot bound it for us.
    """
    ctx = state.get("clarification_context")
    if not isinstance(ctx, dict):
        return False
    try:
        attempts = int(ctx.get("attempt_count") or 0)
    except (TypeError, ValueError):
        return False
    return attempts >= PromptConfig.MAX_CLARIFY_ATTEMPTS


def _empty_dissatisfaction_context() -> dict:
    """Return a fresh dissatisfaction context."""
    return {
        "attempt_count": 0,
        "excluded_skill_ids": [],
        "original_query": "",
        "accumulated_refinements": [],
    }


class FollowupCheckNode:
    """
    Graph node inserted between setup and intent_check.

    Dispatch is an explicit if/elif state machine — each branch owns exactly
    one conversational state. No heuristic overrides on the semantic decision;
    classification is always either an exact frozenset match (high-precision
    shortcuts) or a Nova Micro LLM call (context-aware resolution).
    """

    def __init__(self):
        pass

    async def __call__(self, state: AgentState, runtime: Optional[Runtime[UserContext]] = None) -> dict:
        logger.debug("FollowupCheckNode started")
        ensure_request_context(state)
        question = state.get("question", "")
        # No user identity is resolved here: neither classifier consumes it, and
        # injecting it biases classification. See the notes at the two
        # invoke_messages sites below.

        previous_skill = state.get("previous_skill") or {}
        dissat_ctx = state.get("dissatisfaction_context") or _empty_dissatisfaction_context()

        # ── Branch 1: Turn 2+ (prior skill OR any existing conversation history) ──
        # len(_human_msgs) >= 2 covers normal multi-turn threads. state["summary"] is
        # checked separately because SummarizeNode (which runs before this node) may
        # compress messages to fewer than 2 items while the prior context lives in the
        # summary — message count alone would miss those threads and fall through to
        # the history-blind _handle_turn1 path.
        _human_msgs = [
            m for m in (state.get("messages") or [])
            if isinstance(m, HumanMessage)
        ]
        # A clarification resume ALWAYS takes the turn-2+ branch, even when the
        # original question was turn 1 and `messages` still holds a single human
        # turn. The clarifying exchange IS prior context, and only this branch can
        # use it: _handle_turn1 sees nothing but `question` (now the bare reply),
        # so "business class" — stripped of the travel question it answers — would
        # read as ambiguous and clarify again.
        clarification_ctx = state.get("clarification_context")
        if not isinstance(clarification_ctx, dict):
            clarification_ctx = None
        if (
            clarification_ctx
            or previous_skill.get("skill_id")
            or state.get("previous_skills")
            or len(_human_msgs) >= 2
            or bool(state.get("summary"))
        ):
            return await self._handle_followup_turn(
                state, question, previous_skill, dissat_ctx, clarification_ctx)

        # ── Branch 2: Turn 1 ──────────────────────────────────────────────
        return await self._handle_turn1(state, question)

    async def _handle_turn1(self, state: AgentState, question: str) -> dict:
        """Turn 1 — exact frozenset fast-path, then LLM Turn1Analysis, mapped to
        the (relation, handling) axes. Turn 1 has no prior turn, so relation is
        'new_topic' (or 'conversation_only' for greetings/identity)."""
        base_return = {
            "relation": "new_topic",
            "handling": "route",
            "resolved_request": _CLEAR,
            "sub_questions": _CLEAR,
        }

        # Exact frozenset: highest-precision greetings/thanks — no LLM
        if question.strip().lower() in PromptConfig.TURN1_EXACT_DIRECT:
            logger.debug("Turn 1 — exact direct match, skipping LLM")
            return {**base_return, "relation": "conversation_only", "handling": "direct"}

        # Heuristic gate: simple queries don't need multi-intent analysis → route
        if not _needs_analysis(question):
            logger.debug("Turn 1 — heuristic gate: simple query, skipping analysis")
            return base_return

        llm = await get_followup_classifier_llm()
        # include_raw=True so usage_metadata (token counts) survives on the
        # raw AIMessage — with_structured_output()'s default parsed-only
        # return discards it, which is why this node never logged tokens.
        structured_llm = llm.with_structured_output(Turn1Analysis, include_raw=True)

        # NO user-identity injection here — deliberate. This is a CLASSIFIER, and
        # the identity block is appended after the prompt's closing instruction
        # ("Respond ONLY with the structured output"), so it lands in the recency
        # slot immediately before the question. Its opening line is "Use it to know
        # WHO the user is" and it lists a manager's name, which biases categorical
        # decisions toward a person/directory reading: "who is dex" measurably
        # flipped is_ambiguous to true, producing "Are you asking about a person, a
        # system, or a tool?" and a clarify loop. Reproduced by pasting the block
        # into the playground; removing it made the same evals deterministic.
        #
        # Nothing here consumes identity: Turn1Analysis has no resolved_request
        # field, and turn1_analysis.txt has no {user_info} placeholder. Answering
        # nodes (fallback, model_node, reasoner, retrieval_executor) inject it
        # themselves, where recency-position identity helps rather than harms.
        invoke_messages = [
            SystemMessage(content=PromptConfig.TURN1_ANALYSIS_SYSTEM_PROMPT),
            HumanMessage(content=question),
        ]
        try:
            _llm_start = time.time()
            raw_result = await structured_llm.ainvoke(invoke_messages)
            result: Optional[Turn1Analysis] = raw_result["parsed"]
            if result is None:
                raise raw_result["parsing_error"] or ValueError("Turn1Analysis parsing failed")
            _llm_latency_ms = round((time.time() - _llm_start) * 1000)
            usage = getattr(raw_result["raw"], "usage_metadata", None) or {}
            logger.info("Turn 1 analysis LLM invocation",
                        event_type="llm_invocation",
                        node_name="followup_check_turn1",
                        phase="core_agent",
                        latency_ms=_llm_latency_ms,
                        input_tokens=usage.get("input_tokens") or usage.get("prompt_tokens"),
                        output_tokens=usage.get("output_tokens") or usage.get("completion_tokens"),
                        total_tokens=usage.get("total_tokens"),
                        is_direct=result.is_direct,
                        is_multi_intent=result.is_multi_intent)
            emit_metric("LLMInvocationLatency", _llm_latency_ms, unit="Milliseconds",
                        dimensions={"model_id": PromptConfig.FOLLOWUP_CLASSIFIER_MODEL,
                                    "node_name": "followup_check_turn1"})
        except Exception as e:
            _llm_latency_ms = round((time.time() - _llm_start) * 1000)
            logger.exception("Turn 1 analysis LLM invocation failed",
                         event_type="llm_invocation",
                         node_name="followup_check_turn1",
                         phase="core_agent",
                         latency_ms=_llm_latency_ms,
                         **error_log_fields(e, default_code=ErrorCode.LLM_INVOCATION_FAILED),
            )
            emit_metric("LLMInvocationError", 1, unit="Count", dimensions={"node_name": "followup_check_turn1"})
            return base_return

        if result.is_direct:
            # `direct` must be EARNED here too: the model has to name a
            # conversational category that fits. This replaces an
            # interrogative-prefix allowlist which could only cover phrasings
            # already observed failing — "do i" was in that list, "when's my" was
            # not, and both misclassified in production. Questions about the
            # ASSISTANT ("who are you", "what can you do") match no category
            # either, so they keep routing to the meta skill as before.
            # Same denominator as turn 2+: emitted for every raw `direct` verdict,
            # so a legal-but-wrong identity_name_email is visible even though it
            # produces no coercion event.
            emit_metric("DirectReasonChosen", 1, unit="Count", dimensions={
                "relation": "turn1",
                "direct_reason": result.direct_reason or "unset",
            })
            if result.direct_reason not in _VALID_DIRECT_TURN1:
                logger.info(
                    "Turn 1 — is_direct rejected, no valid direct_reason",
                    question=question,
                    direct_reason_raw=result.direct_reason,
                )
                emit_metric("DirectHandlingCoerced", 1, unit="Count", dimensions={
                    "relation": "turn1",
                    "direct_reason": result.direct_reason or "unset",
                    "coercion_rule": "invalid_reason_for_relation",
                })
                return base_return
            logger.info("Turn 1 — direct answer detected by LLM",
                        direct_reason=result.direct_reason)
            return {**base_return, "relation": "conversation_only", "handling": "direct"}

        # ── Ambiguous → pause and ask one clarifying question (outer HITL) ──
        # Guard: if the classifier ALSO emitted multi-intent, defer to the split
        # below — never pause a multi-task request for "which one?".
        _is_multi_intent = bool(
            result.is_multi_intent and result.sub_questions and len(result.sub_questions) > 1
        )
        if result.is_ambiguous and not _is_multi_intent:
            logger.info("Turn 1 — ambiguous query, pausing for clarification")
            push_thinking_step(
                "followup_check",
                random.choice(_CLARIFY_VARIANTS),
            )
            return {
                **base_return,
                "handling": "clarify",
                "pending_hitl": _clarification_pending(result.clarifying_question, question),
            }
        if result.is_ambiguous:
            logger.info(
                "Turn 1 — is_ambiguous but classifier emitted multi-intent; skipping clarify, routing onward"
            )

        if _is_multi_intent:
            logger.info(f"Turn 1 — multi-intent detected, {len(result.sub_questions)} sub-questions")
            return {
                **base_return,
                "sub_questions": result.sub_questions,
            }

        logger.debug("Turn 1 — analysis found no multi-intent")
        return base_return

    async def _handle_followup_turn(
            self, state: AgentState, question: str,
            previous_skill: dict, dissat_ctx: dict,
            clarification_ctx: Optional[dict] = None) -> dict:
        """Turn 2+ — call the resolver, then route by relation/handling.

        ``clarification_ctx`` is set when ``question`` is the user's reply to a
        clarifying question we asked (a HITL resume). It supplies the exchange
        that `messages` does not carry, since clarification stays UI-only in
        `hitl_log`.
        """
        messages = state.get("messages", [])
        previous_skills = state.get("previous_skills") or []

        # When previous_skill is empty (multi-skill turn cleared it) but
        # previous_skills is populated, use the list for classification context.
        if not previous_skill.get("skill_id") and previous_skills:
            previous_skill_name = ", ".join(
                s.get("skill_name", "unknown") for s in previous_skills)
            previous_skill_description = "; ".join(
                f"{s.get('skill_name', 'unknown')}: {s.get('skill_description', 'no description')}"
                for s in previous_skills
            )
        elif previous_skill.get("skill_id"):
            previous_skill_name = previous_skill.get("skill_name", "unknown")
            previous_skill_description = previous_skill.get(
                "skill_description", "no description available")
        elif clarification_ctx:
            # Clarification resume with no prior skill (the ambiguity was caught
            # before routing). The "general response" premise below would be a
            # lie here — we did not answer, we asked — and telling the resolver
            # the user is following up on an ANSWER skews it toward
            # "continuation" for replies that are actually a change of subject.
            previous_skill_name = "clarifying question"
            previous_skill_description = (
                "The previous turn did not answer. The assistant asked the user a "
                "clarifying question (shown as the last Assistant line in the chat "
                "history) because the request was ambiguous. Classify whether the "
                "latest message ANSWERS that clarifying question (continuation — "
                "resolve it into a complete request by combining it with the "
                "question being clarified) or ABANDONS it in favour of an "
                "unrelated new request (new_topic — resolve the new request on "
                "its own and ignore the clarifying question)."
            )
        else:
            # Prior turn went to fallback (no skill matched). Use a neutral description
            # so the classifier can still use conversation history to decide whether
            # this is a follow-up or a new unrelated topic.
            previous_skill_name = "general response"
            previous_skill_description = (
                "The previous turn returned a general answer without routing to a "
                "specific skill. Classify whether the user is following up on that "
                "response or asking an unrelated new question."
            )

        # Dynamic history window: pre-compression gives more context;
        # post-compression relies on summary (injected downstream) + recent window.
        if state.get("summary"):
            recent_messages = messages[-8:]
        else:
            recent_messages = messages[-12:]
        # On a clarification resume HumanInputNode has persisted the Q&A into
        # `messages`, so the tail is [..., AI(clarifying question), Human(reply)]
        # and `question` IS that reply. Drop the trailing reply from the window:
        # it is already sent separately as "Latest message", and showing it in
        # `chat_history` too makes the resolver read its own current input as
        # prior context. Before the Q&A was persisted this path never had the
        # reply in `chat_history` at all, so dropping it restores the prompt shape
        # the resolver was tuned against. The clarifying QUESTION is deliberately
        # kept — it is the last assistant turn the reply resolves against, which
        # is exactly what the fallback splice below used to add by hand.
        #
        # Mirrors `conversation_history(messages[:-1], exclude_text=...)`, the
        # same guard model_node and retrieval_executor use for their replays.
        if clarification_ctx:
            _reply = (clarification_ctx.get("reply") or "").strip()
            while (
                recent_messages
                and isinstance(recent_messages[-1], HumanMessage)
                and normalize_content(recent_messages[-1].content).strip() == _reply
            ):
                recent_messages = recent_messages[:-1]

        history_lines = []
        for msg in recent_messages:
            if isinstance(msg, HumanMessage):
                history_lines.append(f"User: {msg.content}")
            elif isinstance(msg, AIMessage):
                # Tail-preserving truncation: proposals/offers/clarifying questions
                # live at the END of assistant turns and are the referent a bare
                # follow-up ("yes please") resolves against.
                history_lines.append(f"Assistant: {_truncate_turn(without_disclaimer_block(msg))}")
        # Splice the clarifying question in as the last assistant turn, but ONLY if
        # the window above did not already carry it. It normally does now (the
        # persisted AIMessage survives the tail-drop above), so this is the
        # fallback for when SummarizeNode compressed it out of the window, or for
        # checkpoints written before the Q&A was persisted. Only the QUESTION is
        # added: the reply is `question`, already the "Latest message".
        if clarification_ctx:
            _clarifying_q = (clarification_ctx.get("question") or "").strip()
            if _clarifying_q and not any(
                _clarifying_q in line for line in history_lines
            ):
                history_lines.append(f"Assistant: {_truncate_turn(_clarifying_q)}")
        chat_history = "\n".join(history_lines)

        # No stored original_query yet (first dissatisfaction in the thread): fall back
        # to the PREVIOUS user turn, not the current one. messages[-1] is this question,
        # so `or question` made the prompt's "compare the latest message against the
        # original question" test degenerate — it compared the message to itself.
        #
        # On a clarification resume the reply is NOT in `messages` (it never gets
        # written there), so `_human_msgs[-2]` points one turn too far back — and on
        # a turn-1 clarification there is no [-2] at all. The pending record's
        # origin_question is the request actually being clarified, so prefer it.
        _human_msgs = [m for m in messages if isinstance(m, HumanMessage)]
        original_query = (
            dissat_ctx.get("original_query")
            or (clarification_ctx or {}).get("origin_question")
            or (_human_msgs[-2].content if len(_human_msgs) >= 2 else question)
        )

        excluded_ids = [str(x) for x in (dissat_ctx.get("excluded_skill_ids") or [])]
        excluded_skills_note = ""
        if excluded_ids:
            excluded_skills_note = (
                f"Skills already tried and rejected by the user "
                f"(do NOT route back to these): {', '.join(excluded_ids)}"
            )

        # ── Pre-LLM heuristic: obvious dissatisfaction ────────────────────
        # Short messages expressing clear frustration (no new question) are
        # deterministically routed to _handle_dissatisfied, skipping the LLM
        # to eliminate non-determinism.
        if _is_obvious_dissatisfaction(question):
            logger.info(
                "Pre-LLM heuristic: obvious dissatisfaction detected",
                question=question,
            )
            result = FollowupResolution(relation="negative_feedback", handling="route")
            return self._handle_dissatisfied(state, result, dissat_ctx, previous_skill)

        system_prompt = PromptConfig.FOLLOWUP_SYSTEM_PROMPT.format(
            previous_skill=previous_skill_name,
            previous_skill_description=previous_skill_description,
            original_query=original_query,
            excluded_skills_note=excluded_skills_note,
        )

        llm = await get_followup_classifier_llm()
        structured_llm = llm.with_structured_output(FollowupResolution, include_raw=True)

        # NO user-identity injection here either — same reason as the turn-1 path
        # above. followup.txt has no {user_info} placeholder, and its
        # resolved_request spec scopes referent resolution to "their antecedent
        # from the conversation" — not to the identity snapshot. Leaving "my
        # manager" as-is is also better for retrieval, since resolved_request feeds
        # document search as well as routing and an email address is noise there.
        invoke_messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(
                content=f"Chat history:\n{chat_history}\n\nLatest message: {question}"),
        ]
        try:
            _llm_start = time.time()
            raw_result = await structured_llm.ainvoke(invoke_messages)
            result: Optional[FollowupResolution] = raw_result["parsed"]
            if result is None:
                raise raw_result["parsing_error"] or ValueError("FollowupResolution parsing failed")
            _llm_latency_ms = round((time.time() - _llm_start) * 1000)
            usage = getattr(raw_result["raw"], "usage_metadata", None) or {}
            logger.info("Followup LLM invocation",
                        event_type="llm_invocation",
                        node_name="followup_check",
                        phase="core_agent",
                        latency_ms=_llm_latency_ms,
                        input_tokens=usage.get("input_tokens") or usage.get("prompt_tokens"),
                        output_tokens=usage.get("output_tokens") or usage.get("completion_tokens"),
                        total_tokens=usage.get("total_tokens"),
                        relation=result.relation,
                        handling=result.handling)
            emit_metric("LLMInvocationLatency", _llm_latency_ms, unit="Milliseconds",
                        dimensions={"model_id": PromptConfig.FOLLOWUP_CLASSIFIER_MODEL,
                                    "node_name": "followup_check"})
        except Exception as e:
            _llm_latency_ms = round((time.time() - _llm_start) * 1000)
            logger.exception("Followup LLM invocation failed",
                         event_type="llm_invocation",
                         node_name="followup_check",
                         phase="core_agent",
                         latency_ms=_llm_latency_ms,
                         **error_log_fields(e, default_code=ErrorCode.LLM_INVOCATION_FAILED),
            )
            emit_metric("LLMInvocationError", 1, unit="Count", dimensions={"node_name": "followup_check"})
            # LLM-failure-only fallback: treat as a fresh routed request on the
            # raw message. (No deterministic short-fragment merge — the resolver
            # owns rewriting; a failed call routes on the user's actual words.)
            result = FollowupResolution(
                relation="new_topic", handling="route", resolved_request=question)

        # ── Legality gate on `direct` (code-owned, never the model's call) ──
        # Coerced HERE, at the LLM boundary, rather than inside the branch
        # handlers: _handle_resolution reads result.handling and _handle_dissatisfied
        # is reached from the same point, so one insertion point covers both, and
        # the node_output log below reports a single non-contradictory decision.
        # The raw values are preserved for logging — the whole point is measuring
        # whether the model's `direct` verdicts can be trusted, which is
        # unanswerable if the log only shows the coerced value.
        handling_raw = result.handling
        direct_reason_raw = result.direct_reason
        _coercion_rule: Optional[str] = None
        if handling_raw == "direct":
            # Emitted for EVERY raw `direct` verdict, coerced or not. Coercion
            # metrics alone are blind to the residual hole: a legal-but-wrong
            # conversation_only + identity_name_email on a real workplace question
            # bypasses routing and produces no coercion event. This is the only
            # signal that surfaces it, and the denominator for the coercion rate.
            emit_metric("DirectReasonChosen", 1, unit="Count", dimensions={
                "relation": result.relation,
                "direct_reason": direct_reason_raw or "unset",
            })
            _coercion_rule = _direct_coercion_rule(
                result.relation, direct_reason_raw, result.resolved_request)
            if _coercion_rule:
                result.handling = "route"
                emit_metric("DirectHandlingCoerced", 1, unit="Count", dimensions={
                    "relation": result.relation,
                    "direct_reason": direct_reason_raw or "unset",
                    "coercion_rule": _coercion_rule,
                })

        logger.info(
            "Followup check result",
            event_type="node_output",
            node="followup_check",
            relation=result.relation,
            handling_raw=handling_raw,
            handling_final=result.handling,
            direct_reason_raw=direct_reason_raw,
            coerced=result.handling != handling_raw,
            coercion_rule=_coercion_rule,
            previous_skill=previous_skill_name,
        )

        if result.relation == "negative_feedback":
            return self._handle_dissatisfied(state, result, dissat_ctx, previous_skill)

        return self._handle_resolution(state, result, previous_skill)

    def _handle_resolution(
            self, state: AgentState, result: FollowupResolution,
            previous_skill: dict) -> dict:
        """Map a non-dissatisfied resolution onto state; clear dissatisfaction
        context when the user has moved on."""
        previous_skills = state.get("previous_skills") or []
        question = state.get("question", "")
        relation = result.relation
        handling = result.handling
        resolved = result.resolved_request

        # continuation with no prior skill to continue → treat as new_topic (still route)
        if relation == "continuation" and not previous_skill.get("skill_id") and not previous_skills:
            logger.info("continuation with no previous_skill — coercing relation to new_topic")
            relation = "new_topic"

        # Clear dissatisfaction_context when the user has moved on (new_topic /
        # conversation_only). Keep it (None = no update) only for "continuation"
        # so a subsequent complaint continues from the current attempt_count.
        # Use a fresh empty dict (not _CLEAR) — downstream calls .get() on it.
        _dissat_ctx_value = None if relation == "continuation" else _empty_dissatisfaction_context()

        result_dict: dict = {
            "relation": relation,
            "handling": handling,
            "resolved_request": _CLEAR,
            "sub_questions": _CLEAR,
            "dissatisfaction_context": _dissat_ctx_value,
            # Any outcome other than another clarify RESOLVES the clarification, so
            # retire the context: it forces the turn-2+ branch above and its
            # attempt_count would suppress a legitimate clarify later in the thread.
            # The clarify branch below sets it back to None (= preserve) so the
            # count survives to bound the loop.
            "clarification_context": _CLEAR,
        }

        _is_multi_intent = bool(
            result.is_multi_intent and result.sub_questions and len(result.sub_questions) > 1
        )

        # ── direct → answer without routing (greeting/thanks/meta/ack) ──
        if handling == "direct":
            return result_dict

        # ── clarify → pause and ask, unless the model also flagged multi-intent ──
        if handling == "clarify" and not _is_multi_intent:
            # Budget spent: asking again would loop. Route on best effort instead
            # of escalating — the user has not complained, the request is merely
            # underspecified, and a partial answer beats a support-portal link.
            if _clarify_exhausted(state):
                _clar = state.get("clarification_context") or {}
                _origin = (_clar.get("origin_question") or "").strip() if isinstance(_clar, dict) else ""
                # Last-resort concatenation. This is the ONLY place it is
                # legitimate: we have stopped asking, so a lossy-but-complete
                # request is better than routing the bare fragment.
                _best_effort = f"{_origin} {question}".strip() if _origin else question
                logger.warning(
                    "Clarification budget exhausted — routing on best effort",
                    event_type="clarify_max_attempts",
                    attempt_count=(_clar.get("attempt_count") if isinstance(_clar, dict) else None),
                )
                emit_metric("ClarifyMaxAttempts", 1, unit="Count",
                            dimensions={"agent_name": state.get("agent_name") or "unknown"})
                result_dict["handling"] = "route"
                result_dict["resolved_request"] = resolved or _best_effort
                push_thinking_step(
                    "followup_check",
                    random.choice(_NEW_TOPIC_VARIANTS),
                )
                return result_dict

            logger.info("Followup — clarify, pausing for clarification")
            push_thinking_step(
                "followup_check",
                random.choice(_CLARIFY_VARIANTS),
            )
            result_dict["pending_hitl"] = _clarification_pending(
                result.clarifying_question, question
            )
            # None (not _CLEAR) — preserve attempt_count across the pause.
            result_dict["clarification_context"] = None
            return result_dict

        # ── multi-intent → split (always routes) ──
        if _is_multi_intent:
            logger.info(f"Followup — multi-intent, {len(result.sub_questions)} sub-questions")
            result_dict["handling"] = "route"
            result_dict["sub_questions"] = result.sub_questions
            push_thinking_step(
                "followup_check",
                random.choice(_NEW_TOPIC_VARIANTS),
            )
            return result_dict

        # ── route → hand intent_check the faithful resolved request ──
        # Fall back to the raw message only if the resolver omitted it.
        result_dict["handling"] = "route"
        result_dict["resolved_request"] = resolved or question
        if relation == "continuation":
            push_thinking_step(
                "followup_check",
                "Looking at this follow-up in the context of the previous conversation...",
            )
        else:
            push_thinking_step(
                "followup_check",
                random.choice(_NEW_TOPIC_VARIANTS),
            )
        return result_dict

    def _handle_dissatisfied(
            self, state: AgentState, result: FollowupResolution,
            dissat_ctx: dict, previous_skill: dict) -> dict:
        """Handle relation=='negative_feedback' — escalation guard (code-decided),
        then clarify or re-route on the faithful resolved request."""
        agent_name = state.get("agent_name")
        question = state.get("question", "")

        if not previous_skill.get("skill_id"):
            # No prior skill to be dissatisfied with — treat as a fresh routed request.
            logger.info("Dissatisfied but no previous_skill — routing as new_topic")
            return {
                "relation": "new_topic",
                "handling": "route",
                "resolved_request": result.resolved_request or question,
                "dissatisfaction_context": _empty_dissatisfaction_context(),
                "clarification_context": _CLEAR,
            }

        dissat_ctx = dict(dissat_ctx)
        if not dissat_ctx.get("original_query"):
            # Same anchoring rule as _handle_followup_turn: on a clarification
            # resume the reply is not in `messages`, so [-2] is one turn stale.
            _clar = state.get("clarification_context")
            _clar_origin = _clar.get("origin_question") if isinstance(_clar, dict) else None
            human_msgs = [
                m for m in (state.get("messages") or [])
                if isinstance(m, HumanMessage)
            ]
            if _clar_origin:
                dissat_ctx["original_query"] = _clar_origin
            elif len(human_msgs) >= 2:
                dissat_ctx["original_query"] = human_msgs[-2].content
            else:
                dissat_ctx["original_query"] = question

        # The reply to our own clarifying question is never counted as a new
        # complaint. Neither its wording ("my balance is wrong" is an answer) nor
        # the resolver's label separates an answer from a repeated complaint, and
        # counting an answer escalates a user who did what we asked. If they are
        # still unhappy, their next message counts, so escalation is at most one
        # turn later.
        if isinstance(state.get("clarification_context"), dict):
            resolved = (
                result.resolved_request
                or f"{dissat_ctx['original_query']}. {question}"
            )
            logger.info("Dissatisfaction — clarification answered, re-routing",
                        attempt=dissat_ctx.get("attempt_count", 0))
            push_thinking_step(
                "followup_check",
                _recheck_step(team_label(previous_skill.get("category_name"))),
            )
            return {
                "relation": "negative_feedback",
                "handling": "route",
                "resolved_request": resolved,
                "dissatisfaction_context": dissat_ctx,
                "clarification_context": _CLEAR,
            }

        dissat_ctx["attempt_count"] = dissat_ctx.get("attempt_count", 0) + 1
        refinements = list(dissat_ctx.get("accumulated_refinements", []))
        refinements.append(question)
        dissat_ctx["accumulated_refinements"] = refinements

        emit_metric("DissatisfactionTriggered", 1, unit="Count",
                    dimensions={"agent_name": agent_name or "unknown"})

        # ── Escalation is decided in CODE from attempt_count, never by the model ──
        if dissat_ctx["attempt_count"] >= PromptConfig.MAX_DISSATISFACTION_ATTEMPTS:
            logger.info("Dissatisfaction escalation triggered",
                        event_type="escalation_triggered",
                        attempt_count=dissat_ctx["attempt_count"])
            logger.warning("Dissatisfaction max attempts reached — forced escalation",
                           event_type="dissatisfaction_max_attempts",
                           attempt_count=dissat_ctx["attempt_count"])
            emit_metric("DissatisfactionMaxAttempts", 1, unit="Count",
                        dimensions={"agent_name": agent_name or "unknown"})
            push_thinking_step(
                "followup_check",
                random.choice(_ESCALATE_VARIANTS),
            )
            return {
                "relation": "negative_feedback",
                "handling": "escalate",
                "resolved_request": _CLEAR,
                "dissatisfaction_context": dissat_ctx,
                "clarification_context": _CLEAR,
            }

        # ── Vague complaint the model couldn't resolve → clarify ──
        # Budget spent: fall through to the re-route below rather than asking a
        # second time. The dissatisfaction attempt_count above bounds COMPLAINTS
        # across turns; this bounds clarifications within one turn, and only the
        # latter can spin without the user sending a new message.
        if result.handling == "clarify" and not _clarify_exhausted(state):
            origin = dissat_ctx.get("original_query") or question
            push_thinking_step(
                "followup_check",
                random.choice(_CLARIFY_VARIANTS),
            )
            return {
                "relation": "negative_feedback",
                "handling": "clarify",
                "resolved_request": _CLEAR,
                "dissatisfaction_context": dissat_ctx,
                "pending_hitl": _clarification_pending(result.clarifying_question, origin),
            }

        # ── Otherwise re-route on the faithful resolved request ──
        # (retry-same and reroute unified: a faithful request re-routes correctly.)
        resolved = result.resolved_request or f"{dissat_ctx['original_query']}. {question}"
        logger.info("Dissatisfaction — re-routing on resolved request",
                    attempt=dissat_ctx["attempt_count"])
        push_thinking_step(
            "followup_check",
            _recheck_step(team_label(previous_skill.get("category_name"))),
        )
        return {
            "relation": "negative_feedback",
            "handling": "route",
            "resolved_request": resolved,
            "dissatisfaction_context": dissat_ctx,
            "clarification_context": _CLEAR,
        }

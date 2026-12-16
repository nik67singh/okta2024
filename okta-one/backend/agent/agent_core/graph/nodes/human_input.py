"""
HumanInputNode - Outer-graph HITL pause point.

Single owner of LangGraph's `interrupt()` for the HITL design. The skill
subgraph exits cleanly when ``pending_hitl["status"] == "awaiting"`` and the
outer graph routes here. We pause once, resume with the operator's payload,
update ``pending_hitl`` (single canonical record — resume text rides on it),
and re-enter the subgraph so execution continues.

Four ``pending_hitl["kind"]`` values are handled:
    - tool_approval: approve/reject/respond
  - ask_user:      answer (free text from the user)
  - clarification: pre-routing pause; resume re-classifies through followup_check
    - a2a_input: a remote A2A task paused in ``input_required``, asked as a plain
      question answered in chat, with no card (``auth_required`` never pauses:
      A2ANode fails it closed)

History: every answered pause writes the exchange into model-facing ``messages``
as an ``[AIMessage(prompt), HumanMessage(reply)]`` pair (see ``_hitl_exchange``),
with the pre-pause reasoning trail stamped onto the prompt's
``response_metadata.status_trail``.

Why not the separate ``hitl_log`` channel these used to write: by the time a
pause is answered the exchange is plain rendered text (a form submission has
already been flattened to markdown), and the frontend renders historical HITL
turns as plain text regardless — ``Conversation.tsx`` suppresses the interactive
card for any message that is not the live one. So ``hitl_log`` bought no display
fidelity while costing the model all memory of the exchange: it is never replayed
to an LLM, and the in-turn copies (``skill_messages`` / ``clarification_context``)
are per-turn state. A declined action could therefore be re-proposed on the very
next turn. The live, still-pending form is served from the ``interrupt()`` payload
and is unaffected by any of this.
"""
from typing import Optional

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from observability import get_logger
from agent_core.graph.state import AgentState, UserContext, _CLEAR
from agent_core.utils.text import build_guardrail_context
from agent_core.services.human_interaction import (
    build_interrupt_payload,
    hash_tool_args,
    is_answer_to,
    normalize_resume,
    render_hitl_prompt,
    resolve_approver,
    utc_now_iso,
)
from agent_core.services.tools.ask_user import render_form_answers

logger = get_logger(__name__)


# Display labels for the resolved-decision reply persisted into ``hitl_log``.
# Keyed by internal decision vocab (approve/reject/respond) but the strings
# themselves are the WIRE vocab that matches the button labels the user
# clicked — see ``_ACTION_WIRE_NAME`` in human_interaction.py. Keeps the
# transcript ("Submit" / "Cancel") aligned with what the user saw.
_DECISION_LABELS = {
    "approve": "Submit",
    "reject": "Cancel",
    "respond": "Responded",
}

# Self-describing versions of the same decisions, for the model-facing copy in
# ``messages``. The bare wire labels above are unambiguous next to the approval
# card the user was looking at, but replayed as a lone ``Human: "Cancel"`` a turn
# later they read as noise — the model can re-propose the action it was already
# declined. These spell out what the click meant so the decision survives as
# context. Only used when the user typed no reason of their own; free text always
# wins. Mirrors the in-turn wording ExecuteMCPToolNode puts on the synthetic
# ToolMessage, which is scoped to skill_messages and so is gone by the next turn.
_DECISION_SENTENCES = {
    "approve": "Submit — I approved this action.",
    "reject": "Cancel — I did not approve this action.",
    "respond": "Responded — see my reply above.",
}

# Model-facing record of a cancelled input_required question (no answer to carry).
_A2A_CANCEL_SENTENCE = "Cancel — I chose not to continue this request."

# Model-facing record of a cancelled ask_user form. Same role as the tool_approval
# ``_DECISION_SENTENCES["reject"]``: a lone "Cancel" replayed a turn later reads as noise.
_ASK_USER_CANCEL_SENTENCE = "Cancel — I chose not to answer, so do not continue this request."


def _hitl_exchange(
    prompt_text: str,
    reply_text: str,
    thinking_steps: Optional[list] = None,
    *,
    hitl_kind: str = "",
    asked_by: str = "",
) -> list:
    """Build the model-facing ``[AIMessage(prompt), HumanMessage(reply)]`` pair.

    Every answered HITL pause lands here. Once answered, the exchange is just
    rendered text — a form submission has already been flattened to markdown by
    ``render_form_answers`` — so it belongs in ``messages`` where the model will
    actually see it on later turns. The live form (while still pending) is served
    separately from the ``interrupt()`` payload and is unaffected.

    ``thinking_steps`` is the pre-pause reasoning trail, snapshotted into
    ``pending_hitl`` by whichever node requested the pause (the run's step
    accumulator resets at ``interrupt()``, so it cannot be rebuilt here). It is
    stamped onto the prompt message as ``response_metadata.status_trail`` —
    the same field ``postprocess`` uses and the API already reads via
    ``_extract_thinking_steps``, so the trail keeps rendering in history.

    The prompt also carries ``hitl_kind`` so downstream renderers can tell a
    control prompt from an assistant answer. Without it the client treats
    "Before I proceed, I need your approval:" as a normal answer and hangs
    feedback (thumbs up/down) and copy controls off it — inviting ratings on a
    control turn and polluting feedback data. The reply is left unmarked: a
    HumanMessage already renders as the user's own turn.

    ``asked_by="reasoner"`` is the one exception: it marks the reply so that nodes
    which drop the last outer message as "the current question" can tell this
    reply is not the question (see ``is_reasoner_answer`` in utils/text.py).
    """
    metadata = {"hitl_kind": hitl_kind} if hitl_kind else {}
    if thinking_steps:
        metadata["status_trail"] = list(thinking_steps)
    return [
        AIMessage(content=prompt_text, response_metadata=metadata),
        HumanMessage(
            content=reply_text,
            additional_kwargs={"asked_by": asked_by} if asked_by else {},
        ),
    ]


class HumanInputNode:
    """Outer-graph node that owns the ``interrupt()`` call for HITL pauses."""

    def __init__(self, guardrails=None):
        # Screens the answer to a Reasoner ask_user pause. ``setup`` runs the input
        # guardrail once per turn, before the pause, so a resume reply would skip it.
        self._guardrails = guardrails

    async def __call__(
        self,
        state: AgentState,
        config: Optional[RunnableConfig] = None,
        runtime: Optional[Runtime[UserContext]] = None,
    ) -> dict:
        if runtime is None and hasattr(config, "context"):
            # Backward-compatible direct calls that passed runtime as arg #2.
            runtime = config  # type: ignore[assignment]
            config = None

        pending = state.get("pending_hitl") or {}
        if not isinstance(pending, dict) or pending.get("status") != "awaiting":
            # Nothing to do — status changed (e.g. auto_approved) before we got here.
            return {}

        kind = pending.get("kind", "tool_approval")

        if kind == "clarification":
            return self._handle_clarification(state, pending, config=config, runtime=runtime)

        if kind == "ask_user":
            return await self._handle_ask_user(state, config=config, runtime=runtime)

        if kind == "a2a_input":
            return self._handle_a2a_input_required(state, pending, config=config, runtime=runtime)

        return self._handle_tool_approval(state, pending, config=config, runtime=runtime)

    # ── Per-kind handlers ──────────────────────────────────────────────────

    def _handle_clarification(
        self,
        state: AgentState,
        pending: dict,
        *,
        config: Optional[RunnableConfig],
        runtime: Optional[Runtime[UserContext]],
    ) -> dict:
        """Pre-routing clarification (no tool_call_id) set by followup_check.

        Pause for the user's reply, then resume in the same run by re-routing
        through followup_check. Wire ``type`` is ``"clarification"`` so clients
        can distinguish this from an in-skill ``ask_user`` (both carry the same
        ``form`` shape).

        This handler makes NO routing or topic decision. It records the reply as
        the live ``question`` and hands the Q&A to followup_check via
        ``clarification_context``; ``after_human_input`` routes there on the
        presence of that field. followup_check then classifies the reply with the
        resolver LLM — ``relation`` supersedes the ``is_topic_change`` lexical
        guess this handler used to make, and ``resolved_request`` supersedes the
        ``f"{origin} {reply}"`` concatenation. Both heuristics were wrong on
        replies under four words: ``is_topic_change`` returns False
        unconditionally below ``_TOPIC_CHANGE_MIN_WORDS``, so an off-topic "who is
        dex" was concatenated onto the pending question and routed to the prior
        skill.

        Deliberately does NOT clear ``dissatisfaction_context``: followup_check
        owns that lifecycle (``_handle_resolution`` clears it on new_topic /
        conversation_only, ``_handle_dissatisfied`` advances attempt_count), and
        clearing here would reset the escalation counter every time the user
        answers a dissatisfaction clarifier.
        """
        origin_question = pending.get("origin_question", "")
        question_text = pending.get("question", "")
        form = pending.get("form")

        payload = {"type": "clarification", "question": question_text}
        if form:
            payload["form"] = form
        raw = interrupt(payload)
        # Prefer form-aware rendering so a `form_values` submission comes back
        # as clean "label: answer" text (not a JSON dump of the raw dict).
        reply = self._ask_user_answer_text(raw, form) if form else (
            normalize_resume(raw, allowed_decisions=["answer"]).get("text", "")
        )

        # Pre-pause reasoning trail is snapshotted into pending_hitl by the
        # upstream node (see _clarification_pending in followup_check.py); the
        # run's step accumulator resets at interrupt() so we can't rebuild it
        # here from get_all_thinking_steps().
        pre_pause_thinking = pending.get("thinking_steps")

        self._emit_decision_audit(
            state=state, config=config, runtime=runtime,
            pending=pending, decision="answer", text_present=bool(reply),
        )

        # Carry the attempt count forward across repeated clarifications so
        # followup_check can stop asking. Counted here (once per answered pause)
        # rather than at the ask site, because only an answered pause proves the
        # loop actually went around.
        prior_ctx = state.get("clarification_context")
        attempts = 0
        if isinstance(prior_ctx, dict):
            try:
                attempts = int(prior_ctx.get("attempt_count") or 0)
            except (TypeError, ValueError):
                attempts = 0

        result: dict = {
            "pending_hitl": _CLEAR,
            # Set on every answered pause, including an empty or cancelled reply.
            "clarified_this_turn": True,
            # The reply IS the live request now. followup_check reads `question`
            # as the latest message and resolves it against the context below.
            "question": reply,
            # followup_check owns this on the resume path — leaving a stale merged
            # value here would win over the resolver's output at intent_check.py's
            # `resolved_request or question`.
            "resolved_request": _CLEAR,
            "clarification_context": {
                "question": question_text,
                "reply": reply,
                # The request the clarifier was asked ABOUT — followup_check uses
                # it to anchor `original_query` instead of `_human_msgs[-2]`,
                # which does not include the clarifying exchange.
                "origin_question": origin_question,
                "attempt_count": attempts + 1,
            },
        }
        # Model-facing, not hitl_log. Once answered the exchange is plain text
        # (a form submission has already been flattened to the ``Submitted
        # summary`` markdown by _ask_user_answer_text above), and the frontend
        # renders historical HITL turns as plain text anyway — Conversation.tsx
        # suppresses the card for any message that is not the live one. So
        # hitl_log bought no display fidelity here while costing the model all
        # memory of the clarification after this turn: `question` and
        # `clarification_context` only resolve the CURRENT turn, so a later turn
        # ("what city did I say?") had nothing to read.
        #
        # Guarded on a non-empty reply: a blank submission must not produce an
        # empty HumanMessage (providers reject empty content blocks).
        if reply:
            result["messages"] = _hitl_exchange(
                question_text, reply, pre_pause_thinking,
                hitl_kind="clarification",
            )
        return result

    async def _handle_ask_user(
        self,
        state: AgentState,
        *,
        config: Optional[RunnableConfig],
        runtime: Optional[Runtime[UserContext]],
    ) -> dict:
        """In-skill or Reasoner ``ask_user`` pause.

        Side effect: persists the Q&A (or the cancel) into ``messages``
        (model-facing conversation, not the UI-only ``hitl_log``) so the model
        remembers it on later turns.
        """
        pending = state["pending_hitl"]
        payload = {
            "type": "ask_user",
            "tool_call_id": pending.get("tool_call_id", ""),
            "question": pending.get("question", ""),
        }
        if form := pending.get("form"):
            payload["form"] = form
        raw = interrupt(payload)
        if not is_answer_to(pending, raw):
            logger.warning("ask_user resume payload tool_call_id mismatch — re-pausing")
            raw = interrupt(payload)

        # A cancel is the user declining the request: recorded as ``rejected`` like
        # an approval-card Cancel. Anything else is an answer, possibly blank.
        cancelled = self._is_cancel_resume(raw)
        answer_text = "" if cancelled else self._ask_user_answer_text(raw, form)
        self._emit_decision_audit(
            state=state, config=config, runtime=runtime,
            pending=pending,
            decision="cancel" if cancelled else "answer",
            text_present=bool(answer_text),
        )

        is_reasoner = pending.get("asked_by") == "reasoner"
        if answer_text and is_reasoner:
            blocked = await self._screen_reasoner_answer(state, answer_text, runtime)
            if blocked is not None:
                return blocked

        result: dict = {
            "pending_hitl": {
                **pending,
                "status": "rejected" if cancelled else "answered",
                "resume_text": answer_text,
            },
        }
        # A Reasoner-level pause has no skill subgraph to re-enter; its reply goes to
        # reasoner_think through ``messages``. Otherwise the subgraph re-enters at
        # execute_tool.
        if not is_reasoner:
            result["subgraph_entry_action"] = "resume"

        # ``reply_text`` is the single source of truth for the model-facing reply: a
        # form submission is already the markdown ``Submitted summary`` from
        # ``render_form_answers``, a free-text reply is verbatim. The same string
        # flows to LLM memory (this HumanMessage), ``resume_text`` and the eventual
        # ToolMessage. A blank submit writes nothing: an empty HumanMessage is
        # rejected by Bedrock, and ExecuteMCPToolNode falls back to "(no answer
        # provided)".
        reply_text = _ASK_USER_CANCEL_SENTENCE if cancelled else answer_text
        if reply_text:
            result["messages"] = _hitl_exchange(
                pending.get("question", ""), reply_text, pending.get("thinking_steps"),
                hitl_kind="ask_user",
                asked_by=pending.get("asked_by") or "",
            )
        return result

    async def _screen_reasoner_answer(
        self,
        state: AgentState,
        answer_text: str,
        runtime: Optional[Runtime[UserContext]],
    ) -> Optional[dict]:
        """Run the input guardrail on the answer to a Reasoner pause.

        Returns None when the answer passes. When it is blocked, returns the state
        update that ends the turn: the answer is not written to ``messages`` and the
        graph routes to ``postprocess``, so no Reasoner or skill call sees it.
        """
        if self._guardrails is None:
            return None
        user_id = ((runtime.context if runtime and runtime.context else None) or {}).get("user_id") or ""
        context = build_guardrail_context(
            [*(state.get("messages") or []), HumanMessage(content=answer_text)], answer_text,
        )
        result = await self._guardrails.check_input(answer_text, user_id, context=context)
        if result.passed:
            return None
        logger.warning(
            "Input guardrail blocked a Reasoner ask_user answer",
            event_type="input_guardrail_blocked",
            reason=result.reason,
            user_id=user_id,
        )
        return {
            "pending_hitl": _CLEAR,
            "guardrail_status": "blocked",
            "guardrail_reason": result.reason,
            "guardrail_block_category": result.category,
        }

    def _handle_a2a_input_required(
        self,
        state: AgentState,
        pending: dict,
        *,
        config: Optional[RunnableConfig],
        runtime: Optional[Runtime[UserContext]],
    ) -> dict:
        """Remote A2A agent asked a question (``TASK_STATE_INPUT_REQUIRED``).

        A question, not a consent gate, so there is no approve/reject card: the
        interrupt carries only the remote agent's question (no ``form``) and the
        client renders it as a plain chat message. The user's next message is the
        answer and goes to the paused remote task (after the skill's PII policy) —
        a bare "yes" or "approve" is an answer like any other, never a decision.

        Reuses the ``ask_user`` wire type because the API and CLI already render it
        as a form-less question. The one control word kept is ``cancel`` (same
        spellings as ask_user), so the user can still abandon the remote task now
        that there is no Cancel button.
        """
        question_text = pending.get("question", "")
        payload = {"type": "ask_user", "question": question_text}
        while True:
            raw = interrupt(payload)
            cancelled = self._is_cancel_resume(raw)
            answer_text = "" if cancelled else self._ask_user_answer_text(raw, None)
            if cancelled or answer_text:
                break
            # A blank reply must never reach the remote agent — ask again.
            logger.warning("a2a input_required resume was blank — re-pausing")

        self._emit_decision_audit(
            state=state, config=config, runtime=runtime,
            pending=pending,
            decision="cancel" if cancelled else "answer",
            text_present=bool(answer_text),
        )
        return {
            "pending_hitl": {
                **pending,
                "status": "rejected" if cancelled else "answered",
                "resume_text": answer_text,
            },
            # A2ANode continues the paused remote task (or cancels it).
            "subgraph_entry_action": "resume",
            "messages": _hitl_exchange(
                question_text, answer_text or _A2A_CANCEL_SENTENCE,
                pending.get("thinking_steps"),
                hitl_kind="a2a_input",
            ),
        }

    # Accepted spellings for a cancelled ask_user resume. Both British and
    # American spellings, plus the bare imperative verb the button label uses.
    _CANCEL_WORDS = frozenset({"cancel", "canceled", "cancelled"})

    @classmethod
    def _is_cancel_resume(cls, raw) -> bool:
        """Return True when the resume payload signals a cancelled ask_user.

        Accepts either ``{"message": "cancel"}`` (case-insensitive, trimmed)
        for the plain-text bridge, or ``{"action": "cancel"}`` for a
        structured button click. Also tolerates "canceled" / "cancelled"
        spellings so the client can pick whichever fits its i18n path.
        """
        if not isinstance(raw, dict):
            return False
        for key in ("action", "message"):
            value = raw.get(key)
            if isinstance(value, str) and value.strip().lower() in cls._CANCEL_WORDS:
                return True
        return False

    @staticmethod
    def _ask_user_answer_text(raw, form: Optional[dict]) -> str:
        """Extract the ask_user answer text from the resume payload.

        A structured form submission arrives as ``{"form_values": {...}}`` (the
        API may nest it under ``message``); we render those values into
        ``label: answer`` lines using the form's field labels. Anything else
        (a single free-text reply, or a legacy ``{"message": ...}``) falls back
        to ``normalize_resume``'s verbatim-answer path.
        """
        values = None
        if isinstance(raw, dict):
            if isinstance(raw.get("form_values"), dict):
                values = raw["form_values"]
            elif isinstance(raw.get("message"), dict) and isinstance(
                raw["message"].get("form_values"), dict
            ):
                values = raw["message"]["form_values"]
        if values is not None and form:
            return render_form_answers(form, values).strip()
        return (normalize_resume(raw, allowed_decisions=["answer"]).get("text") or "").strip()

    def _handle_tool_approval(
        self,
        state: AgentState,
        pending: dict,
        *,
        config: Optional[RunnableConfig],
        runtime: Optional[Runtime[UserContext]],
    ) -> dict:
        """Tool-approval pause (approve / reject / respond)."""
        decisions = list(pending.get("decisions") or ["approve", "reject"])
        tool_call = {
            "id": pending.get("tool_call_id", ""),
            "name": pending.get("tool_name", ""),
            "args": pending.get("tool_args", {}),
        }
        # Use LLM-generated prompt from hitl_gate if available; fall back to
        # the rendered template so the card always has content.
        prompt_text = pending.get("prompt") or render_hitl_prompt(
            tool_call["name"],
            tool_call["args"],
            decisions,
            reason=pending.get("reason", ""),
        )
        payload = build_interrupt_payload(
            tool_call,
            decisions=decisions,
            reason=pending.get("reason", ""),
            prompt=prompt_text,
            title=pending.get("title", ""),
            summary=pending.get("summary", ""),
        )

        raw = interrupt(payload)
        if not is_answer_to(pending, raw):
            logger.warning("tool_approval resume payload tool_call_id mismatch — re-pausing")
            raw = interrupt(payload)

        normalized = normalize_resume(raw, allowed_decisions=decisions)
        decision = normalized.get("decision", "reject")
        text = normalized.get("text", "")

        if decision == "approve":
            new_status = "approved"
        elif decision == "respond":
            new_status = "responded"
        else:
            new_status = "rejected"

        self._emit_decision_audit(
            state=state, config=config, runtime=runtime,
            pending=pending, decision=decision, text_present=bool(text),
        )

        # Resume text rides on the record itself — no parallel
        # pending_hitl_resume_text channel.
        updated = {
            **pending,
            "status": new_status,
            "resume_text": text,
        }
        result: dict = {
            "pending_hitl": updated,
            # Tool-bound resume: subgraph re-enters at execute_tool.
            "subgraph_entry_action": "resume",
        }

        # Persist the exchange into model-facing ``messages`` so the decision
        # outlives the turn. ExecuteMCPToolNode already tells the model "you
        # rejected this action, do not retry" — but that lands in
        # ``skill_messages``, which default_per_turn_state() wipes, so by the next
        # turn the model had no record and could re-propose the very action it was
        # just declined.
        #
        # A typed reason is already self-explanatory and is the user's own words,
        # so it is carried verbatim; only a bare button click is expanded, because
        # a lone "Cancel" replayed a turn later does not read as a refusal.
        reply_text = text or _DECISION_LABELS.get(decision, decision.capitalize() or "Responded")
        decision_text = text or _DECISION_SENTENCES.get(decision, reply_text)
        result["messages"] = _hitl_exchange(
            prompt_text, decision_text, pending.get("thinking_steps"),
            hitl_kind=pending.get("kind") or "tool_approval",
        )
        return result

    # ── Helpers ────────────────────────────────────────────────────────────

    @staticmethod
    def _audit_ids(config: Optional[RunnableConfig]) -> dict[str, str]:
        configurable = (config or {}).get("configurable", {})
        run_id = (config or {}).get("run_id") or configurable.get("run_id") or ""
        return {
            "thread_id": str(configurable.get("thread_id") or ""),
            "run_id": str(run_id or ""),
        }

    @classmethod
    def _emit_decision_audit(
        cls,
        *,
        state: AgentState,
        config: Optional[RunnableConfig],
        runtime: Optional[Runtime[UserContext]],
        pending: dict,
        decision: str,
        text_present: bool,
    ) -> None:
        identity = {}
        if runtime is not None and getattr(runtime, "context", None):
            user_id = runtime.context.get("user_id")
            if user_id:
                identity["user_id"] = user_id
        actor = resolve_approver(identity)
        audit_ids = cls._audit_ids(config)
        logger.info(
            "HITL decision recorded",
            event_type="hitl_audit",
            audit_event="hitl_decision",
            actor=actor,
            expected_approver=pending.get("approver", ""),
            kind=pending.get("kind", "tool_approval"),
            tool_name=pending.get("tool_name") or ("ask_user" if pending.get("kind") == "ask_user" else ""),
            tool_id=pending.get("tool_id", ""),
            tool_call_id=pending.get("tool_call_id", ""),
            tool_args_sha256=hash_tool_args(pending.get("tool_args", {})),
            rule=pending.get("rule") or {"reason": pending.get("reason", "")},
            decision=decision,
            text_present=text_present,
            thread_id=audit_ids["thread_id"],
            run_id=audit_ids["run_id"],
            session_id=state.get("session_id", ""),
            ts=utc_now_iso(),
        )

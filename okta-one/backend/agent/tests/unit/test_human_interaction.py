"""Unit tests for the pure HITL logic in services/human_interaction.py.

Covers the security-sensitive contracts that the rest of the HITL surface and
the API resume bridge depend on:

  1. normalize_resume — the resume wire contract, including the API's
     plain-message bridge ({"message": ...}) for both tool_approval and ask_user.
  2. evaluate_rules — fail-closed semantics: unknown rule types gate, and a
     contradictory (disjoint) decision intersection collapses to reject-only
     rather than widening back to approve/reject.
"""
import pytest

from agent_core.services.human_interaction import (
    build_interrupt_payload,
    build_tool_approval_form,
    evaluate_rules,
    normalize_resume,
)


# ── build_tool_approval_form: markdown review summary ───────────────────────


def test_tool_approval_form_fields_from_collected_data_render_markdown():
    """collected_data scalars are joined into one ``markdown`` review-summary
    field (id ``review_summary``); the whole card is disabled by the client
    based on the interrupt ``type``, so no per-field ``readonly`` flag is
    emitted."""
    form = build_tool_approval_form(
        {
            "collected_data": {
                "short_description": "Broken laptop screen",
                "u_category": "Hardware",
            },
            "form_id": "incident",  # plumbing — skipped
        },
        title="Create Hardware Incident",
        summary="Filing a hardware ticket.",
    )
    assert form is not None
    assert "readonly" not in form
    assert form["title"] == "Create Hardware Incident"
    assert form["description"] == "Filing a hardware ticket."
    assert len(form["fields"]) == 1
    field = form["fields"][0]
    assert field["id"] == "review_summary"
    assert field["component_type"] == "markdown"
    assert "readonly" not in field
    # u_ prefix stripped + humanized label; every safe row appears in order.
    assert field["value"].startswith("## Submitted summary\n")
    assert "- **Short description:** Broken laptop screen" in field["value"]
    assert "- **Category:** Hardware" in field["value"]


def test_tool_approval_form_uses_top_level_tool_args_when_no_collected_data():
    """Plain MCP tools (e.g. ``create_incident``) put their user-facing data at
    the top level of ``tool_args``. Each scalar becomes a row in the review
    summary so the user sees exactly what the agent is about to send."""
    form = build_tool_approval_form(
        {
            "action": "Create hardware incident ticket",
            "user": "Anurag Batra (anurag.batra@okta.com)",
            "location": "India",
            "issue": "Broken laptop",
        },
        decisions=["approve", "reject"],
        title="Create hardware incident",
    )
    assert form is not None
    assert [f["id"] for f in form["fields"]] == ["review_summary"]
    md = form["fields"][0]["value"]
    for line in ("- **Action:**", "- **User:**", "- **Location:** India", "- **Issue:**"):
        assert line in md


def test_tool_approval_form_prefers_collected_data_when_both_present():
    """When a form-tool provides ``collected_data`` alongside top-level args,
    ``collected_data`` wins — that's the curated sub-dict the tool intends as
    user-facing (the form-tool contract is unchanged)."""
    form = build_tool_approval_form(
        {
            "collected_data": {"u_category": "401(K)"},
            "form_id": "hr_case",       # plumbing at top level — must NOT leak
            "auth_token": "sk-xxx",     # sensitive — must NOT leak
        },
        decisions=["approve", "reject"],
    )
    md = form["fields"][0]["value"]
    assert "- **Category:** 401(K)" in md
    assert "hr_case" not in md
    assert "sk-xxx" not in md


def test_tool_approval_form_denies_sensitive_and_nonscalar_keys():
    """Sensitive keys and non-scalar values never surface in the review summary
    (no secret leak)."""
    form = build_tool_approval_form(
        {
            "collected_data": {
                "auth_token": "sk-secret-123",   # sensitive → skipped
                "nested": {"x": 1},               # non-scalar → skipped
                "note": "please expedite",        # kept
            },
        },
        title="Do thing",
    )
    md = form["fields"][0]["value"]
    assert "- **Note:** please expedite" in md
    assert "sk-secret-123" not in str(form)
    assert "nested" not in md.lower()


def test_tool_approval_form_falls_back_to_summary_then_none():
    """No safe collected_data → single markdown field carrying the fallback
    summary text; nothing at all → ``None``."""
    form = build_tool_approval_form({"form_id": "x"}, summary="Approve the transfer?")
    assert [f["id"] for f in form["fields"]] == ["review_summary"]
    assert form["fields"][0]["component_type"] == "markdown"
    assert form["fields"][0]["value"] == "Approve the transfer?"
    assert build_tool_approval_form({}, title="t") is None


def test_build_interrupt_payload_attaches_markdown_review_form():
    """build_interrupt_payload carries the tool_approval form with a single
    ``markdown`` review field and decision-derived actions. No form-level or
    per-field ``readonly`` — the client keys off ``type: "tool_approval"``.
    Wire action ids/verbs are ``cancel``/``submit`` (matching the button
    labels), while the internal decision vocab remains ``approve``/``reject``.
    """
    payload = build_interrupt_payload(
        {"id": "call_1", "name": "submit_hr_case",
         "args": {"collected_data": {"u_category": "401(K)"}}},
        decisions=["approve", "reject"],
        title="Submit HR case",
        summary="Filing an HR case.",
    )
    assert payload["type"] == "tool_approval"
    assert "readonly" not in payload["form"]
    field = payload["form"]["fields"][0]
    assert field["id"] == "review_summary"
    assert field["component_type"] == "markdown"
    assert "readonly" not in field
    assert "- **Category:** 401(K)" in field["value"]
    # Actions mirror decisions: destructive first, primary last. Wire names
    # (submit/cancel) match the visible button labels.
    verbs = [a["action"] for a in payload["form"]["actions"]]
    assert verbs == ["cancel", "submit"]
    submit = next(a for a in payload["form"]["actions"] if a["action"] == "submit")
    assert submit.get("variant") == "primary"


def test_build_decision_actions_stable_order_and_variants():
    """Actions come out in the canonical order (reject → respond → approve)
    — but the wire ids/verbs are ``cancel``/``submit`` for those two, matching
    the visible button labels; ``respond`` is unchanged. ``submit`` is the
    primary button; unknown decisions append with their original name.
    """
    from agent_core.services.human_interaction import _build_decision_actions
    out = _build_decision_actions(["approve", "reject", "respond"])
    assert [a["action"] for a in out] == ["cancel", "respond", "submit"]
    # id and action stay aligned on every entry.
    for a in out:
        assert a["id"] == a["action"]
    labels = {a["action"]: a["label"] for a in out}
    assert labels == {"submit": "Submit", "cancel": "Cancel", "respond": "Send feedback"}
    assert next(a for a in out if a["action"] == "submit")["variant"] == "primary"
    assert next(a for a in out if a["action"] == "cancel")["variant"] == "floating"
    assert "variant" not in {k for a in out if a["action"] == "respond" for k in a}
    # Empty / unknown decisions. Unknown decisions bypass the wire-name map
    # (they're not in ``_ACTION_META``), so ``quarantine`` stays as-is.
    assert _build_decision_actions([]) == []
    with_unknown = _build_decision_actions(["approve", "quarantine"])
    assert [a["action"] for a in with_unknown] == ["submit", "quarantine"]


def test_tool_approval_form_returns_form_with_actions_when_no_safe_fields():
    """No safe collected_data and no summary but decisions present → form still
    emitted with actions (so v2 clients still see the buttons). Wire verbs are
    the button-label names (``cancel``/``submit``), not the internal decision
    keys."""
    form = build_tool_approval_form({}, decisions=["approve", "reject"], title="Do thing")
    assert form is not None
    assert form["fields"] == []
    assert [a["action"] for a in form["actions"]] == ["cancel", "submit"]


def test_tool_approval_form_none_only_when_nothing_at_all():
    """No fields, no summary, no decisions → still ``None`` (no form to build)."""
    assert build_tool_approval_form({}, title="Do thing") is None


# ── normalize_resume: plain-message bridge (API contract) ───────────────────


@pytest.mark.parametrize(
    "message,expected_decision,expected_text",
    [
        ("yes", "approve", ""),
        ("approve", "approve", ""),
        ("submit", "approve", ""),   # v2 wire verb from the Submit button
        ("Submit", "approve", ""),   # case-insensitive
        ("ok", "approve", ""),
        ("no", "reject", ""),
        ("deny", "reject", ""),
        ("cancel", "reject", ""),    # v2 wire verb from the Cancel button
        ("Cancel", "reject", ""),    # case-insensitive
        ("cancelled", "reject", ""),
        ("use the staging form instead", "respond", "use the staging form instead"),
    ],
)
def test_message_bridge_tool_approval(message, expected_decision, expected_text):
    """{"message": ...} is classified like a bare string for tool_approval.

    Includes ``submit`` / ``cancel`` — the wire verbs the tool_approval buttons
    now carry back — which must resolve to the internal ``approve`` / ``reject``
    decisions.
    """
    out = normalize_resume({"message": message}, allowed_decisions=["approve", "reject", "respond"])
    assert out["decision"] == expected_decision
    assert out["text"] == expected_text


def test_message_bridge_ask_user_is_verbatim():
    """For an ask_user pause (only "answer" allowed) the whole message is the
    answer — never reinterpreted as approve/reject even if it says "yes"."""
    out = normalize_resume({"message": "yes"}, allowed_decisions=["answer"])
    assert out["decision"] == "answer"
    assert out["text"] == "yes"

    out2 = normalize_resume({"message": "prod"}, allowed_decisions=["answer"])
    assert out2["decision"] == "answer"
    assert out2["text"] == "prod"


def test_message_bridge_preserves_tool_call_id():
    out = normalize_resume(
        {"message": "yes", "tool_call_id": "call_abc"},
        allowed_decisions=["approve", "reject"],
    )
    assert out["tool_call_id"] == "call_abc"
    assert out["decision"] == "approve"


def test_message_free_text_when_respond_not_allowed_fails_closed():
    """Free text where only approve/reject are allowed → respond is dropped to
    reject (cannot approve a side-effecting call with unrecognized text)."""
    out = normalize_resume({"message": "maybe later"}, allowed_decisions=["approve", "reject"])
    assert out["decision"] == "reject"


# ── normalize_resume: existing shapes still honored ─────────────────────────


def test_legacy_and_explicit_shapes():
    assert normalize_resume(True)["decision"] == "approve"
    assert normalize_resume(False)["decision"] == "reject"
    assert normalize_resume("yes")["decision"] == "approve"
    assert normalize_resume({"approved": True})["decision"] == "approve"
    assert normalize_resume({"approved": False})["decision"] == "reject"
    ans = normalize_resume({"answer": "42"}, allowed_decisions=["answer"])
    assert ans["decision"] == "answer" and ans["text"] == "42"
    dec = normalize_resume(
        {"decision": "respond", "text": "do X"}, allowed_decisions=["approve", "reject", "respond"]
    )
    assert dec["decision"] == "respond" and dec["text"] == "do X"


def test_unknown_dict_shape_fails_closed():
    assert normalize_resume({"foo": "bar"})["decision"] == "reject"


# ── evaluate_rules: fail-closed semantics ───────────────────────────────────


def test_no_rules_does_not_gate():
    gate, decisions = evaluate_rules([], "any_tool", {})
    assert gate is False
    assert decisions == []


def test_always_rule_gates():
    gate, decisions = evaluate_rules([{"type": "always"}], "submit", {})
    assert gate is True
    assert set(decisions) == {"approve", "reject"}


def test_unknown_rule_type_fails_closed():
    """A typo'd / unrecognized rule type must gate, not silently disappear."""
    gate, decisions = evaluate_rules([{"type": "alway"}], "delete_user", {})
    assert gate is True
    assert "reject" in decisions


def test_disjoint_decision_sets_collapse_to_reject_only():
    """Two matching rules with no common decision → reject-only, never widened."""
    rules = [
        {"type": "always", "decisions": ["approve"]},
        {"type": "always", "decisions": ["respond"]},
    ]
    gate, decisions = evaluate_rules(rules, "submit", {})
    assert gate is True
    assert decisions == ["reject"]


def test_intersection_keeps_common_decisions():
    rules = [
        {"type": "always", "decisions": ["approve", "reject"]},
        {"type": "always", "decisions": ["reject", "respond"]},
    ]
    gate, decisions = evaluate_rules(rules, "submit", {})
    assert gate is True
    assert decisions == ["reject"]


def test_missing_arg_fails_closed():
    rules = [{"type": "arg_threshold", "arg": "params.amount", "op": ">", "value": 1000}]
    gate, decisions = evaluate_rules(rules, "pay", {})  # no amount arg
    assert gate is True
    assert "reject" in decisions


# ── render_hitl_prompt + build_interrupt_payload (canonical approval text) ──


from agent_core.services.human_interaction import (  # noqa: E402
    build_interrupt_payload,
    render_hitl_prompt,
)


def test_render_prompt_uses_user_message_blockquote():
    """A call carrying user_message is quoted verbatim. The reply-guidance hint
    is not in the body — the UI renders it as a caption under the buttons."""
    out = render_hitl_prompt(
        "prepare_hr_case",
        {"user_message": "Fix my 401(k)\nit is wrong"},
        ["approve", "reject"],
    )
    assert "> Fix my 401(k)" in out
    assert "> it is wrong" in out
    assert "*submit*" not in out and "*cancel*" not in out


def test_render_prompt_summarizes_collected_data_when_no_user_message():
    """submit_hr_case-style args (collected_data, form_id) get a readable summary,
    not the generic fallback — form_id is omitted."""
    out = render_hitl_prompt(
        "submit_hr_case",
        {
            "collected_data": {
                "u_category": "401(K)",
                "description": "Paycheck too low",
            },
            "form_id": "d1abd056db2158503a0b3a0f9d961979",
        },
        ["approve", "reject"],
    )
    assert "401(K)" in out
    assert "Paycheck too low" in out
    assert "d1abd056" not in out  # form_id never surfaced
    assert out != "Before I proceed with your request, I need your approval"


def test_render_prompt_generic_fallback_when_no_summarizable_args():
    out = render_hitl_prompt("do_thing", {"form_id": "x"}, ["approve", "reject"])
    assert out == "Before I proceed with your request, I need your approval"


def test_build_interrupt_payload_embeds_prompt_when_provided():
    payload = build_interrupt_payload(
        {"id": "tc1", "name": "submit_hr_case", "args": {}},
        decisions=["approve", "reject"],
        prompt="Approve this?",
    )
    assert payload["prompt"] == "Approve this?"
    assert payload["tool_call_id"] == "tc1"


def test_build_interrupt_payload_omits_prompt_when_empty():
    payload = build_interrupt_payload(
        {"id": "tc1", "name": "x", "args": {}}, decisions=["approve", "reject"]
    )
    assert "prompt" not in payload


# ── P2a: respond gates must render reply guidance (never an empty hint) ─────


def test_render_prompt_body_is_decision_independent():
    """Reply guidance moved to the UI caption, so a 3-way gate renders the same
    body as a 2-way one — the decisions never leak into the prompt text."""
    args = {"user_message": "Submit this"}
    three_way = render_hitl_prompt("submit_hr_case", args, ["approve", "reject", "respond"])
    assert three_way == render_hitl_prompt("submit_hr_case", args, ["approve", "reject"])
    assert "> Submit this" in three_way


# ── P2b: arg summarization must not leak arbitrary / sensitive args ─────────


def test_summary_never_uses_toplevel_args_without_collected_data():
    """Top-level args (tokens, ids, amounts) are NOT summarized — only curated
    collected_data is. With no collected_data, fall back to the generic prompt."""
    out = render_hitl_prompt(
        "do_transfer",
        {"auth_token": "sk-secret-123", "amount": 5000, "account": "acct_98765"},
        ["approve", "reject"],
    )
    assert "sk-secret-123" not in out
    assert "acct_98765" not in out
    assert "5000" not in out
    assert out == "Before I proceed with your request, I need your approval"


def test_summary_denylists_sensitive_keys_inside_collected_data():
    """Even within collected_data, sensitive-looking keys are dropped."""
    out = render_hitl_prompt(
        "submit_hr_case",
        {
            "collected_data": {
                "u_category": "401(K)",
                "auth_token": "sk-leak",
                "ssn": "111-22-3333",
                "description": "Paycheck too low",
            }
        },
        ["approve", "reject"],
    )
    assert "401(K)" in out
    assert "Paycheck too low" in out
    assert "sk-leak" not in out
    assert "111-22-3333" not in out


def test_summary_caps_long_values():
    long_val = "x" * 1000
    out = render_hitl_prompt(
        "submit_hr_case",
        {"collected_data": {"description": long_val}},
        ["approve", "reject"],
    )
    assert "…" in out
    assert "x" * 1000 not in out


# ── is_topic_change ───────────────────────────────────────────────────────────
# Regression coverage for a production bug: after a clarification pause the user
# asked a completely unrelated question ("What is the weather in SF"), it was NOT
# detected as a topic change, so it was merged into the pending question as
# `f"{origin} {reply}"` and answered as though it were the reply — the user got a
# refundable-ticket answer to a weather question.
#
# Cause: _tokens kept any word >= 3 chars, so function words counted as "shared
# vocabulary" and the zero-overlap test could never fire. {the, what} alone was
# enough to mask a total topic change.

_ORIGIN = "What is the policy for refundable tickets for business travel at Okta?"


@pytest.mark.parametrize("reply,why", [
    ("What is the weather in SF", "the reported bug: unrelated question, no '?'"),
    ("What is the weather in SF?", "same, with a question mark"),
    ("book me a flight to Mexico City next Tuesday", "imperative with no prefix match"),
    ("how do I reset my badge", "already worked; guards against regression"),
    ("cancel my hotel booking for next week", "imperative prefix"),
])
def test_is_topic_change_detects_new_requests(reply, why):
    from agent_core.services.human_interaction import is_topic_change
    assert is_topic_change(_ORIGIN, reply) is True, why


@pytest.mark.parametrize("reply,why", [
    ("the exact policy on when refundable tickets are allowed", "verbose ANSWER, shares content words"),
    ("I want to know about refundable tickets for contractors", "answer that adds a new constraint"),
    ("escalate this to the travel team", "on-topic follow-on: shares 'travel'"),
    ("under 500 dollars", "short answer fragment"),
    ("yes please", "short affirmation"),
    ("the one about flights and hotels", "paraphrased answer with no prefix match"),
    ("", "empty reply"),
])
def test_is_topic_change_preserves_genuine_answers(reply, why):
    """Discarding a real reply is the WORSE error, so these must stay False even
    though several share no vocabulary with the question."""
    from agent_core.services.human_interaction import is_topic_change
    assert is_topic_change(_ORIGIN, reply) is False, why


def test_tokens_drops_stopwords_but_keeps_subject_words():
    from agent_core.services.human_interaction import _tokens
    toks = _tokens("What is the policy for refundable tickets?")
    assert "refundable" in toks and "policy" in toks and "tickets" in toks
    assert not ({"the", "what", "for"} & toks), "function words must not count as shared vocabulary"


def test_is_topic_change_with_no_question_context():
    """No question tokens to compare against — trust the standalone signal."""
    from agent_core.services.human_interaction import is_topic_change
    assert is_topic_change("", "what is the weather in SF") is True

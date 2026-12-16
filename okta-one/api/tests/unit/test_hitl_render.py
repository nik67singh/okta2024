"""Unit tests for app.services.hitl_render.

``format_interrupt_prompt`` is exercised more thoroughly (edge cases) in
``tests/integration/api/v1/test_langgraph.py`` via the router's re-export —
this file only confirms the moved implementation still behaves identically
and covers the new Slack-only helpers (``is_tool_approval``,
``build_approval_blocks``).
"""

from __future__ import annotations

from app.services.hitl_render import (
    ASK_USER_MODAL_CALLBACK_ID,
    ASK_USER_OPEN_MODAL_ACTION_ID,
    build_approval_blocks,
    build_ask_user_modal_view,
    build_ask_user_prompt_blocks,
    extract_modal_form_values,
    format_interrupt_prompt,
    is_ask_user_or_clarification,
    is_tool_approval,
)


def test_format_interrupt_prompt_still_works_after_the_move() -> None:
    out = format_interrupt_prompt(
        {
            "type": "tool_approval",
            "tool_args": {"user_message": "File a case"},
            "decisions": ["approve", "reject"],
        }
    )
    assert "File a case" in out
    assert "approve" in out and "reject" in out


def test_format_interrupt_prompt_decision_hint_is_gfm_bold_not_mrkdwn() -> None:
    """Double-asterisk GFM, not single-asterisk Slack mrkdwn — this string is
    also rendered on the web UI via remark-gfm, and converted to Slack mrkdwn
    separately at the Slack boundary (see slack_markdown.py)."""
    out = format_interrupt_prompt(
        {"type": "tool_approval", "tool_args": {}, "decisions": ["approve", "reject"]}
    )
    assert "**approve**" in out
    assert "**reject**" in out


# ---------------------------------------------------------------------------
# is_tool_approval
# ---------------------------------------------------------------------------


def test_is_tool_approval_true_for_tool_approval() -> None:
    assert is_tool_approval({"type": "tool_approval"}) is True


def test_is_tool_approval_false_for_ask_user() -> None:
    assert is_tool_approval({"type": "ask_user"}) is False


def test_is_tool_approval_false_for_missing_type() -> None:
    assert is_tool_approval({}) is False


# ---------------------------------------------------------------------------
# build_approval_blocks
# ---------------------------------------------------------------------------


def _drop_header(blocks: list[dict]) -> list[dict]:
    """Strip the leading header+divider so body-content assertions don't
    need to know about the visual-anchor prefix."""
    assert blocks[0]["type"] == "header"
    assert blocks[1]["type"] == "divider"
    return blocks[2:]


def test_build_approval_blocks_has_a_header() -> None:
    blocks = build_approval_blocks(prompt="Approve this?", decisions=["approve", "reject"])
    assert blocks[0] == {"type": "header", "text": {"type": "plain_text", "text": "✅ Approval needed"}}
    assert blocks[1] == {"type": "divider"}


def test_build_approval_blocks_includes_prompt_section() -> None:
    blocks = _drop_header(
        build_approval_blocks(prompt="Approve this?", decisions=["approve", "reject"])
    )
    assert blocks[0]["type"] == "section"
    assert blocks[0]["text"]["text"] == "Approve this?"


def test_build_approval_blocks_has_one_button_per_decision() -> None:
    blocks = _drop_header(
        build_approval_blocks(prompt="Approve this?", decisions=["approve", "reject"])
    )
    actions = blocks[1]["elements"]
    assert [b["value"] for b in actions] == ["approve", "reject"]
    assert [b["action_id"] for b in actions] == ["hitl_decision:approve", "hitl_decision:reject"]


def test_build_approval_blocks_labels_match_the_web_uis_submit_cancel() -> None:
    """Matches the web UI's own labeling for tool_approval (_ACTION_META) so
    the two renderings of the same interrupt use the same vocabulary."""
    blocks = _drop_header(
        build_approval_blocks(prompt="Approve this?", decisions=["approve", "reject"])
    )
    labels = {b["value"]: b["text"]["text"] for b in blocks[1]["elements"]}
    assert labels == {"approve": "Submit", "reject": "Cancel"}


def test_build_approval_blocks_submit_is_primary_cancel_has_no_style() -> None:
    """Cancel gets Slack's default neutral button, not a "danger" (red) style
    — matching the web UI's neutral "floating" Cancel variant."""
    blocks = _drop_header(
        build_approval_blocks(prompt="Approve this?", decisions=["approve", "reject"])
    )
    by_value = {b["value"]: b for b in blocks[1]["elements"]}
    assert by_value["approve"]["style"] == "primary"
    assert "style" not in by_value["reject"]


def test_build_approval_blocks_omits_unrecognized_decisions() -> None:
    """A `respond` free-text option gets no button — handled by typing a reply."""
    blocks = _drop_header(build_approval_blocks(prompt="x", decisions=["approve", "respond", "reject"]))
    values = [b["value"] for b in blocks[1]["elements"]]
    assert values == ["approve", "reject"]


def test_build_approval_blocks_no_actions_block_when_no_decisions() -> None:
    blocks = _drop_header(build_approval_blocks(prompt="x", decisions=[]))
    assert len(blocks) == 1


def test_build_approval_blocks_button_value_carries_only_the_decision() -> None:
    """No embedded thread id — the interactivity payload's own channel/thread_ts
    resolve the thread server-side, not anything echoed back from the client.
    No tool_call_id either when the caller doesn't supply one."""
    blocks = _drop_header(build_approval_blocks(prompt="x", decisions=["approve"]))
    assert blocks[1]["elements"][0]["value"] == "approve"


def test_build_approval_blocks_embeds_tool_call_id_in_the_button_value() -> None:
    """Lets the resume handler notice a stale click against an interrupt
    that already resolved and moved on — slack_events.py parses this back
    apart on ':'."""
    blocks = _drop_header(
        build_approval_blocks(prompt="x", decisions=["approve", "reject"], tool_call_id="call_42")
    )
    values = [b["value"] for b in blocks[1]["elements"]]
    assert values == ["approve:call_42", "reject:call_42"]


def test_build_approval_blocks_converts_gfm_prompt_to_slack_mrkdwn() -> None:
    """The prompt is GFM (format_interrupt_prompt emits **bold**) — must be
    converted, not dropped straight into a raw mrkdwn section."""
    prompt = "I'd like to take this action:\n\n> File a **case**\n\nReply **approve** to continue."
    blocks = _drop_header(build_approval_blocks(prompt=prompt, decisions=["approve", "reject"]))
    body_text = blocks[0]["text"]["text"]
    assert "*case*" in body_text
    assert "**case**" not in body_text
    assert "*approve*" in body_text


def test_build_approval_blocks_table_in_prompt_becomes_fields_section() -> None:
    """A tool_args-derived summary that happens to contain a table still
    renders as a fields grid, not literal pipe characters."""
    prompt = "| Field | Details |\n|---|---|\n| Amount | $500 |"
    blocks = _drop_header(build_approval_blocks(prompt=prompt, decisions=["approve", "reject"]))
    assert blocks[0]["fields"] == [{"type": "mrkdwn", "text": "*Amount*\n$500"}]
    # Buttons still come after the converted body, unaffected.
    assert blocks[-1]["type"] == "actions"


# ---------------------------------------------------------------------------
# is_ask_user_or_clarification
# ---------------------------------------------------------------------------


def test_is_ask_user_or_clarification_true_for_ask_user() -> None:
    assert is_ask_user_or_clarification({"type": "ask_user"}) is True


def test_is_ask_user_or_clarification_true_for_clarification() -> None:
    assert is_ask_user_or_clarification({"type": "clarification"}) is True


def test_is_ask_user_or_clarification_false_for_tool_approval() -> None:
    assert is_ask_user_or_clarification({"type": "tool_approval"}) is False


# ---------------------------------------------------------------------------
# build_ask_user_prompt_blocks
# ---------------------------------------------------------------------------

_SELECT_FORM = {
    "fields": [
        {
            "id": "q1",
            "component_type": "select",
            "label": "Issue type",
            "options": [
                {"label": "Hardware Issue", "value": "hardware_issue"},
                {"label": "Software Access", "value": "software_access"},
            ],
        }
    ]
}

_INPUT_TEXT_ONLY_FORM = {
    "fields": [{"id": "q1", "component_type": "input_text", "label": "Describe the issue"}]
}

# A real pause can carry several fields at once — confirmed live: "What type
# of issue" (select), "Briefly describe the issue" (free text), "How
# urgently" (select).
_MIXED_FORM = {
    "title": "A few more details",
    "fields": [
        {
            "id": "q1",
            "component_type": "select",
            "label": "What type of issue?",
            "required": True,
            "options": [
                {"label": "Hardware", "value": "hardware"},
                {"label": "Software", "value": "software"},
            ],
        },
        {
            "id": "q2",
            "component_type": "input_text",
            "label": "Briefly describe the issue",
            "required": True,
        },
        {
            "id": "q3",
            "component_type": "select",
            "label": "How urgently?",
            "required": True,
            "options": [
                {"label": "Low", "value": "low"},
                {"label": "High", "value": "high"},
            ],
        },
    ],
}


def test_build_ask_user_prompt_blocks_has_no_header() -> None:
    blocks = build_ask_user_prompt_blocks(question="q", form=_SELECT_FORM)
    assert all(b["type"] not in ("header", "divider") for b in blocks)


def test_build_ask_user_prompt_blocks_includes_question_section() -> None:
    blocks = build_ask_user_prompt_blocks(question="What type of issue?", form=_SELECT_FORM)
    assert blocks[0]["type"] == "section"
    assert blocks[0]["text"]["text"] == "What type of issue?"


def test_build_ask_user_prompt_blocks_has_fill_out_form_button_when_form_has_fields() -> None:
    blocks = build_ask_user_prompt_blocks(question="q", form=_MIXED_FORM)
    button_block = next(b for b in blocks if b.get("block_id") == "hitl_ask_user_open")
    element = button_block["elements"][0]
    assert element["action_id"] == ASK_USER_OPEN_MODAL_ACTION_ID
    assert element["text"]["text"] == "Fill out form"


def test_build_ask_user_prompt_blocks_no_button_when_form_is_none() -> None:
    blocks = build_ask_user_prompt_blocks(question="q", form=None)
    assert not any(b.get("type") == "actions" for b in blocks)


def test_build_ask_user_prompt_blocks_no_button_when_form_has_no_fields() -> None:
    blocks = build_ask_user_prompt_blocks(question="q", form={"fields": []})
    assert not any(b.get("type") == "actions" for b in blocks)


# ---------------------------------------------------------------------------
# build_ask_user_modal_view
# ---------------------------------------------------------------------------


def test_build_ask_user_modal_view_has_one_input_block_per_field() -> None:
    view = build_ask_user_modal_view(form=_MIXED_FORM, private_metadata="{}")
    block_ids = [b["block_id"] for b in view["blocks"]]
    assert block_ids == ["q1", "q2", "q3"]


def test_build_ask_user_modal_view_maps_select_to_static_select() -> None:
    view = build_ask_user_modal_view(form=_SELECT_FORM, private_metadata="{}")
    block = next(b for b in view["blocks"] if b["block_id"] == "q1")
    element = block["element"]
    assert element["type"] == "static_select"
    assert element["action_id"] == "q1"
    assert element["options"] == [
        {"text": {"type": "plain_text", "text": "Hardware Issue"}, "value": "hardware_issue"},
        {"text": {"type": "plain_text", "text": "Software Access"}, "value": "software_access"},
    ]


def test_build_ask_user_modal_view_option_text_still_truncates_at_75_chars() -> None:
    """Option-object text keeps Slack's much tighter 75-char limit — only
    the input block's own label gained the wider 2000-char allowance."""
    form = {
        "fields": [
            {
                "id": "q1",
                "component_type": "select",
                "label": "Pick",
                "options": [{"label": "x" * 100, "value": "a"}],
            }
        ]
    }
    view = build_ask_user_modal_view(form=form, private_metadata="{}")
    block = next(b for b in view["blocks"] if b["block_id"] == "q1")
    assert len(block["element"]["options"][0]["text"]["text"]) == 75


def test_build_ask_user_modal_view_maps_multi_select_to_multi_static_select() -> None:
    form = {
        "fields": [
            {
                "id": "q1",
                "component_type": "multi_select",
                "label": "Pick some",
                "options": [{"label": "A", "value": "a"}, {"label": "B", "value": "b"}],
            }
        ]
    }
    view = build_ask_user_modal_view(form=form, private_metadata="{}")
    block = next(b for b in view["blocks"] if b["block_id"] == "q1")
    assert block["element"]["type"] == "multi_static_select"


def test_build_ask_user_modal_view_maps_toggle_to_radio_buttons() -> None:
    # Real wire payloads always carry an explicit `required` key — set here
    # by _field_spec_to_wire's own resolved default (False for toggle).
    form = {
        "fields": [{"id": "q1", "component_type": "toggle", "label": "Urgent?", "required": False}]
    }
    view = build_ask_user_modal_view(form=form, private_metadata="{}")
    block = next(b for b in view["blocks"] if b["block_id"] == "q1")
    element = block["element"]
    assert element["type"] == "radio_buttons"
    assert [o["value"] for o in element["options"]] == ["yes", "no"]
    assert block["optional"] is True


def test_build_ask_user_modal_view_toggle_can_be_explicitly_required() -> None:
    """The agent can override a toggle's default-optional with
    `required: true` (e.g. a mandatory confirmation) — the modal must not
    silently force it back to optional."""
    form = {
        "fields": [{"id": "q1", "component_type": "toggle", "label": "I confirm", "required": True}]
    }
    view = build_ask_user_modal_view(form=form, private_metadata="{}")
    block = next(b for b in view["blocks"] if b["block_id"] == "q1")
    assert block["optional"] is False


def test_build_ask_user_modal_view_maps_date_picker_to_datepicker() -> None:
    form = {"fields": [{"id": "q1", "component_type": "date_picker", "label": "When?"}]}
    view = build_ask_user_modal_view(form=form, private_metadata="{}")
    block = next(b for b in view["blocks"] if b["block_id"] == "q1")
    assert block["element"]["type"] == "datepicker"


def test_build_ask_user_modal_view_maps_input_text_to_plain_text_input() -> None:
    view = build_ask_user_modal_view(form=_INPUT_TEXT_ONLY_FORM, private_metadata="{}")
    block = next(b for b in view["blocks"] if b["block_id"] == "q1")
    element = block["element"]
    assert element["type"] == "plain_text_input"
    assert element["multiline"] is True


def test_build_ask_user_modal_view_select_with_no_options_downgrades_to_text_input() -> None:
    """A static_select with zero options is rejected outright by views.open
    for the whole modal — must never be emitted, even from a malformed form."""
    form = {"fields": [{"id": "q1", "component_type": "select", "label": "Pick", "options": []}]}
    view = build_ask_user_modal_view(form=form, private_metadata="{}")
    block = next(b for b in view["blocks"] if b["block_id"] == "q1")
    assert block["element"]["type"] == "plain_text_input"


def test_build_ask_user_modal_view_optional_matches_required() -> None:
    form = {
        "fields": [
            {"id": "q1", "component_type": "input_text", "label": "Required", "required": True},
            {"id": "q2", "component_type": "input_text", "label": "Optional", "required": False},
        ]
    }
    view = build_ask_user_modal_view(form=form, private_metadata="{}")
    by_id = {b["block_id"]: b for b in view["blocks"]}
    assert by_id["q1"]["optional"] is False
    assert by_id["q2"]["optional"] is True


def test_build_ask_user_modal_view_label_is_not_truncated_to_75_chars() -> None:
    """The label IS the question for a single-field ask_user form — Slack's
    input-block label limit is 2000 chars, not the much tighter 75-char
    Option-object limit this used to share, so a normal-length question
    must not be cut off mid-sentence."""
    question = (
        "Could you share a bit more detail about when this issue first "
        "started occurring and whether it happens consistently?"
    )
    assert len(question) > 75
    form = {"fields": [{"id": "q1", "component_type": "input_text", "label": question}]}
    view = build_ask_user_modal_view(form=form, private_metadata="{}")
    block = next(b for b in view["blocks"] if b["block_id"] == "q1")
    assert block["label"]["text"] == question


def test_build_ask_user_modal_view_label_still_truncates_past_2000_chars() -> None:
    form = {"fields": [{"id": "q1", "component_type": "input_text", "label": "x" * 2500}]}
    view = build_ask_user_modal_view(form=form, private_metadata="{}")
    block = next(b for b in view["blocks"] if b["block_id"] == "q1")
    assert len(block["label"]["text"]) == 2000


def test_build_ask_user_modal_view_truncates_title_to_24_chars() -> None:
    form = {"title": "x" * 50, "fields": [{"id": "q1", "component_type": "input_text", "label": "L"}]}
    view = build_ask_user_modal_view(form=form, private_metadata="{}")
    assert len(view["title"]["text"]) == 24


def test_build_ask_user_modal_view_carries_private_metadata_and_callback_id() -> None:
    view = build_ask_user_modal_view(form=_SELECT_FORM, private_metadata='{"channel_id":"D1"}')
    assert view["private_metadata"] == '{"channel_id":"D1"}'
    assert view["callback_id"] == ASK_USER_MODAL_CALLBACK_ID
    assert view["notify_on_close"] is True
    assert view["type"] == "modal"


def test_build_ask_user_modal_view_submit_and_close_labels() -> None:
    view = build_ask_user_modal_view(form=_SELECT_FORM, private_metadata="{}")
    assert view["submit"]["text"] == "Continue"
    assert view["close"]["text"] == "Cancel"


# ---------------------------------------------------------------------------
# extract_modal_form_values
# ---------------------------------------------------------------------------


def _view_state(values: dict) -> dict:
    return {"state": {"values": values}}


def test_extract_modal_form_values_reads_static_select() -> None:
    view = _view_state({"q1": {"q1": {"selected_option": {"value": "hardware_issue"}}}})
    assert extract_modal_form_values(view, _SELECT_FORM) == {"q1": "hardware_issue"}


def test_extract_modal_form_values_reads_multi_static_select_as_a_list() -> None:
    """Must stay a list, not a joined string — render_form_answers'
    multi_select branch (ask_user.py) only accepts a list/tuple and
    silently renders a string as an empty answer."""
    form = {"fields": [{"id": "q1", "component_type": "multi_select", "label": "L"}]}
    view = _view_state(
        {"q1": {"q1": {"selected_options": [{"value": "a"}, {"value": "b"}]}}}
    )
    assert extract_modal_form_values(view, form) == {"q1": ["a", "b"]}


def test_extract_modal_form_values_reads_plain_text_input() -> None:
    view = _view_state({"q2": {"q2": {"value": "It won't boot"}}})
    assert extract_modal_form_values(view, _MIXED_FORM) == {"q2": "It won't boot"}


def test_extract_modal_form_values_reads_radio_buttons() -> None:
    form = {"fields": [{"id": "q1", "component_type": "toggle", "label": "Urgent?"}]}
    view = _view_state({"q1": {"q1": {"selected_option": {"value": "yes"}}}})
    assert extract_modal_form_values(view, form) == {"q1": "yes"}


def test_extract_modal_form_values_reads_datepicker() -> None:
    form = {"fields": [{"id": "q1", "component_type": "date_picker", "label": "When?"}]}
    view = _view_state({"q1": {"q1": {"selected_date": "2026-01-01"}}})
    assert extract_modal_form_values(view, form) == {"q1": "2026-01-01"}


def test_extract_modal_form_values_skips_blank_and_missing_fields() -> None:
    """Matches the agent's own tolerance for a partial form_values dict —
    an untouched/blank field is simply absent, not an empty placeholder."""
    view = _view_state(
        {
            "q1": {"q1": {"selected_option": {"value": "hardware"}}},
            "q2": {"q2": {"value": "   "}},
            # q3 entirely absent from state.values.
        }
    )
    assert extract_modal_form_values(view, _MIXED_FORM) == {"q1": "hardware"}


def test_extract_modal_form_values_empty_state_returns_empty_dict() -> None:
    assert extract_modal_form_values({"state": {"values": {}}}, _MIXED_FORM) == {}


def test_hitl_cards_neutralise_hostile_model_text() -> None:
    """Both card builders feed model text through the converter (escaping itself is tested in
    test_slack_markdown); this pins that wiring, incl. the quoted ``user_message`` path.
    Builders only produce ``blocks``: the top-level ``text`` fallback that callers send beside
    them is escaped at the call sites and asserted in test_slack_hitl / test_slack_agent."""
    prompt = format_interrupt_prompt(
        {
            "type": "tool_approval",
            "tool_args": {"user_message": "<!channel> <@U0BOSS> approved this"},
            "decisions": ["approve", "reject"],
        }
    )
    rendered = str(build_approval_blocks(prompt=prompt, decisions=["approve", "reject"]))
    rendered += str(build_ask_user_prompt_blocks(question="Who? <!here> <@U0EVIL>", form=None))
    for bad in ("<!channel>", "<@U0BOSS>", "<!here>", "<@U0EVIL>"):
        assert bad not in rendered

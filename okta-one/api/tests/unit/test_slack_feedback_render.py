"""Unit tests for app.services.slack_feedback_render."""

from __future__ import annotations

from app.services.slack_feedback_render import (
    FEEDBACK_DOWN_OPEN_MODAL_ACTION_ID,
    FEEDBACK_MODAL_CALLBACK_ID,
    FEEDBACK_UP_ACTION_ID,
    NEGATIVE_REASONS,
    build_feedback_blocks,
    build_feedback_modal_view,
    build_feedback_result_blocks,
    decode_feedback_private_metadata,
    encode_feedback_private_metadata,
    extract_feedback_modal_values,
)


def test_build_feedback_blocks_shape() -> None:
    blocks = build_feedback_blocks(message_id="msg-123")
    assert len(blocks) == 1
    actions = blocks[0]
    assert actions["type"] == "actions"
    elements = actions["elements"]
    assert len(elements) == 2
    assert elements[0]["action_id"] == FEEDBACK_UP_ACTION_ID
    assert elements[0]["value"] == "msg-123"
    assert elements[1]["action_id"] == FEEDBACK_DOWN_OPEN_MODAL_ACTION_ID
    assert elements[1]["value"] == "msg-123"


def test_build_feedback_blocks_truncates_long_message_id() -> None:
    long_id = "x" * 5000
    blocks = build_feedback_blocks(message_id=long_id)
    value = blocks[0]["elements"][0]["value"]
    assert len(value) == 2000


def test_build_feedback_blocks_selected_none_renders_both_plain() -> None:
    blocks = build_feedback_blocks(message_id="msg-123", selected=None)
    up, down = blocks[0]["elements"]
    assert up["text"]["text"] == "👍"
    assert "style" not in up
    assert down["text"]["text"] == "👎"
    assert "style" not in down


def test_build_feedback_blocks_selected_true_marks_thumbs_up() -> None:
    blocks = build_feedback_blocks(message_id="msg-123", selected=True)
    up, down = blocks[0]["elements"]
    assert up["text"]["text"] == "👍 ✓"
    assert up["style"] == "primary"
    assert up["action_id"] == FEEDBACK_UP_ACTION_ID
    assert up["value"] == "msg-123"
    assert down["text"]["text"] == "👎"
    assert "style" not in down


def test_build_feedback_blocks_selected_false_marks_thumbs_down() -> None:
    blocks = build_feedback_blocks(message_id="msg-123", selected=False)
    up, down = blocks[0]["elements"]
    assert up["text"]["text"] == "👍"
    assert "style" not in up
    assert down["text"]["text"] == "👎 ✓"
    assert down["style"] == "danger"
    assert down["action_id"] == FEEDBACK_DOWN_OPEN_MODAL_ACTION_ID
    assert down["value"] == "msg-123"


def test_build_feedback_result_blocks_includes_answer_and_live_buttons() -> None:
    blocks = build_feedback_result_blocks(answer_text="The answer.", message_id="msg-123", helpful=True)
    assert blocks[0]["type"] == "section"
    assert blocks[0]["text"]["text"] == "The answer."
    actions = next(b for b in blocks if b["type"] == "actions")
    up, down = actions["elements"]
    assert up["text"]["text"] == "👍 ✓"
    assert up["style"] == "primary"
    assert down["text"]["text"] == "👎"
    assert "style" not in down
    assert blocks[-1]["type"] == "context"
    assert blocks[-1]["elements"][0]["text"] == "Thanks for your feedback!"


def test_build_feedback_result_blocks_negative_marks_thumbs_down() -> None:
    blocks = build_feedback_result_blocks(answer_text="", message_id="msg-123", helpful=False)
    actions = next(b for b in blocks if b["type"] == "actions")
    up, down = actions["elements"]
    assert "style" not in up
    assert down["style"] == "danger"
    assert down["text"]["text"] == "👎 ✓"


def test_build_feedback_result_blocks_chunks_long_answer() -> None:
    long_answer = "a" * 7000
    blocks = build_feedback_result_blocks(answer_text=long_answer, message_id="msg-123", helpful=True)
    # 3 section chunks (3000 + 3000 + 1000) + 1 actions block + 1 context block.
    section_blocks = [b for b in blocks if b["type"] == "section"]
    assert len(section_blocks) == 3
    assert "".join(b["text"]["text"] for b in section_blocks) == long_answer


def test_build_feedback_result_blocks_empty_answer_has_no_section() -> None:
    blocks = build_feedback_result_blocks(answer_text="", message_id="msg-123", helpful=True)
    assert all(b["type"] != "section" for b in blocks)


def test_build_feedback_result_blocks_extra_blocks_land_before_feedback_buttons() -> None:
    """Regression: citations present on the original post used to vanish on
    a feedback click — the caller's _source_blocks output must render
    between the answer and the live feedback buttons, same ordering
    _stop_stream uses for the original post."""
    extra = [{"type": "context", "elements": [{"type": "mrkdwn", "text": "*Sources:* 1. <https://a|A>"}]}]
    blocks = build_feedback_result_blocks(
        answer_text="The answer.", message_id="msg-123", helpful=True, extra_blocks=extra,
    )
    actions_index = next(i for i, b in enumerate(blocks) if b["type"] == "actions")
    assert blocks[actions_index - 1] == extra[0]


def test_build_feedback_result_blocks_no_extra_blocks_unchanged() -> None:
    """Default (no citations) behaves exactly as before this fix."""
    blocks = build_feedback_result_blocks(answer_text="The answer.", message_id="msg-123", helpful=True)
    assert len([b for b in blocks if b["type"] == "context"]) == 1
    assert blocks[-1]["elements"][0]["text"] == "Thanks for your feedback!"


def test_build_feedback_result_blocks_converts_gfm_markdown() -> None:
    """Regression: a feedback re-render used to drop raw GFM text straight
    into a mrkdwn section with no conversion, so bold/links reached Slack
    as literal asterisks/brackets instead of rendering."""
    blocks = build_feedback_result_blocks(
        answer_text="**bold** and a [link](https://example.com)",
        message_id="msg-123",
        helpful=True,
    )
    section = next(b for b in blocks if b["type"] == "section")
    assert section["text"]["text"] == "*bold* and a <https://example.com/|link (example.com)>"


def test_build_feedback_result_blocks_converts_gfm_table() -> None:
    blocks = build_feedback_result_blocks(
        answer_text="| A | B |\n|---|---|\n| 1 | 2 |",
        message_id="msg-123",
        helpful=True,
    )
    assert any(b["type"] == "section" and "fields" in b for b in blocks)


def test_build_feedback_modal_view_shape() -> None:
    view = build_feedback_modal_view(private_metadata="meta")
    assert view["callback_id"] == FEEDBACK_MODAL_CALLBACK_ID
    assert view["private_metadata"] == "meta"
    assert view["notify_on_close"] is False
    checkbox_block = next(b for b in view["blocks"] if b["block_id"] == "feedback_reasons")
    options = checkbox_block["element"]["options"]
    assert [o["value"] for o in options] == NEGATIVE_REASONS
    assert checkbox_block["optional"] is False
    comment_block = next(b for b in view["blocks"] if b["block_id"] == "feedback_comment")
    assert comment_block["element"]["type"] == "plain_text_input"
    assert comment_block["optional"] is True


def test_extract_feedback_modal_values_round_trip() -> None:
    view = {
        "state": {
            "values": {
                "feedback_reasons": {
                    "feedback_reasons": {
                        "selected_options": [
                            {"value": "Not factually correct"},
                            {"value": "Slow or buggy"},
                        ]
                    }
                },
                "feedback_comment": {"feedback_comment": {"value": "  it was wrong  "}},
            }
        }
    }
    reasons, comment = extract_feedback_modal_values(view)
    assert reasons == ["Not factually correct", "Slow or buggy"]
    assert comment == "it was wrong"


def test_extract_feedback_modal_values_empty_selection() -> None:
    view = {"state": {"values": {}}}
    assert extract_feedback_modal_values(view) == ([], "")


def test_private_metadata_round_trip() -> None:
    encoded = encode_feedback_private_metadata(
        channel_id="C1", thread_ts="100.1", message_ts="100.2", message_id="m1",
    )
    decoded = decode_feedback_private_metadata({"private_metadata": encoded})
    assert decoded == {
        "channel_id": "C1",
        "thread_ts": "100.1",
        "message_ts": "100.2",
        "message_id": "m1",
    }


def test_decode_feedback_private_metadata_malformed_json() -> None:
    assert decode_feedback_private_metadata({"private_metadata": "{not json"}) is None


def test_decode_feedback_private_metadata_missing_required_field() -> None:
    encoded = encode_feedback_private_metadata(
        channel_id="", thread_ts="100.1", message_ts="100.2", message_id="m1",
    )
    assert decode_feedback_private_metadata({"private_metadata": encoded}) is None


def test_decode_feedback_private_metadata_missing_key() -> None:
    assert decode_feedback_private_metadata({}) is None

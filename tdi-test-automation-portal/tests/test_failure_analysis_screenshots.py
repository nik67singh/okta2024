"""Tests for the screenshots the AI failure analysis sends to Bedrock.

Reports are made up and S3 and Bedrock are replaced with fakes, so no AWS
access or model call is needed.
"""

import base64
import io
import json
import struct
import zlib

import pytest

from tdi_portal import failure_analysis, s3_reports


def png(width: int = 2, height: int = 2, colour: int = 0) -> str:
    """A real (tiny) PNG as base64; colour makes otherwise equal images differ."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = b"".join(b"\x00" + bytes([colour]) * width for _ in range(min(height, 2)))
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return base64.b64encode(data).decode()


def img(data: str) -> str:
    return f'<img src="data:image/png;base64,{data}">'


def card(name: str, *shots: str, error: str = "TimeoutError") -> str:
    return (f'<div class="test-card test-failed"><span class="test-name">{name}</span>'
            f'{"".join(img(s) for s in shots)}<pre>{error}</pre></div>')


A1, A2, A3, B1 = png(colour=1), png(colour=2), png(colour=3), png(colour=4)


# ---- which screenshots belong to the case ----


def test_case_images_are_the_cases_own_oldest_first():
    page = card("test_a", A1, A2) + card("test_b", B1)
    assert failure_analysis.case_images(page, "test_a") == ([("image/png", A1), ("image/png", A2)], 0)
    assert failure_analysis.case_images(page, "test_b") == ([("image/png", B1)], 0)


def test_a_screenshot_shown_twice_is_kept_once_in_order():
    # Workday/ServiceNow reports: "Key moments" (A3) first, then all of them in order.
    page = card("test_a", A3, A1, A2, A3)
    images, skipped = failure_analysis.case_images(page, "test_a")
    assert [data for _, data in images] == [A1, A2, A3] and skipped == 0


def test_no_card_means_no_screenshots():
    # The image could be any case's: none are taken.
    page = f"<p>test_a failed</p>{img(A1)}"
    assert failure_analysis.case_images(page, "test_a") == ([], 0)


def test_a_screenshot_cut_off_by_the_read_limit_is_not_taken():
    # The case's last card (a retry) is cut off mid-image: that card's screenshot isn't taken.
    page = card("test_a", A1) + f'<div class="test-card"><span class="test-name">test_a</span><img src="data:image/png;base64,{A2[:20]}'
    assert failure_analysis.case_images(page, "test_a") == ([], 0)
    page = card("test_a", A1).replace("</pre></div>", "") + f'<img src="data:image/png;base64,{A2[:20]}'
    assert failure_analysis.case_images(page, "test_a") == ([("image/png", A1)], 0)


def test_images_bedrock_would_reject_are_counted_not_sent(monkeypatch):
    too_tall = png(width=2, height=failure_analysis.MAX_IMAGE_SIDE + 1)
    not_a_png = base64.b64encode(b"GIF89a" + b"\x00" * 20).decode()
    signature_only = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20).decode()
    no_end = base64.b64encode(base64.b64decode(A2)[:-12]).decode()  # cut before IEND
    page = card("test_a", A1, too_tall, not_a_png, signature_only, no_end, "AAA=")  # "AAA=" isn't an image
    assert failure_analysis.case_images(page, "test_a") == ([("image/png", A1)], 5)

    monkeypatch.setattr(failure_analysis, "MAX_IMAGE_CHARS", len(A1) - 1)
    assert failure_analysis.case_images(card("test_a", A1), "test_a") == ([], 1)


def test_only_png_is_sent():
    # Even well-formed: the other types' sizes aren't checked, so Bedrock could reject them.
    wav_as_webp = base64.b64encode(b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 16).decode()
    jpeg = base64.b64encode(b"\xff\xd8\xff\xe0" + b"\x00" * 16 + b"\xff\xd9").decode()
    page = (f'<div class="test-card"><span class="test-name">test_a</span>'
            f'<img src="data:image/webp;base64,{wav_as_webp}"><img src="data:image/jpeg;base64,{jpeg}"></div>')
    assert failure_analysis.case_images(page, "test_a") == ([], 2)


def test_a_card_that_only_mentions_the_case_gives_no_screenshots():
    # test_b's traceback names test_a; test_a's screenshots are only its own card's.
    page = card("test_a", A1) + card("test_b", B1, error="setup failed after test_a left a session open")
    assert failure_analysis.case_images(page, "test_a") == ([("image/png", A1)], 0)
    assert failure_analysis.case_images(card("test_b", B1, error="see test_a"), "test_a") == ([], 0)


def test_a_cards_heading_without_its_class_gives_no_screenshots():
    page = f'<div class="test-card"><h3>test_a</h3>{img(A1)}</div>'
    assert failure_analysis.case_images(page, "test_a") == ([], 0)


def test_another_parameters_card_is_not_taken():
    assert failure_analysis.case_images(card("test_login[member]", B1), "test_login[guest]") == ([], 0)


def test_a_parametrised_case_shown_by_its_bare_name_only_when_unambiguous():
    assert failure_analysis.case_images(card("test_login", A1), "test_login[guest]") == ([("image/png", A1)], 0)
    # Guest and member both shown as "test_login": which is guest's can't be told.
    assert failure_analysis.case_images(card("test_login", A1) + card("test_login", B1), "test_login[guest]") == ([], 0)


def test_a_retried_case_uses_its_last_card():
    assert failure_analysis.case_images(card("test_a", A1) + card("test_a", A2), "test_a") == ([("image/png", A2)], 0)


def test_case_text_prefers_the_card_headed_with_the_case():
    page = card("test_a", error="error A") + card("test_b", error="error B, after test_a")
    assert "error A" in failure_analysis.case_text(page, "test_a")
    assert "error B" not in failure_analysis.case_text(page, "test_a")


def test_screenshots_are_shared_out_by_case():
    shots = [("a", ([("image/png", A1), ("image/png", A2), ("image/png", A3)], 0)),
             ("b", ([("image/png", B1)], 0)),
             ("c", ([], 0))]
    # Each case's last screenshot first; the third slot goes to a's second-to-last.
    picked = failure_analysis._pick_images(shots)
    assert [(label, data) for label, (_, data) in picked] == [("a", A2), ("a", A3), ("b", B1)]


def test_no_screenshots_picks_none():
    assert failure_analysis._pick_images([]) == []
    assert failure_analysis._pick_images([("a", ([], 2))]) == []


# ---- what Bedrock is sent ----

ANSWER = {
    "summary": "The chat page showed a login error.",
    "confidence": "high",
    "triage": "product_bug",
    "triage_reason": "Login error banner on screen.",
    "evidence": ["Screenshot shows 'Sign-in failed'"],
    "likely_causes": ["UAT sign-in outage"],
    "next_steps": ["Check UAT sign-in"],
}


class FakeBedrock:
    def __init__(self):
        self.requests = []

    def invoke_model(self, modelId, body):
        self.requests.append(json.loads(body))
        answer = {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(ANSWER)}]}
        return {"body": io.BytesIO(json.dumps(answer).encode())}


@pytest.fixture
def bedrock(monkeypatch):
    fake = FakeBedrock()
    pages = {}
    monkeypatch.setattr(failure_analysis.boto3, "client", lambda *a, **k: fake)
    monkeypatch.setattr(s3_reports, "read_text", lambda key, max_bytes, tail=False: pages[key])
    monkeypatch.setattr(s3_reports, "run_files", lambda folder: [])
    failure_analysis._cache.clear()
    return fake, pages


def test_run_analysis_sends_each_failing_cases_screenshots_labelled(bedrock):
    fake, pages = bedrock
    pages["p/e/ui_test/r1/report.html"] = card("test_a", A1, A2) + card("test_b", B1)
    result = failure_analysis.analyze_run("ctx", "p/e/ui_test/r1/report.html", ["test_a", "test_b"])
    content = fake.requests[0]["messages"][0]["content"]
    assert [block["type"] for block in content] == ["text", "image"] * 3 + ["text"]
    assert [block["text"] for block in content[:-1:2]] == ["Screenshot 1: test_a", "Screenshot 2: test_a", "Screenshot 3: test_b"]
    assert [block["source"] for block in content[1::2]] == [
        {"type": "base64", "media_type": "image/png", "data": data} for data in (A1, A2, B1)]
    # The text prompt is unchanged, last, and has no base64 in it.
    assert content[-1]["text"].startswith("=== Test Report(s) ===") and A1 not in content[-1]["text"]
    assert "3 screenshots" in result["sources"] and result["gaps"][-1].startswith("Test code")


def test_case_analysis_labels_screenshots_with_their_run(bedrock):
    fake, pages = bedrock
    pages["p/e/ui_test/r2/report.html"] = card("test_a", A2)
    pages["p/e/ui_test/r1/report.html"] = card("test_a", A1)
    failure_analysis.analyze("test_a", "ctx", ["p/e/ui_test/r2/report.html", "p/e/ui_test/r1/report.html"])
    content = fake.requests[0]["messages"][0]["content"]
    assert [block["text"] for block in content[:-1:2]] == ["Screenshot 1: test_a in r2", "Screenshot 2: test_a in r1"]


def test_without_screenshots_the_message_is_just_the_text(bedrock):
    fake, pages = bedrock
    pages["p/e/api/r1/report.html"] = card("test_a")
    result = failure_analysis.analyze_run("ctx", "p/e/api/r1/report.html", ["test_a"])
    assert isinstance(fake.requests[0]["messages"][0]["content"], str)
    assert not any("screenshot" in s for s in result["sources"])
    assert not any(g.startswith("Screenshots") for g in result["gaps"])


def test_screenshots_left_out_are_a_gap(bedrock):
    fake, pages = bedrock
    pages["p/e/ui_test/r1/report.html"] = card("test_a", A1, png(height=failure_analysis.MAX_IMAGE_SIDE + 1))
    result = failure_analysis.analyze_run("ctx", "p/e/ui_test/r1/report.html", ["test_a"])
    assert "1 screenshot" in result["sources"]
    assert "Screenshots: 1 too large or unreadable to send" in result["gaps"]


def test_prompt_says_how_to_use_screenshots():
    system, _ = failure_analysis.build_prompts("", [("a/k1.html", "err")])
    assert "Screenshots, when given, are the failing case's last captured screens" in system
    assert "don't infer what they don't show" in system

"""Smoke tests for Okta One — data-driven from testdata/smoke.csv."""

import pytest
import requests

from bot_tests.okta_one.testdata import load

_SMOKE_DATA = load("smoke")

_LONG_QUESTION = (
    "Hi, so I've been having this issue for a few days now and I wanted to just "
    "lay out everything that's going on because I think the context might matter "
    "for whoever is helping me figure this out — basically I work remotely most "
    "of the time but I'm also in the office maybe two days a week, and on the "
    "days I'm in the office I connect to the corporate wifi versus when I'm home "
    "I'm usually on my home network or sometimes tethering off my phone when the "
    "home internet is being flaky, and I've noticed that my Okta sign-in behaves "
    "differently depending on which network I'm on, like sometimes it asks me "
    "for MFA every single time I open a new browser tab even though I just "
    "verified five minutes ago on a different app, and other times it seems to "
    "remember me for what feels like a full day without asking again at all, "
    "and I'm trying to understand whether that's expected behavior tied to some "
    "kind of device trust or network trust policy, or whether it's a sign that "
    "something is actually broken with my account or my browser's cookies or "
    "maybe a VPN conflict, because I also use a company-issued VPN client that I "
    "have to turn on for certain internal tools but not others, and I'm "
    "wondering if having that VPN on or off changes how Okta perceives my "
    "device posture or IP reputation and therefore changes the authentication "
    "policy that gets applied to me, and on top of all that I recently got a "
    "new phone so I had to re-enroll my Okta Verify push notifications, and I "
    "want to make sure that re-enrollment didn't leave some kind of orphaned or "
    "duplicate device registered under my account that could be causing "
    "conflicting push prompts, because a couple of times this week I got two "
    "push notifications back to back for what I assumed was the same login "
    "attempt, and I only approved one of them but I'm now paranoid that maybe "
    "there were actually two separate sign-in attempts happening and I "
    "approved the wrong one, or that someone else might be trying to access my "
    "account from a different location, so I guess what I'm really asking, and "
    "I know this is a lot, is: first, can you tell me whether receiving "
    "duplicate push prompts in a short window is a known behavior related to "
    "network switching or session refresh rather than a security concern; "
    "second, whether changing my VPN connection status mid-session could cause "
    "Okta to challenge me again for MFA even if I was already authenticated; "
    "third, whether re-enrolling a new device in Okta Verify automatically "
    "deactivates the old device's push registration or whether I need to "
    "manually remove the old phone from my account settings to avoid it still "
    "being treated as a trusted factor; and fourth, if there's any way for me "
    "to review my own recent sign-in and authentication history myself to "
    "check for anything suspicious, or whether that's something only an admin "
    "can pull, and if it is admin-only, what information should I gather on my "
    "end before reaching out to them so I'm not wasting their time going back "
    "and forth — sorry again for how long this message is, I just wanted to "
    "make sure I gave the full picture instead of asking a bunch of separate "
    "follow-up questions one at a time."
)


@pytest.mark.smoke
class TestOktaOneSmoke:

    def test_thread_creation(self, client, report_ctx):
        thread_id = client.create_thread()
        report_ctx({"_thread_id": thread_id}, question="(create thread)")
        assert thread_id and len(thread_id) > 10

    @pytest.mark.parametrize(
        "row",
        _SMOKE_DATA,
        ids=[r["id"] for r in _SMOKE_DATA],
    )
    def test_question(self, client, report_ctx, row):
        result = client.ask(row["question"])
        report_ctx(result, question=row["question"])
        answer = result.get("final_answer", "")
        assert answer, f"[{row['id']}] Expected non-empty answer for: {row['question']}"
        assert result.get("guardrail_status") == "passed", \
            f"[{row['id']}] Guardrail not passed: {result.get('guardrail_status')}"

    def test_auth_required(self, client, report_ctx):
        resp = requests.post(
            f"{client.base_url}/api/langgraph/threads",
            json={},
            headers={"content-type": "application/json"},
        )
        report_ctx({"final_answer": f"HTTP {resp.status_code}"}, question="(unauthenticated request)")
        assert resp.status_code != 200 or "thread_id" not in resp.text

    def test_empty_message(self, client, report_ctx):
        result = {}
        try:
            result = client.ask("")
        except Exception as e:
            assert isinstance(e, requests.exceptions.HTTPError), f"incorrect error type: {e}"
        report_ctx(result, question="(empty question)")
        assert not result, "response returned"

    def test_long_message(self, client, report_ctx):
        result = client.ask(_LONG_QUESTION)
        report_ctx(result, question=_LONG_QUESTION)
        answer = result.get("final_answer", "")
        assert answer, "Expected non-empty answer for a very long input message"
        assert result.get("guardrail_status") == "passed", \
            f"Guardrail not passed: {result.get('guardrail_status')}"

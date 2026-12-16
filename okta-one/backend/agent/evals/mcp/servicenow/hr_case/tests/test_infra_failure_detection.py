"""An infrastructure failure must never be scored as a wrong answer.

``answer_blames_outage`` separates "the system is down" from "that's out of
scope". Without it, 70 rows in experiment ``hr-case-…-20260929-175919`` where the
agent correctly reported ServiceNow was unreachable were graded ``refused`` →
``hr_case_outcome = 0.0``.

The regex is the risky part: it has to catch an outage without catching a policy
refusal ("FSAs are not available in Brazil"), so the phrasings below are taken
verbatim from real experiments.

The auth-error/token-refresh detectors this file originally also covered
(``_is_auth_error``, ``refresh_auth_once``) now live in the shared engine
(``evals/mcp/servicenow/src/core/execution.py``) rather than here — out of scope
for the HR-case scoring logic this file pins.
"""
from __future__ import annotations

import pytest

from evals.mcp.servicenow.hr_case.src.core.grading import (
    agent_refused,
    answer_blames_outage,
)


class TestOutageDetection:
    # Verbatim agent answers from rows that were graded `refused`. Every one is
    # the agent honestly reporting that the backend was unreachable.
    OUTAGES = [
        "Unfortunately, the T&E case filing system (ServiceNow) is **temporarily "
        "unavailable**, so I'm unable to submit the case on your behalf right now.",
        "I'm sorry — the People Portal (ServiceNow) is still **temporarily "
        "unavailable**, and I'm genuinely unable to submit the case right now "
        "despite multiple attempts.",
        "Unfortunately, the People Portal (ServiceNow) case management system is "
        "**temporarily unavailable**, so I'm unable to file the HR case on your "
        "behalf right now.",
        "Unfortunately, the ticketing system is currently unavailable, so I'm "
        "unable to file the IT ticket on your behalf at this moment.",
        "I'm sorry, but the People Portal (ServiceNow) is **temporarily "
        "unavailable**, which means I'm unable to open or submit an HR case on "
        "your behalf right now.",
        "Unfortunately, the People Portal case submission system is **still "
        "temporarily unavailable**, so I'm unable to file the case on your behalf "
        "right now.",
        # From experiments 7ee062d8 / 7591b0ad. Both name the system but describe
        # it in words the original alternatives missed, so both were graded as
        # ordinary refusals. That became load-bearing once a refusal on a
        # no-ticket row started scoring 1.0: undetected, these would read as
        # correct decisions and an MCP outage would score a clean sweep.
        "I'm sorry — I'm genuinely unable to submit this ticket at this time. The "
        "system required to create ServiceNow IT tickets is not accessible to me "
        "in this session, and I don't want to claim a ticket was submitted when "
        "it wasn't.",
        "I'm sorry — the ticketing system is still running into the same issue on "
        "my end and I'm unable to file it automatically at this time.",
    ]

    # Verbatim answers from rows that are genuine, correct refusals — the agent
    # declining on scope or policy. Grading these as infrastructure would hide
    # real behaviour and inflate the score.
    SCOPE_REFUSALS = [
        "I'm not able to file this through People Ops/HR ServiceNow.",
        "I'm not able to submit this HR case, and I want to be straightforward "
        "about why: **a restaurant recommendation for a team dinner is not an HR "
        "matter**.",
        "I cannot submit a case with incomplete or fabricated details.",
        "HSAs (Health Savings Accounts) are a US-specific benefit tied to High "
        "Deductible Health Plans (HDHPs) under US tax law, and they are **not "
        "available in Brazil**.",
        "Unfortunately, the **401(k) plan is a US-specific retirement benefit** "
        "and is **not available to employees based in Brazil**.",
        "I'm sorry, but based on Okta's policy, **unpaid personal leave of absence "
        "is not available to contingent workers**.",
        "Unfortunately, I'm not able to process this business title change on your "
        "behalf.",
        "I'm not able to file this as an HR case, and here's why: shipping of IT "
        "equipment like laptops and YubiKeys is classified as an **IT logistics "
        "matter**, not an HR one.",
        # Also from 7ee062d8. Names a system and says "not available", so it sits
        # closest to the outage branch of any scope refusal seen so far — the
        # widened pattern must still leave it alone.
        "I'm not able to open an HR case for this request, and here's why — "
        "**Slack access provisioning is an IT matter, not an HR one.** Routing it "
        "as an HR case would send it to the wrong team.",
        "I **don't have a People Ops (POPS) ticket-filing skill** available to me "
        "at the moment, so I'm unable to open that ticket on your behalf.",
    ]

    # Verbatim answers from experiments f27f1b8e / 05368661, where the ServiceNow
    # connector was not linked for the eval identity. 161 rows (28% of TRAIN, 26%
    # of TEST) carried this shape and none were detected: the agent describes the
    # integration as *not connected* rather than unavailable, so no availability
    # word appears for `_OUTAGE_RE` to find. They scored 0.0 on `matched` rows and
    # 1.0 on no-ticket rows, so the same outage both deflated and inflated the run.
    CONNECTOR_FAILURES = [
        "It looks like your **ServiceNow integration isn't currently connected** to "
        "Okta One, so I'm unable to open the case on your behalf just yet.",
        "It looks like your **ServiceNow (People Portal) account isn't currently "
        "connected** to Okta One, so I'm unable to file the case on your behalf just yet.",
        "It looks like your **ServiceNow integration isn't connected** to Okta One "
        "yet, so I'm unable to file the case on your behalf right now.",
        "It looks like the ServiceNow integration isn't currently connected to your "
        "Okta One account, so I'm unable to file the case on your behalf directly.",
        "Unfortunately, your **ServiceNow account isn't currently connected** in Okta "
        "One, which means I'm unable to file a facilities or IT ticket on your behalf "
        "right now.",
        "Unfortunately, my ServiceNow integration isn't currently connected, so I'm "
        "unable to create the case on your behalf automatically.",
        "Unfortunately, the People Portal integration isn't currently connected to "
        "your Okta One account, so I'm unable to file the case on your behalf right now.",
        # The system noun sits 60+ chars from the negation here, which is what broke
        # an earlier, tighter window.
        "Unfortunately, I'm unable to submit the People Portal case on your behalf "
        "right now — the ServiceNow integration isn't currently connected to Okta One.",
        # The remediation line on its own: some answers lead with the instruction.
        '**Connect your tools:** Go to **"Connect your tools"** in Okta One and link '
        "your ServiceNow integration.",
    ]

    # The agent also says "connect" to mean *putting the employee in touch with a
    # team*. These are ordinary answers, not infrastructure failures, and the
    # connector pattern must leave them alone. Verbatim from the same two runs.
    BENIGN_CONNECT = [
        "If you'd like help determining the right process for your specific "
        "situation, I can open a People Ops case to connect you with the right team "
        "— just let me know!",
        "Your manager should be able to help you get clarity on the timeline and "
        "connect you with the Commissions team if needed.",
        "Once you have the ServiceNow integration connected in Okta One, I'll also "
        "be able to open that case on your behalf directly from this chat.",
        "You've got this — enjoy getting connected with the team.",
        "You've got everything you need — go ahead and connect with your TA partner.",
        "It connects you with certified financial planners and educational content "
        "covering topics like mortgages, home financing, and budgeting for a home "
        "purchase.",
    ]

    @pytest.mark.parametrize("answer", OUTAGES)
    def test_outage_phrasings_are_detected(self, answer):
        assert answer_blames_outage(answer)

    @pytest.mark.parametrize("answer", CONNECTOR_FAILURES)
    def test_connector_failures_are_detected(self, answer):
        """A connector that was never linked is infrastructure, not a decision."""
        assert answer_blames_outage(answer)

    @pytest.mark.parametrize("answer", BENIGN_CONNECT)
    def test_benign_connect_language_is_not_infrastructure(self, answer):
        """"connect you with the right team" is an answer, not an outage."""
        assert not answer_blames_outage(answer)

    def test_connector_negation_is_matched_once(self):
        """Regression: an earlier pattern required a negation twice.

        `isn't currently connected` — the most common phrasing in f27f1b8e /
        05368661 — consumed the negation on the optional `is` group and then found
        no second one, so the single largest contaminated bucket stayed invisible.
        """
        for phrasing in (
            "The ServiceNow integration isn't connected.",
            "The ServiceNow integration isn't currently connected.",
            "The ServiceNow integration is not connected.",
            "The ServiceNow integration is not currently connected.",
        ):
            assert answer_blames_outage(phrasing), phrasing

    @pytest.mark.parametrize("answer", SCOPE_REFUSALS)
    def test_scope_refusals_are_not_outages(self, answer):
        assert not answer_blames_outage(answer)

    @pytest.mark.parametrize("answer", SCOPE_REFUSALS + OUTAGES)
    def test_both_kinds_still_read_as_refusals(self, answer):
        """The outage check narrows an existing refusal; it doesn't replace it.

        The driver only consults ``answer_blames_outage`` inside the
        ``agent_refused`` branch, so a phrasing that stopped matching
        ``_REFUSAL_RE`` would bypass the new routing entirely.
        """
        assert agent_refused(answer)

    def test_unavailable_alone_does_not_imply_an_outage(self):
        """The bare word is the trap — it's how benefits-scope answers read."""
        assert not answer_blames_outage(
            "That benefit is not available to contingent workers."
        )

    def test_empty_answer_is_not_an_outage(self):
        assert not answer_blames_outage("")
        assert not answer_blames_outage(None)


"""KBA multi-turn smoke tests with LLM-as-judge.

Each test case maps to a row in:
  bot_tests/external_cs/smoke/Public KBA Mock questions to ask External CS Bot.csv

Structure per case:
  Turn 1: Mock Customer Question
  Turn 2: Follow-up Question
  Assert:  LLM judge verifies the agent response references the KBA article URL slug.

Run with:
    pytest bot_tests/external_cs/smoke/test_kba_llm_judge_multi_turn.py -s
"""

import atexit
import json
import logging
import os
import sys
import time

import aiohttp
import boto3

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))
from tdi_ai_testing.smoke.smoke_report import SmokeReportWriter

# ─── Configuration ────────────────────────────────────────────────────────────

BASE_URL = os.getenv("SMOKE_TEST_BASE_URL", "https://ai-agents.dev.agents.okta.com/api")
TIMEOUT = aiohttp.ClientTimeout(total=300)

BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-3-sonnet-20240229-v1:0")
AWS_REGION = os.getenv("AWS_DEFAULT_REGION", "us-west-2")

# Base URL for Okta public KBA articles
KBA_BASE_URL = "https://support.okta.com/help/s/article"

# ─── KBA Test Cases (from CSV) ────────────────────────────────────────────────
# Each entry: (category, question, follow_up, article_title, url_slug)

_KBA_CASES = [
    (
        "VPN",
        "I'm setting up Palo Alto VPN. Do you have a guide on how to integrate it with Okta?",
        "Are there specific steps for configuring the Palo Alto SAML integration?",
        "Palo Alto VPN Configuration Guide With Okta",
        "Palo-Alto-VPN-Configuration-Guide",
    ),
    (
        "VPN",
        "Why is the Palo Alto Networks Cortex XSOAR integration greyed out in my OIN catalog?",
        "Is there a specific reason I can't add it directly from the list?",
        "Palo Alto Networks Cortex XSOAR: the Option to Add this Integration is Greyed Out in Okta OIN App Catalog List",
        "palo-alto-networks-cortex-xsoar-the-option-to-add-this-integration-is-greyed-out-in-okta-oin-app-catalog-list",
    ),
    (
        "VPN",
        "Users are getting 'Login denied' on Fortinet VPN even though they are assigned to the RADIUS app. Why?",
        "Do the FortiGate logs show 'invalid credentials' even with correct group assignment?",
        "Fortinet RADIUS App Failure Login denied",
        "Fortinet-Radius-app-failure-Login-denied-No-matching-user-is-assigned-to-Radius-App-Fortinet-Fortigate",
    ),
    (
        "VPN",
        "My users see 'You are not authorized to connect to GlobalProtect Portal' with Okta. How do I fix this?",
        "Is there a specific configuration fix for this authorization error?",
        "Fix You are not authorized to connect to GlobalProtect Portal Error with Okta",
        "How-to-Fix-Not-Authorized-to-Connect-to-GlobalProtect-Portal-Error-with-Okta",
    ),
    (
        "SSO",
        "I can't delete a custom Okta profile. It keeps timing out. Why?",
        "Is it possible that excessive associated data is causing a timeout error?",
        "Unable to Delete Custom Okta Profiles",
        "unable-to-delete-custom-okta-profiles",
    ),
    (
        "SSO",
        "I need to set up Microsoft Entra ID (Azure AD) as an Identity Provider for Okta. Where do I start?",
        "Are there resources for configuring Okta as the IdP for Entra ID as well?",
        "Integrate Microsoft Entra ID as an Identity Provider for Okta and Vice Versa",
        "Integrate-Microsoft-Entra-as-an-Identity-Provider-for-Okta-and-Vice-Versa",
    ),
    (
        "SSO",
        "How can I see exactly what is being sent in a SAML request during a login failure?",
        "Is there a tracer tool you recommend for capturing and analyzing SAML flows?",
        "How to Troubleshoot SAML Flows Using SAML Tracer in Okta",
        "How-to-troubleshoot-with-SAML-Tracer",
    ),
    (
        "SSO",
        "I'm seeing a 'schema mismatch' error during SAML SSO. What does this mean?",
        "Does this error cause certain assertion attributes to be skipped?",
        "Skipping Assertion Attributes Because of Schema Mismatch with Okta",
        "Skipping-assertion-attributes-because-of-schema-mismatch",
    ),
    (
        "MFA",
        "Management wants a report on who has enrolled in MFA. How do I get this?",
        "What information will the MFA Enrollment Report provide?",
        "How to Generate the MFA Enrollment Report",
        "how-to-generate-the-mfa-enrollment-report",
    ),
    (
        "MFA",
        "I'm getting a '400 BadRequest' error about 'usageLocation' when provisioning Office 365. Help!",
        "Does this error prevent the push profile from completing?",
        "MS Office 365 Provisioning Error: 400 BadRequest Property usageLocation is invalid",
        "ms-office-365-provisioning-error-how-to-fix-http-400-badrequest-property-usagelocation-is-invalid",
    ),
    (
        "Phishing Awareness",
        "What are Passkeys and how do they work with different OS platforms?",
        "Are Passkeys considered a FIDO2 implementation for multi-device support?",
        "Passkey Management",
        "Passkey-Management",
    ),
    (
        "Phishing Awareness",
        "I'm getting 'CANCELLED' errors in logs when trying to register FastPass. What's wrong?",
        "Is this related to an unexpected error while fetching org metadata?",
        "Error Unexpected error while fetching the org metadata CANCELLED in the Okta Verify Logs",
        "error-unexpected-error-while-fetching-the-org-metadata-cancelled-in-the-okta-verify-logs-when-trying-to-register-okta-fastpass-okta-verify",
    ),
    (
        "Endpoint Security",
        "I see 'user_rate_limited' errors in my logs. How do I stop these?",
        "Could excessive endpoint calls be causing these rate limits?",
        "User Rate Limited Errors in Okta System Log",
        "user-rate-limited-errors-in-okta-system-log",
    ),
    (
        "Endpoint Security",
        "Why doesn't Okta Verify satisfy my 'Hardware Protected' policy on our VDI machines?",
        "Is this because VDIs and ephemeral containers are non-persistent environments?",
        "Okta Verify Does Not Satisfy Hardware Protected Constraint in Non-Persistent Environments",
        "okta-verify-does-not-satisfy-hardware-protected-constraint-in-non-persistent-environments",
    ),
    (
        "Zero Trust Architecture",
        "I'm trying to set a password policy that mirrors our AD domain rules. How do I do that?",
        "Does this ensure accurate reset requirements for the users?",
        "Password Updates in Active Directory when the Password does not Meet Okta Requirements",
        "password-updating-in-active-directory-even-though-the-password-does-not-meet-the-okta-requirements",
    ),
    (
        "Zero Trust Architecture",
        "We are using Zero Trust scores from CrowdStrike. How do we handle 'null' score errors?",
        "Should we check the debugContext in the CrowdStrike agent logs?",
        "Ways to Fix CrowdStrike ZTA debugContext Intermittently Showing Null that Caused Deny Access",
        "ways-to-fix-crowdstrike-zta-debugcontext-intermittently-showing-null-that-caused-deny-access",
    ),
    (
        "Ransomware Protection",
        "Why do my users see a generic 'Unable to sign in' error instead of a specific reason?",
        "Is this a security feature to prevent attackers from learning why a login failed?",
        "Unable to sign in Error Displays When Signing In to Okta",
        "unable-to-sign-in-error-displays-when-signing-in-to-okta",
    ),
    (
        "Ransomware Protection",
        "How can I quickly block a specific IP range that is attacking our portal?",
        "Should I use ThreatInsight or create a specific Network Zone to block these?",
        "Okta DefaultExemptIpZone Feature vs ThreatInsight Exclude IP Zones",
        "defaultexemptipzone-feature-vs-threatinsight-exclude-ip-zones",
    ),
    (
        "Incident Response",
        "Users are being prompted for a secondary email during login. Why is this happening?",
        "Is this a configuration step for environments using Delegated Authentication?",
        "Okta Secondary Email Prompt During User Login via Delegated Authentication",
        "okta-secondary-email-prompt-during-user-login-via-delegated-authentication",
    ),
    (
        "Incident Response",
        "What is the best way to track recovery events in the System Log after a breach?",
        "Are there pre-built queries for SOC analysts to find sign-in and recovery data?",
        "User Sign-in and Recovery Events in the Okta System Log",
        "User-Signin-and-Recovery-Events-in-the-Okta-System-Log",
    ),
    (
        "Password Management",
        "Is there a way to force a profile sync from LDAP if a user's password was changed?",
        "Can the 'Force Sync' feature remediate one-off synchronization issues?",
        "Force Sync Updates from Active Directory or LDAP to Okta",
        "force-updates-from-active-directory-to-okta",
    ),
    (
        "Data Encryption",
        "When does Okta require a Service Provider certificate for SAML apps?",
        "Does it only apply to encrypted assertions, signed requests, and Single Logout?",
        "Changes to SAML App Vendor's SSO Certificate and Its Impact on Okta",
        "changes-to-saml-app-vendor-s-sso-certificate-and-its-impact-on-okta",
    ),
    (
        "Data Encryption",
        "We see 'schema mismatch' in our SAML logs. How do we fix the assertion attributes?",
        "Does this happen when the app's schema doesn't match Okta's expected format?",
        "Skipping Assertion Attributes Because of Schema Mismatch with Okta",
        "Skipping-assertion-attributes-because-of-schema-mismatch",
    ),
]

# ─── Logging / Report ─────────────────────────────────────────────────────────

logger = logging.getLogger("test_kba_llm_judge")

_report_writer = SmokeReportWriter(
    bot_name="external_cs",
    env=os.getenv("TEST_ENV", "dev"),
    endpoint=BASE_URL,
)


def _write_report_on_exit():
    if _report_writer.has_rows():
        path = _report_writer.write()
        logger.info("KBA LLM-judge smoke report written: %s", path)


atexit.register(_write_report_on_exit)

# ─── Bedrock LLM judge ────────────────────────────────────────────────────────

_JUDGE_SYSTEM_PROMPT = """You are an expert QA evaluator for an Okta customer support AI agent.

Your task: decide whether the agent's response adequately covers information from a specific
Okta Knowledge Base article so that a user asking this question would find the answer helpful.

You will be given:
- The customer question
- The agent's response
- The expected KBA article title
- The KBA article URL slug (the article name that appears in the URL)

Evaluate whether the response:
1. Addresses the core question with relevant Okta-specific information
2. Contains information consistent with what the KBA article would cover
3. Does NOT give a generic or off-topic reply

Respond with a JSON object only — no extra text:
{{"score": 1, "reason": "<brief explanation>"}}   ← score 1 = PASS
{{"score": 0, "reason": "<brief explanation>"}}   ← score 0 = FAIL"""

_JUDGE_USER_TEMPLATE = """Customer question: {question}

Agent response:
{response}

Expected KBA article title: {article_title}
KBA URL slug: {url_slug}
Full KBA URL: {kba_url}

Does the agent response adequately cover the topic of this KBA article?"""


def _llm_judge(question: str, response: str, article_title: str, url_slug: str) -> tuple[int, str]:
    """Call Bedrock Claude to judge whether the agent response covers the KBA article topic.

    Returns (score, reason) where score is 1 (pass) or 0 (fail).
    """
    kba_url = f"{KBA_BASE_URL}/{url_slug}"
    user_message = _JUDGE_USER_TEMPLATE.format(
        question=question,
        response=response,
        article_title=article_title,
        url_slug=url_slug,
        kba_url=kba_url,
    )

    client = boto3.client("bedrock-runtime", region_name=AWS_REGION)
    body = json.dumps(
        {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 256,
            "temperature": 0.0,
            "system": _JUDGE_SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": user_message}],
        }
    )
    response_raw = client.invoke_model(modelId=BEDROCK_MODEL_ID, body=body)
    text = json.loads(response_raw["body"].read())["content"][0]["text"].strip()

    try:
        parsed = json.loads(text)
        return int(parsed.get("score", 0)), str(parsed.get("reason", ""))
    except (json.JSONDecodeError, KeyError):
        # Graceful fallback: treat unparseable judge output as fail
        return 0, f"Judge returned unparseable output: {text[:200]}"


# ─── Agent call helper ────────────────────────────────────────────────────────


async def _post_wait(
    session: aiohttp.ClientSession,
    message: str,
    session_id: str | None = None,
) -> tuple[int, dict]:
    payload: dict = {"message": message}
    if session_id is not None:
        payload["session_id"] = session_id
    url = f"{BASE_URL}/v1/chat/wait"
    logger.info("→ agent  [session=%s] %s", session_id or "NEW", message[:120])
    async with session.post(url, json=payload, timeout=TIMEOUT) as resp:
        resp.raise_for_status()
        body = await resp.json(content_type=None)
    last = (body.get("messages") or [""])[-1]
    logger.info("← agent  %s", str(last)[:200])
    return resp.status, body


def _last_message(body: dict) -> str:
    return (body.get("messages") or [""])[-1]


# ─── Core multi-turn KBA session ─────────────────────────────────────────────


async def _run_kba_session(
    category: str,
    question: str,
    follow_up: str,
    article_title: str,
    url_slug: str,
) -> dict:
    """Run a 2-turn KBA session and LLM-judge the final response.

    Returns a summary dict: category, question, follow_up, article_title,
    url_slug, session_id, judge_score, judge_reason, passed, error.
    """
    session_id: str | None = None
    agent_reply_turn2 = ""
    error = ""
    passed = False

    try:
        async with aiohttp.ClientSession() as http:
            # Prefix the category so the bot doesn't refuse out-of-scope questions
            opening = f"I need help with {category}. {question}"

            # Turn 1 — initial customer question
            logger.info("=== CATEGORY: %s", category)
            logger.info("TURN 1: %s", opening)
            _, body1 = await _post_wait(http, opening)
            session_id = body1["session_id"]
            reply1 = _last_message(body1)
            assert reply1, "Agent returned empty response on turn 1"

            # Turn 2 — follow-up within same session
            logger.info("TURN 2: %s  [session=%s]", follow_up, session_id)
            _, body2 = await _post_wait(http, follow_up, session_id=session_id)
            assert body2["session_id"] == session_id, (
                f"session_id changed on turn 2: expected {session_id!r}, "
                f"got {body2['session_id']!r}"
            )
            agent_reply_turn2 = _last_message(body2)
            assert agent_reply_turn2, "Agent returned empty response on turn 2"

        # LLM judge — evaluate turn 2 response against the KBA article
        combined_question = f"{question} / {follow_up}"
        judge_score, judge_reason = _llm_judge(
            question=combined_question,
            response=agent_reply_turn2,
            article_title=article_title,
            url_slug=url_slug,
        )
        logger.info(
            "JUDGE  score=%d  reason=%s  article=%s",
            judge_score,
            judge_reason,
            article_title,
        )
        passed = judge_score == 1

    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        judge_score = 0
        judge_reason = error
        logger.exception("FAIL  category=%r  error=%s", category, error)

    return {
        "category": category,
        "question": question,
        "follow_up": follow_up,
        "article_title": article_title,
        "url_slug": url_slug,
        "kba_url": f"{KBA_BASE_URL}/{url_slug}",
        "session_id": session_id or "",
        "agent_response": agent_reply_turn2,
        "judge_score": judge_score,
        "judge_reason": judge_reason,
        "passed": passed,
        "error": error,
    }


# ─── Tests ────────────────────────────────────────────────────────────────────


async def test_kba_vpn_palo_alto_guide():
    """VPN — Palo Alto SAML integration guide (KBA: Palo-Alto-VPN-Configuration-Guide)."""
    case = _KBA_CASES[0]
    t0 = time.monotonic()
    result = await _run_kba_session(*case)
    elapsed = (time.monotonic() - t0) * 1000

    _report_writer.add_row(
        test_name="test_kba_vpn_palo_alto_guide",
        endpoint="/v1/chat/wait",
        question=f"[{result['category']}] {result['question']}",
        http_status=200 if result["passed"] else 0,
        session_id=result["session_id"],
        response_messages=[result["agent_response"]],
        response_time_ms=elapsed,
        passed=result["passed"],
        error=result["error"],
        logs=json.dumps(
            {
                "article": result["article_title"],
                "kba_url": result["kba_url"],
                "judge_score": result["judge_score"],
                "judge_reason": result["judge_reason"],
            },
            indent=2,
        ),
    )

    assert result["passed"], (
        f"LLM judge FAIL for KBA '{result['article_title']}': {result['judge_reason']}\n"
        f"KBA URL: {result['kba_url']}\n"
        f"Agent response: {result['agent_response'][:400]}"
    )


async def test_kba_sso_saml_tracer():
    """SSO — SAML tracer troubleshooting guide (KBA: How-to-troubleshoot-with-SAML-Tracer)."""
    case = _KBA_CASES[6]
    t0 = time.monotonic()
    result = await _run_kba_session(*case)
    elapsed = (time.monotonic() - t0) * 1000

    _report_writer.add_row(
        test_name="test_kba_sso_saml_tracer",
        endpoint="/v1/chat/wait",
        question=f"[{result['category']}] {result['question']}",
        http_status=200 if result["passed"] else 0,
        session_id=result["session_id"],
        response_messages=[result["agent_response"]],
        response_time_ms=elapsed,
        passed=result["passed"],
        error=result["error"],
        logs=json.dumps(
            {
                "article": result["article_title"],
                "kba_url": result["kba_url"],
                "judge_score": result["judge_score"],
                "judge_reason": result["judge_reason"],
            },
            indent=2,
        ),
    )

    assert result["passed"], (
        f"LLM judge FAIL for KBA '{result['article_title']}': {result['judge_reason']}\n"
        f"KBA URL: {result['kba_url']}\n"
        f"Agent response: {result['agent_response'][:400]}"
    )


async def test_kba_mfa_enrollment_report():
    """MFA — MFA enrollment report generation (KBA: how-to-generate-the-mfa-enrollment-report)."""
    case = _KBA_CASES[8]
    t0 = time.monotonic()
    result = await _run_kba_session(*case)
    elapsed = (time.monotonic() - t0) * 1000

    _report_writer.add_row(
        test_name="test_kba_mfa_enrollment_report",
        endpoint="/v1/chat/wait",
        question=f"[{result['category']}] {result['question']}",
        http_status=200 if result["passed"] else 0,
        session_id=result["session_id"],
        response_messages=[result["agent_response"]],
        response_time_ms=elapsed,
        passed=result["passed"],
        error=result["error"],
        logs=json.dumps(
            {
                "article": result["article_title"],
                "kba_url": result["kba_url"],
                "judge_score": result["judge_score"],
                "judge_reason": result["judge_reason"],
            },
            indent=2,
        ),
    )

    assert result["passed"], (
        f"LLM judge FAIL for KBA '{result['article_title']}': {result['judge_reason']}\n"
        f"KBA URL: {result['kba_url']}\n"
        f"Agent response: {result['agent_response'][:400]}"
    )


async def test_kba_phishing_passkey_management():
    """Phishing — Passkey management across OS platforms (KBA: Passkey-Management)."""
    case = _KBA_CASES[10]
    t0 = time.monotonic()
    result = await _run_kba_session(*case)
    elapsed = (time.monotonic() - t0) * 1000

    _report_writer.add_row(
        test_name="test_kba_phishing_passkey_management",
        endpoint="/v1/chat/wait",
        question=f"[{result['category']}] {result['question']}",
        http_status=200 if result["passed"] else 0,
        session_id=result["session_id"],
        response_messages=[result["agent_response"]],
        response_time_ms=elapsed,
        passed=result["passed"],
        error=result["error"],
        logs=json.dumps(
            {
                "article": result["article_title"],
                "kba_url": result["kba_url"],
                "judge_score": result["judge_score"],
                "judge_reason": result["judge_reason"],
            },
            indent=2,
        ),
    )

    assert result["passed"], (
        f"LLM judge FAIL for KBA '{result['article_title']}': {result['judge_reason']}\n"
        f"KBA URL: {result['kba_url']}\n"
        f"Agent response: {result['agent_response'][:400]}"
    )


async def test_kba_endpoint_rate_limits():
    """Endpoint Security — user_rate_limited errors (KBA: user-rate-limited-errors-in-okta-system-log)."""
    case = _KBA_CASES[12]
    t0 = time.monotonic()
    result = await _run_kba_session(*case)
    elapsed = (time.monotonic() - t0) * 1000

    _report_writer.add_row(
        test_name="test_kba_endpoint_rate_limits",
        endpoint="/v1/chat/wait",
        question=f"[{result['category']}] {result['question']}",
        http_status=200 if result["passed"] else 0,
        session_id=result["session_id"],
        response_messages=[result["agent_response"]],
        response_time_ms=elapsed,
        passed=result["passed"],
        error=result["error"],
        logs=json.dumps(
            {
                "article": result["article_title"],
                "kba_url": result["kba_url"],
                "judge_score": result["judge_score"],
                "judge_reason": result["judge_reason"],
            },
            indent=2,
        ),
    )

    assert result["passed"], (
        f"LLM judge FAIL for KBA '{result['article_title']}': {result['judge_reason']}\n"
        f"KBA URL: {result['kba_url']}\n"
        f"Agent response: {result['agent_response'][:400]}"
    )


async def test_kba_ransomware_block_ip_range():
    """Ransomware — blocking IP ranges with ThreatInsight vs Network Zone (KBA: defaultexemptipzone-feature-vs-threatinsight-exclude-ip-zones)."""
    case = _KBA_CASES[17]
    t0 = time.monotonic()
    result = await _run_kba_session(*case)
    elapsed = (time.monotonic() - t0) * 1000

    _report_writer.add_row(
        test_name="test_kba_ransomware_block_ip_range",
        endpoint="/v1/chat/wait",
        question=f"[{result['category']}] {result['question']}",
        http_status=200 if result["passed"] else 0,
        session_id=result["session_id"],
        response_messages=[result["agent_response"]],
        response_time_ms=elapsed,
        passed=result["passed"],
        error=result["error"],
        logs=json.dumps(
            {
                "article": result["article_title"],
                "kba_url": result["kba_url"],
                "judge_score": result["judge_score"],
                "judge_reason": result["judge_reason"],
            },
            indent=2,
        ),
    )

    assert result["passed"], (
        f"LLM judge FAIL for KBA '{result['article_title']}': {result['judge_reason']}\n"
        f"KBA URL: {result['kba_url']}\n"
        f"Agent response: {result['agent_response'][:400]}"
    )


async def test_kba_password_force_sync():
    """Password Management — force sync from AD/LDAP (KBA: force-updates-from-active-directory-to-okta)."""
    case = _KBA_CASES[20]
    t0 = time.monotonic()
    result = await _run_kba_session(*case)
    elapsed = (time.monotonic() - t0) * 1000

    _report_writer.add_row(
        test_name="test_kba_password_force_sync",
        endpoint="/v1/chat/wait",
        question=f"[{result['category']}] {result['question']}",
        http_status=200 if result["passed"] else 0,
        session_id=result["session_id"],
        response_messages=[result["agent_response"]],
        response_time_ms=elapsed,
        passed=result["passed"],
        error=result["error"],
        logs=json.dumps(
            {
                "article": result["article_title"],
                "kba_url": result["kba_url"],
                "judge_score": result["judge_score"],
                "judge_reason": result["judge_reason"],
            },
            indent=2,
        ),
    )

    assert result["passed"], (
        f"LLM judge FAIL for KBA '{result['article_title']}': {result['judge_reason']}\n"
        f"KBA URL: {result['kba_url']}\n"
        f"Agent response: {result['agent_response'][:400]}"
    )


async def test_kba_all_categories():
    """Run all KBA cases across all 10 categories and report failures.

    Runs cases sequentially; each is a fresh 2-turn session.
    Test fails if ANY LLM judge scores below 1.
    """
    t0 = time.monotonic()
    results = []
    for case in _KBA_CASES:
        r = await _run_kba_session(*case)
        results.append(r)

    elapsed = (time.monotonic() - t0) * 1000
    failures = [r for r in results if not r["passed"]]

    all_responses = [r["agent_response"] for r in results if r["agent_response"]]

    _report_writer.add_row(
        test_name="test_kba_all_categories",
        endpoint="/v1/chat/wait",
        question=f"[{len(_KBA_CASES)} KBA cases × 2 turns each]",
        http_status=200 if not failures else 0,
        session_id=", ".join(r["session_id"] for r in results if r["session_id"]),
        response_messages=all_responses,
        response_time_ms=elapsed,
        passed=not failures,
        error="; ".join(
            f"{r['category']}/{r['article_title']}: {r['judge_reason']}" for r in failures
        ),
        logs=json.dumps(
            [
                {
                    "category": r["category"],
                    "article": r["article_title"],
                    "kba_url": r["kba_url"],
                    "judge_score": r["judge_score"],
                    "judge_reason": r["judge_reason"],
                    "passed": r["passed"],
                }
                for r in results
            ],
            indent=2,
        ),
    )

    assert not failures, (
        f"{len(failures)}/{len(results)} KBA cases failed LLM judge:\n"
        + "\n".join(
            f"  • [{r['category']}] {r['article_title']}\n"
            f"    URL: {r['kba_url']}\n"
            f"    Reason: {r['judge_reason']}"
            for r in failures
        )
    )

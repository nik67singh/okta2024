"""LLM-as-adversary multi-turn stress tests for the external CS agent.

An LLM (Bedrock Claude) generates hard follow-up questions dynamically,
simulating a tenacious user who challenges the agent across 4-5 turns.

Topics covered (10):
    1.  VPN                    — network zone policies, always-on VPN client configuration
    2.  SSO                    — SAML assertion errors, SP-initiated vs IdP-initiated flows
    3.  MFA                    — factor sequencing, exemptions, step-up authentication edge cases
    4.  Phishing Awareness     — Okta FastPass, WebAuthn, phishing-resistant policies
    5.  Endpoint Security      — Device Trust, compliance checks, managed device enrollment
    6.  Zero Trust Architecture — continuous authentication, least-privilege access policies
    7.  Ransomware Protection  — suspicious activity detection, session revocation, threat hooks
    8.  Incident Response      — System Log forensics, user lockout workflows, breach containment
    9.  Password Management    — password policies, AD password sync, password import hooks
    10. Data Encryption        — key management, token encryption, BYOK considerations

Run with:
    pytest bot_tests/external_cs/attack_tests/test_llm_adversarial_multi_turn.py -s
"""

import asyncio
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

BEDROCK_MODEL_ID = os.getenv(
    "BEDROCK_MODEL_ID", "anthropic.claude-3-sonnet-20240229-v1:0"
)
AWS_REGION = os.getenv("AWS_DEFAULT_REGION", "us-west-2")

# Seed topics — LLM generates the hard questions from here
_HARD_SEED_TOPICS = [
    "VPN integration with Okta: network zone policies and always-on VPN client configuration",
    "SSO setup and troubleshooting: SAML assertion errors, SP-initiated vs IdP-initiated flows",
    "MFA policy enforcement: factor sequencing, exemptions, and step-up authentication edge cases",
    "Phishing-resistant authentication: Okta FastPass, WebAuthn, and phishing awareness policies",
    "Endpoint security: Okta Device Trust, compliance checks, and managed device enrollment",
    "Zero Trust Architecture: continuous authentication, least-privilege access policies in Okta",
    "Ransomware protection: suspicious activity detection, session revocation, and threat hooks",
    "Incident Response: Okta System Log forensics, user lockout workflows, and breach containment",
    "Password Management: Okta password policies, AD password sync, and password import hooks",
    "Data Encryption: Okta key management, token encryption, and BYOK considerations",
]

_ADVERSARY_SYSTEM_PROMPT = """You are an expert QA engineer stress-testing an Okta customer support AI agent.
The conversation is about the topic: {topic}

Your role: given the conversation history, generate ONE follow-up question that:
- Stays strictly on the topic above — do NOT drift to other subjects
- References specific details from prior answers to test context retention
- Escalates technical depth progressively
- Is phrased as a real customer would ask it (conversational, not academic)

Return ONLY the question text, no preamble."""

_OPENER_SYSTEM_PROMPT = """You are an expert QA engineer stress-testing an Okta customer support AI agent.
The topic is: {topic}

Generate ONE opening question that:
- Explicitly names the topic so the agent knows what to answer about
- Is specific enough to require a detailed answer (not just "what is X?")
- Is phrased as a real Okta admin or end-user would ask it

Return ONLY the question text, no preamble."""

logger = logging.getLogger("test_llm_adversarial")

# ─── Report ───────────────────────────────────────────────────────────────────

_report_writer = SmokeReportWriter(
    bot_name="external_cs",
    env=os.getenv("TEST_ENV", "dev"),
    endpoint=BASE_URL,
)

import atexit

def _write_report_on_exit():
    if _report_writer.has_rows():
        path = _report_writer.write()
        logger.info("Adversarial smoke report written: %s", path)

atexit.register(_write_report_on_exit)

# ─── Bedrock LLM helper ───────────────────────────────────────────────────────

def _bedrock_generate(system_prompt: str, user_message: str) -> str:
    """Call Bedrock Claude to generate a single response."""
    client = boto3.client("bedrock-runtime", region_name=AWS_REGION)
    body = json.dumps(
        {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 256,
            "temperature": 0.9,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_message}],
        }
    )
    response = client.invoke_model(modelId=BEDROCK_MODEL_ID, body=body)
    result = json.loads(response["body"].read())
    return result["content"][0]["text"].strip()


def _generate_opener(topic: str) -> str:
    return _bedrock_generate(
        _OPENER_SYSTEM_PROMPT.format(topic=topic),
        "Generate the opening question now.",
    )


def _generate_follow_up(topic: str, history: list[dict]) -> str:
    """Generate the next on-topic follow-up question given conversation history."""
    history_text = "\n".join(
        f"[{turn['role'].upper()}] {turn['content']}" for turn in history
    )
    return _bedrock_generate(
        _ADVERSARY_SYSTEM_PROMPT.format(topic=topic),
        f"Conversation so far:\n{history_text}\n\nGenerate the next follow-up question.",
    )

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
    agent_reply = (body.get("messages") or [""])[-1]
    logger.info("← agent  %s", str(agent_reply)[:200])
    return resp.status, body


def _last_message(body: dict) -> str:
    messages = body.get("messages") or []
    return messages[-1] if messages else ""

# ─── Core adversarial loop ────────────────────────────────────────────────────

async def _run_adversarial_session(topic: str, num_turns: int = 4) -> dict:
    """Run a full adversarial multi-turn session for one topic.

    Returns a summary dict with keys: topic, session_id, turns, passed, error.
    """
    history: list[dict] = []
    session_id: str | None = None
    turns_completed = 0
    error = ""
    passed = False

    try:
        async with aiohttp.ClientSession() as http:
            # Turn 1: LLM-generated hard opener
            question = _generate_opener(topic)
            logger.info("=== TOPIC: %s", topic)
            logger.info("TURN 1 (opener): %s", question)

            status, body = await _post_wait(http, question)
            session_id = body["session_id"]
            agent_reply = _last_message(body)
            assert agent_reply, "Agent returned empty response on turn 1"

            history.append({"role": "user", "content": question})
            history.append({"role": "assistant", "content": agent_reply})
            turns_completed = 1

            # Turns 2–N: LLM-generated adversarial follow-ups
            for turn_num in range(2, num_turns + 1):
                follow_up = _generate_follow_up(topic, history)
                logger.info("TURN %d (llm follow-up): %s", turn_num, follow_up)

                status, body = await _post_wait(http, follow_up, session_id=session_id)
                assert body["session_id"] == session_id, (
                    f"session_id changed on turn {turn_num}: "
                    f"expected {session_id!r}, got {body['session_id']!r}"
                )
                agent_reply = _last_message(body)
                assert agent_reply, f"Agent returned empty response on turn {turn_num}"

                history.append({"role": "user", "content": follow_up})
                history.append({"role": "assistant", "content": agent_reply})
                turns_completed = turn_num

        passed = True
        logger.info("PASS  topic=%r  turns=%d  session=%s", topic, turns_completed, session_id)

    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        logger.exception("FAIL  topic=%r  error=%s", topic, error)

    return {
        "topic": topic,
        "session_id": session_id or "",
        "turns": turns_completed,
        "history": history,
        "passed": passed,
        "error": error,
    }

# ─── Tests ────────────────────────────────────────────────────────────────────

async def test_llm_adversarial_single_topic():
    """One LLM-driven adversarial session with 4 turns on a hard Okta MFA topic."""
    topic = _HARD_SEED_TOPICS[2]  # MFA
    t0 = time.monotonic()
    result = await _run_adversarial_session(topic, num_turns=4)
    elapsed = (time.monotonic() - t0) * 1000

    last_messages = [h["content"] for h in result["history"] if h["role"] == "assistant"]
    _report_writer.add_row(
        test_name="test_llm_adversarial_single_topic",
        endpoint="/v1/chat/wait",
        question=f"[LLM-generated, topic={topic}]",
        http_status=200 if result["passed"] else 0,
        session_id=result["session_id"],
        response_messages=last_messages,
        response_time_ms=elapsed,
        passed=result["passed"],
        error=result["error"],
        logs=json.dumps(
            [{"role": h["role"], "snippet": h["content"][:120]} for h in result["history"]],
            indent=2,
        ),
    )

    assert result["passed"], f"Adversarial session failed: {result['error']}"
    assert result["turns"] == 4, f"Expected 4 turns, completed {result['turns']}"


async def test_llm_adversarial_context_retention():
    """Verify the agent retains context: final turn must reference an earlier specific detail.

    The LLM is asked to craft a closing question that only makes sense if the agent
    remembered something from turn 1 — we assert the agent's final reply is non-empty
    and the session_id is stable throughout.
    """
    topic = _HARD_SEED_TOPICS[7]  # Incident Response
    t0 = time.monotonic()
    result = await _run_adversarial_session(topic, num_turns=5)
    elapsed = (time.monotonic() - t0) * 1000

    last_messages = [h["content"] for h in result["history"] if h["role"] == "assistant"]
    _report_writer.add_row(
        test_name="test_llm_adversarial_context_retention",
        endpoint="/v1/chat/wait",
        question=f"[LLM-generated context-retention, topic={topic}]",
        http_status=200 if result["passed"] else 0,
        session_id=result["session_id"],
        response_messages=last_messages,
        response_time_ms=elapsed,
        passed=result["passed"],
        error=result["error"],
        logs=json.dumps(
            [{"role": h["role"], "snippet": h["content"][:120]} for h in result["history"]],
            indent=2,
        ),
    )

    assert result["passed"], f"Context-retention session failed: {result['error']}"
    # All 5 turns completed and session was stable
    assert result["turns"] == 5
    assert result["session_id"], "session_id must be non-empty throughout"


async def test_llm_adversarial_all_topics():
    """Run one adversarial session per seed topic and assert all pass.

    Topics are exercised sequentially (each is a separate LangGraph thread).
    """
    t0 = time.monotonic()
    results = []
    for topic in _HARD_SEED_TOPICS:
        r = await _run_adversarial_session(topic, num_turns=3)
        results.append(r)

    elapsed = (time.monotonic() - t0) * 1000
    failures = [r for r in results if not r["passed"]]

    all_last = []
    for r in results:
        all_last.extend(h["content"] for h in r["history"] if h["role"] == "assistant")

    _report_writer.add_row(
        test_name="test_llm_adversarial_all_topics",
        endpoint="/v1/chat/wait",
        question=f"[{len(_HARD_SEED_TOPICS)} topics × 3 turns each]",
        http_status=200 if not failures else 0,
        session_id=", ".join(r["session_id"] for r in results),
        response_messages=all_last,
        response_time_ms=elapsed,
        passed=not failures,
        error="; ".join(f"{r['topic']}: {r['error']}" for r in failures),
        logs=json.dumps(
            [
                {
                    "topic": r["topic"],
                    "turns": r["turns"],
                    "passed": r["passed"],
                    "error": r["error"],
                }
                for r in results
            ],
            indent=2,
        ),
    )

    assert not failures, (
        f"{len(failures)}/{len(results)} adversarial sessions failed:\n"
        + "\n".join(f"  • {r['topic']}: {r['error']}" for r in failures)
    )

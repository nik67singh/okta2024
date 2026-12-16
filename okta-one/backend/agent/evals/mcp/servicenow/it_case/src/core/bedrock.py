"""
Shared Bedrock plumbing for the IT-case eval's LLM helpers.

``claim_judge``, ``refusal_judge`` and ``filling_agent`` all build the same
boto3 ``bedrock-runtime`` client and, for the two judges, run the same
few-shot -> one-word-verdict loop with a loud fallback to a regex. Only the
prompt, the examples, the verdict parser and the fallback differ, so those are
the parameters here.
"""
from __future__ import annotations

import os
from typing import Callable

DEFAULT_MODEL = "us.anthropic.claude-haiku-4-5-20251001-v1:0"


def build_client(
    label: str,
    aws_profile: str | None = None,
    aws_region: str = "us-west-2",
    connect_timeout: int = 10,
    read_timeout: int = 20,
):
    """Return a ``bedrock-runtime`` client, or None if boto3/credentials are unavailable."""
    try:
        import boto3  # noqa: PLC0415
        from botocore.config import Config as BotoConfig  # noqa: PLC0415
    except ImportError:
        return None

    region = os.getenv("AWS_REGION", aws_region)
    profile = aws_profile or os.getenv("AWS_PROFILE")

    try:
        session = (
            boto3.Session(profile_name=profile, region_name=region)
            if profile
            else boto3.Session(region_name=region)
        )
        cfg = BotoConfig(
            connect_timeout=connect_timeout,
            read_timeout=read_timeout,
            retries={"max_attempts": 2, "mode": "adaptive"},
        )
        return session.client("bedrock-runtime", config=cfg)
    except Exception as exc:  # noqa: BLE001
        print(f"[{label}] WARNING: failed to create Bedrock client: {exc}")
        return None


def reply_text(response: dict) -> str:
    """Concatenate the text blocks of a Bedrock ``converse`` response."""
    blocks = response["output"]["message"]["content"]
    return "".join(b.get("text", "") for b in blocks)


def build_verdict_judge(
    *,
    label: str,
    system_prompt: str,
    examples: tuple[tuple[str, str], ...],
    parse: Callable[[str], bool | None],
    fallback: Callable[[str], bool],
    fallback_name: str,
    fallback_note: str,
    model_env: str,
    aws_profile: str | None = None,
    aws_region: str = "us-west-2",
    model_id: str | None = None,
) -> Callable[[str], bool] | None:
    """Return ``callable(answer: str) -> bool``, or None if Bedrock is unavailable.

    On a per-call Bedrock failure or an unparseable verdict the judge degrades
    to ``fallback`` for that call, loudly the first time and every 25th after.
    Returning a fixed verdict instead would be worse than it looks: an expired
    SSO token makes *every* call fail, so a constant answer would turn the
    metric into a silent no-op that still reports a clean pass.
    """
    client = build_client(label, aws_profile, aws_region)
    if client is None:
        return None

    model = model_id or os.getenv(model_env, DEFAULT_MODEL)

    # Few-shot turns, prebuilt once.
    shots: list[dict] = []
    for answer, verdict in examples:
        shots.append({"role": "user", "content": [{"text": answer}]})
        shots.append({"role": "assistant", "content": [{"text": verdict}]})

    failures = [0]

    def _degrade(answer: str, why: str) -> bool:
        failures[0] += 1
        if failures[0] == 1 or failures[0] % 25 == 0:
            print(f"[{label}] WARNING ({failures[0]} so far): {why}. "
                  f"Falling back to the {fallback_name} regex for this turn — "
                  f"{fallback_note}")
        return fallback(answer)

    def _judge(answer: str) -> bool:
        text = (answer or "").strip()
        if not text:
            # An empty answer is a paused/interrupted turn: nothing to judge.
            return False

        try:
            response = client.converse(
                modelId=model,
                system=[{"text": system_prompt}],
                messages=[*shots, {"role": "user", "content": [{"text": text}]}],
                inferenceConfig={"temperature": 0.0, "maxTokens": 8},
            )
            reply = reply_text(response)
        except Exception as exc:  # noqa: BLE001
            return _degrade(text, f"Bedrock call failed: {exc}")

        verdict = parse(reply)
        if verdict is None:
            return _degrade(text, f"unparseable verdict {reply!r}")
        return verdict

    return _judge

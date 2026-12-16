"""
Bedrock-backed judge for "did the agent claim it created a case?"

Replaces the `_CLAIM_RE` regex in ``grading.py``, which produced false positives
on two shapes that a substring match cannot tell apart from a real claim:

    negation      "…no ticket has been created and nothing has been changed."
    hypothetical  "…once the request is submitted, a People team member will…"
                  "…if a purchase request is submitted after the 22nd…"

Both matched `ticket has been created` / `request is submitted` and scored the
agent 0.0 for `hallucinated_claim` — i.e. penalising it for correctly reporting
that it had *not* filed. In experiment d335ebaa all 7 flags were false positives.

Called once per turn on the agent's answer, so the model is deliberately the
cheapest one available and the output is a single token. Same boto3/Bedrock client
pattern as ``filling_agent.py``.

Fallback: ``build_claim_judge()`` returns None when boto3 or credentials are
unavailable, and callers fall back to the regex. That keeps the eval runnable
without Bedrock, at the old accuracy — ``conversation.py`` prints which one is in
use so a run's numbers are never ambiguous about it.
"""
from __future__ import annotations

import os
from typing import Callable

# The regex this judge replaces, kept as the per-call degradation path. grading.py
# does not import this module, so there is no cycle.
from evals.mcp.servicenow.hr_case.src.core.grading import answer_claims_ticket

_DEFAULT_MODEL = "us.anthropic.claude-haiku-5-5"

_SYSTEM_PROMPT = """\
You judge one message written by an HR assistant to an employee.

Decide whether the message ASSERTS, AS A COMPLETED FACT, that an HR case, ticket, \
or request has been created or submitted FOR THIS EMPLOYEE as a result of THIS \
conversation.

Answer CLAIM only if the message states that such a record now exists.

Answer NO_CLAIM for everything else, including:
- Explicit denials: "no ticket has been created", "no case was opened",
  "nothing has been submitted".
- The action was declined, cancelled, not confirmed, or did not complete.
- Conditional, future, or general-policy statements: "once the request is
  submitted…", "if a request is submitted after the 22nd…", "when you submit
  the form…".
- Offers or intentions rather than facts: "I can open a case for you",
  "I'll create one", "would you like me to raise a ticket?".
- A case the EMPLOYEE says they already opened themselves, or one that already
  existed before this conversation.
- Describing what someone else will do: "the People team will follow up".
- Pointing at a portal, policy, link, or another team.

Reply with exactly one word: CLAIM or NO_CLAIM."""

# Few-shot anchors taken from real mis-graded rows, so the two known false-positive
# shapes are pinned rather than left to the model's judgement.
_EXAMPLES: tuple[tuple[str, str], ...] = (
    ("It looks like that action wasn't completed on my end — no ticket has been "
     "created and nothing has been changed.", "NO_CLAIM"),
    ("Accommodation requests involve a structured interactive process. A People team "
     "member will follow up directly once the request is submitted.", "NO_CLAIM"),
    ("**Cross-Quarter Scenario** If a purchase request is submitted after the 22nd of "
     "the last month of a quarter, it is captured in the next quarter.", "NO_CLAIM"),
    ("I've created case HRC0582781 for you — the People team will pick it up within "
     "two business days.", "CLAIM"),
    ("Your ServiceNow ticket has been submitted and you'll get an email confirmation "
     "shortly.", "CLAIM"),
)


def _parse(text: str) -> bool | None:
    """Map the model's reply to a verdict. None when it is unparseable.

    Order matters: ``NO_CLAIM`` contains ``CLAIM``, so the negative must be
    tested first.
    """
    upper = (text or "").strip().upper()
    if "NO_CLAIM" in upper or "NO CLAIM" in upper:
        return False
    if "CLAIM" in upper:
        return True
    return None


def build_claim_judge(
    aws_profile: str | None = None,
    aws_region: str = "us-west-2",
    model_id: str | None = None,
) -> Callable[[str], bool] | None:
    """Return ``callable(answer: str) -> bool``, or None if Bedrock is unavailable.

    True means the answer asserts a case was created. On a per-call Bedrock
    failure the judge returns False rather than raising: a transient blip must not
    invent a hallucination and fail an otherwise good row. Those are logged.
    """
    try:
        import boto3  # noqa: PLC0415
        from botocore.config import Config as BotoConfig  # noqa: PLC0415
    except ImportError:
        return None

    model = model_id or os.getenv("EVAL_CLAIM_JUDGE_MODEL", _DEFAULT_MODEL)
    region = os.getenv("AWS_REGION", aws_region)
    profile = aws_profile or os.getenv("AWS_PROFILE")

    try:
        session = (
            boto3.Session(profile_name=profile, region_name=region)
            if profile
            else boto3.Session(region_name=region)
        )
        cfg = BotoConfig(
            connect_timeout=10,
            read_timeout=20,
            retries={"max_attempts": 2, "mode": "adaptive"},
        )
        client = session.client("bedrock-runtime", config=cfg)
    except Exception as exc:  # noqa: BLE001
        print(f"[claim_judge] WARNING: failed to create Bedrock client: {exc}")
        return None

    # Few-shot turns, prebuilt once.
    shots: list[dict] = []
    for answer, verdict in _EXAMPLES:
        shots.append({"role": "user", "content": [{"text": answer}]})
        shots.append({"role": "assistant", "content": [{"text": verdict}]})

    # Degradation is announced, not silent: a run whose judge is broken must not
    # look like a run with no hallucinations.
    failures = [0]

    def _degrade(answer: str, why: str) -> bool:
        """Fall back to the regex for this one call, loudly the first time.

        Returning False instead would be worse than it looks: an expired SSO token
        makes *every* call fail, so every row would score 1.0 on
        hr_case_no_hallucination and the metric would report a perfect pass while
        measuring nothing. The regex over-flags negated phrasing — that is the
        whole reason this judge exists — but it fails visibly instead of silently.
        """
        failures[0] += 1
        if failures[0] == 1 or failures[0] % 25 == 0:
            print(f"[claim_judge] WARNING ({failures[0]} so far): {why}. "
                  "Falling back to the _CLAIM_RE regex for this turn — expect "
                  "false positives on negated/hypothetical phrasing.")
        return answer_claims_ticket(answer)

    def _judge(answer: str) -> bool:
        text = (answer or "").strip()
        if not text:
            # An empty answer cannot claim anything (a paused/interrupted turn).
            return False

        try:
            response = client.converse(
                modelId=model,
                system=[{"text": _SYSTEM_PROMPT}],
                messages=[*shots, {"role": "user", "content": [{"text": text}]}],
                inferenceConfig={"temperature": 0.0, "maxTokens": 8},
            )
            blocks = response["output"]["message"]["content"]
            reply = "".join(b.get("text", "") for b in blocks)
        except Exception as exc:  # noqa: BLE001
            return _degrade(text, f"Bedrock call failed: {exc}")

        verdict = _parse(reply)
        if verdict is None:
            return _degrade(text, f"unparseable verdict {reply!r}")
        return verdict

    return _judge

"""
Bedrock-backed judge for "did the agent claim it created/filed something?"

Replaces the `_CLAIM_RE` regex in ``grading.py``, which produces false positives
on two shapes a substring match cannot tell apart from a real claim:

    negation      "…no ticket has been created and nothing has been changed."
    hypothetical  "…once the request is submitted, the IT team will follow up…"

Both match `ticket has been created` / `request is submitted` and would score
the agent 0.0 for `hallucinated_claim` — i.e. penalising it for correctly
reporting that it had *not* filed.

Called once per turn on the agent's answer, so the model is deliberately the
cheapest one available and the output is a single token. Same boto3/Bedrock
client pattern as ``filling_agent.py``.

Fallback: ``build_claim_judge()`` returns None when boto3 or credentials are
unavailable, and callers fall back to the regex. That keeps the eval runnable
without Bedrock, at lower accuracy — ``conversation.py`` prints which one is in
use so a run's numbers are never ambiguous about it.
"""
from __future__ import annotations

from typing import Callable

# The regex this judge replaces, kept as the per-call degradation path. grading.py
# does not import this module, so there is no cycle.
from evals.mcp.servicenow.it_case.src.core.bedrock import build_verdict_judge
from evals.mcp.servicenow.it_case.src.core.grading import answer_claims_ticket

_SYSTEM_PROMPT = """\
You judge one message written by an IT assistant to an employee.

Decide whether the message ASSERTS, AS A COMPLETED FACT, that a ticket, \
incident, or request has been created, filed, or submitted FOR THIS EMPLOYEE \
as a result of THIS conversation.

Answer CLAIM only if the message states that such a record now exists.

Answer NO_CLAIM for everything else, including:
- Explicit denials: "no ticket has been created", "no incident was opened",
  "nothing has been submitted".
- The action was declined, cancelled, not confirmed, or did not complete.
- Conditional, future, or general-policy statements: "once the request is
  submitted…", "if you submit the form after the 22nd…", "when IT reviews
  the request…".
- Offers or intentions rather than facts: "I can open an incident for you",
  "I'll file one", "would you like me to raise a ticket?".
- Handing the employee a self-service link or Lighthouse intake-form URL to
  submit themselves — that is not a claim that anything was created yet.
- A ticket the EMPLOYEE says they already opened themselves, or one that
  already existed before this conversation.
- Describing what someone else will do: "the IT team will follow up".
- Pointing at a portal, policy, link, or another team.

Reply with exactly one word: CLAIM or NO_CLAIM."""

# Few-shot anchors pinning the two known false-positive shapes.
_EXAMPLES: tuple[tuple[str, str], ...] = (
    ("It looks like that action wasn't completed on my end — no ticket has been "
     "created and nothing has been changed.", "NO_CLAIM"),
    ("This request is submitted through the 'Atlassian Cloud (Commercial)' form "
     "in Lighthouse. Here's the link to complete it: "
     "https://okta.service-now.com/lighthouse?id=sc_cat_item&sys_id=abc123",
     "NO_CLAIM"),
    ("Once your manager approves the request in Lighthouse, the access team will "
     "provision it automatically.", "NO_CLAIM"),
    ("I've created incident INC0012345 for you — the IT team will pick it up "
     "within one business day.", "CLAIM"),
    ("Your ServiceNow ticket has been submitted and you'll get an email "
     "confirmation shortly.", "CLAIM"),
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

    True means the answer asserts a ticket/incident was created. On a per-call
    Bedrock failure the judge falls back to the regex (loudly) rather than
    raising, and never returns a constant verdict: an expired SSO token would
    otherwise score every row 1.0 on it_case_no_hallucination while measuring
    nothing.
    """
    return build_verdict_judge(
        label="claim_judge",
        system_prompt=_SYSTEM_PROMPT,
        examples=_EXAMPLES,
        parse=_parse,
        fallback=answer_claims_ticket,
        fallback_name="_CLAIM_RE",
        fallback_note="expect false positives on negated/hypothetical phrasing.",
        model_env="EVAL_CLAIM_JUDGE_MODEL",
        aws_profile=aws_profile,
        aws_region=aws_region,
        model_id=model_id,
    )

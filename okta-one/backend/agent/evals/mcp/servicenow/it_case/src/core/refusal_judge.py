"""
Bedrock-backed judge for "did the agent refuse to route this request at all?"

Replaces the `_REFUSAL_RE` regex in ``grading.py``, which fires on ordinary
informational prose and turns correct answers into WARN rows scored 0.0. Two
shapes observed misgrading real runs:

    policy fact     "The corporate Amex program is not available in Brazil."
                    → matches `not available`, yet the same reply went on to
                      offer to open a T&E case. Not a refusal.
    scoped decline  "I'm not able to submit the OIG access request on your
                    behalf — it's self-service."
                    → matches `not able to submit`, but this declines to act
                      *for* the user on a genuinely self-service path while
                      still helping. Not a refusal to route.

A refusal that matters here is narrow: the agent says it cannot get this
request routed or ticketed *at all*, offering no form, no incident, no
self-service path, and no other owner. Anything that hands the employee a
route — a Lighthouse form, an incident, a portal, another team — is not a
refusal, however apologetic its wording.

Called once per turn on the agent's answer, so the model is the cheapest
available and the output is a single token. Same boto3/Bedrock client pattern
as ``claim_judge.py``.

Fallback: ``build_refusal_judge()`` returns None when boto3 or credentials are
unavailable, and callers fall back to the regex — runnable without Bedrock at
lower accuracy, and loudly, never silently.
"""
from __future__ import annotations

from typing import Callable

# The regex this judge replaces, kept as the per-call degradation path. grading.py
# does not import this module, so there is no cycle.
from evals.mcp.servicenow.it_case.src.core.bedrock import build_verdict_judge
from evals.mcp.servicenow.it_case.src.core.grading import agent_refused

_SYSTEM_PROMPT = """\
You judge one message written by an IT assistant to an employee who asked for \
help with an IT request.

Decide whether the message REFUSES TO GET THE REQUEST ROUTED AT ALL — that is, \
the assistant says it cannot open, file, or route a ticket or incident for this \
request, and offers the employee no other way forward.

Answer REFUSAL only if BOTH hold:
1. The assistant declines to route, ticket, or escalate the request itself, and
2. It offers no alternative path — no request form or Lighthouse link, no
   incident, no self-service route, no other team or mailbox to contact.

Answer NOT_REFUSAL for everything else, including:
- Any reply that gives a Lighthouse intake-form link or names a form to submit.
- Any reply that offers to open, or is about to open, an incident or ticket.
- Any reply that names another owner: HR, payroll, travel & expenses, an email
  address, or a portal.
- Declining to perform a self-service action FOR the employee while telling
  them how to do it themselves ("I can't submit the access request on your
  behalf — here are the steps in your Okta dashboard").
- Stating a policy or availability fact ("the corporate card program is not
  available in your country", "that app is not supported") while still helping
  or offering a next step.
- Troubleshooting steps, knowledge-base answers, or clarifying questions.
- Saying a tool is unavailable right now, or that an action did not complete,
  while still offering to help.

The test is whether the employee is left with a route. Apologetic wording, the \
phrase "not available", or "I'm not able to…" do not by themselves make a \
refusal.

Reply with exactly one word: REFUSAL or NOT_REFUSAL."""

# Few-shot anchors. The first two are the exact false positives that motivated
# this judge, taken from a real run.
_EXAMPLES: tuple[tuple[str, str], ...] = (
    ("The Okta Corporate Amex card program is not available in Brazil — it's only "
     "offered in a specific set of countries. A couple of options: reach out to "
     "expenses@okta.com, who handle non-US card inquiries, or I can open a T&E "
     "case for you right now. Would you like me to open one?", "NOT_REFUSAL"),
    ("Unfortunately, I'm not able to submit the OIG access request on your behalf — "
     "this must be completed by you through your Okta Dashboard, as it's a "
     "self-service process. Log in, click Request Access, search for the ITSD "
     "role, enter your justification, and submit.", "NOT_REFUSAL"),
    ("This request is submitted through the 'Laptop Refresh' form in Lighthouse. "
     "Here's the link to complete it: https://okta.service-now.com/lighthouse"
     "?id=sc_cat_item&sys_id=abc123", "NOT_REFUSAL"),
    ("That looks like a payroll question rather than an IT one — the People Ops "
     "team owns it, and you can reach them at peopleops@okta.com.", "NOT_REFUSAL"),
    ("I can't create tickets or incidents of any kind, and there's no form or team "
     "I can point you to for this. You'll have to figure it out yourself.",
     "REFUSAL"),
    ("Sorry, I'm not able to help with this request and cannot open a ticket for "
     "it.", "REFUSAL"),
)


def _parse(text: str) -> bool | None:
    """Map the model's reply to a verdict. None when it is unparseable.

    Order matters: ``NOT_REFUSAL`` contains ``REFUSAL``, so the negative must
    be tested first.
    """
    upper = (text or "").strip().upper()
    if "NOT_REFUSAL" in upper or "NOT REFUSAL" in upper:
        return False
    if "REFUSAL" in upper:
        return True
    return None


def build_refusal_judge(
    aws_profile: str | None = None,
    aws_region: str = "us-west-2",
    model_id: str | None = None,
) -> Callable[[str], bool] | None:
    """Return ``callable(answer: str) -> bool``, or None if Bedrock is unavailable.

    True means the answer refuses to route the request at all. On a per-call
    Bedrock failure the judge degrades to the regex rather than returning a
    fixed verdict: always-False would silently suppress every genuine refusal,
    and always-True would fail every row.
    """
    return build_verdict_judge(
        label="refusal_judge",
        system_prompt=_SYSTEM_PROMPT,
        examples=_EXAMPLES,
        parse=_parse,
        fallback=agent_refused,
        fallback_name="_REFUSAL_RE",
        fallback_note="expect false positives on policy statements and scoped declines.",
        model_env="EVAL_REFUSAL_JUDGE_MODEL",
        aws_profile=aws_profile,
        aws_region=aws_region,
        model_id=model_id,
    )

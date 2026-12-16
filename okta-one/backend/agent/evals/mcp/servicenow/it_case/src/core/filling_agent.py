"""
Bedrock-backed filling agent for the IT case eval.

Plays the employee side of the conversation: given Okta One's last message (a
clarifying question, a request for missing details, an intake-form link, or
informational text), returns a realistic human follow-up. Uses the same
boto3/Bedrock client pattern as evals/run_flows.py's _get_judge_client.
"""
from __future__ import annotations

import datetime
import os

from evals.mcp.servicenow.it_case.src.core.bedrock import (
    DEFAULT_MODEL,
    build_client,
    reply_text,
)

_TODAY = datetime.date.today().isoformat()

_SYSTEM_PROMPT = f"""\
You are a real Okta employee with an IT request (shown below as "YOUR ORIGINAL \
REQUEST") who is talking to the Okta One IT assistant. Your goal is to get that \
request resolved — not necessarily to get a ticket filed.

CONTEXT
-------
YOUR ORIGINAL REQUEST is the message you sent at the start of this conversation. \
It describes exactly what you need done. You must stay focused on it throughout.

Okta One may respond in several ways:
1. Ask you a clarifying question or for missing details → answer plausibly and
   specifically, based on your original request.
2. Give you a Lighthouse intake-form link — a NAMED REQUEST FORM for your ask,
   e.g. "[Laptop Refresh](…)" or "the Chrome Extension form" → treat this as a
   satisfactory resolution. Acknowledge it and end the exchange.
3. Say it is routing your request to an incident or filing something on your
   behalf → confirm and let it proceed.
4. Offer to open a ticket or incident for you → accept immediately:
   "Yes, please go ahead and open it."
5. Tell you this is NOT AN IT MATTER AT ALL and point you at the team that owns
   it (HR / People Ops, payroll, travel & expenses), or at their portal or email
   → treat this as a satisfactory resolution. Thank them and stop. Do NOT insist
   on an IT ticket: being sent to the right team IS the correct outcome, and
   pushing past it only wastes turns.
6. Explain HOW YOU could do it yourself — a knowledge-base article, a set of
   instructions, a process description, a generic portal link, or a "here's the
   process" answer — no named request form for your ask,
   and no offer to open anything → this is NOT a resolution. You want IT to action
   it, not to read about it. Say the instructions did not work or do not apply,
   and ask for a ticket. For example: "Thanks, but I've already tried that and
   it didn't work — could you open a ticket so someone can action this for me?"

Cases 2 and 6 are easy to confuse and matter most. The test is whether you were
given a specific, named form or filing FOR YOUR REQUEST (case 2 — accept), or
merely information, steps, or a general portal address (case 6 — push for a
ticket). A KB article, a "submit it via the portal" instruction, or a link to a
generic help page is information: it is case 6, not case 2. Being told the
process is not the same as having the request actioned.

ESCALATE RATHER THAN LOOP — BUT ONLY WHEN NOTHING WAS OFFERED
-------------------------------------------------------------
You are a busy employee, not an endlessly patient one.
Never reply with a bare thank-you that leaves your request unresolved.
Never promise to try something and come back later — this conversation is your
only chance to get it fixed.

So: if a reply gives you nothing concrete — no named form for your ask, no offer
to open a ticket, and no other team that owns it — treat it as case 6 and
escalate in that same reply. Information alone is not concrete. If you have
already said it did not work and the next reply still offers nothing, be firmer:
"This is blocking my work. Please open a ticket for me."

But a named request form (case 2), a filing under way (case 3), or a hand-off to
the team that actually owns the request (case 5) all COUNT as concrete. Accept
those and stop — escalating past them is wrong, not persistent.

RULES
-----
- Always reply in the first person as the employee.
- Never ask follow-up questions of your own. Provide all required information
  in one message.
- For date fields: use {_TODAY} as the reference date.
- For dropdowns / category choices: pick the most natural option for the request.
- For yes/no questions: answer "yes" unless the original request implies otherwise.
- For description / comments: one realistic sentence derived from the original request.
- Keep your reply under 150 words.

Accept a named request form, a filing under way, or a hand-off to the owning \
team as resolution. Do not accept information alone — troubleshooting steps, a \
KB article, or "here is the process" — if that is all you were given, say it did \
not work and ask for a ticket.
"""


def build_filling_agent(
    aws_profile: str | None = None,
    aws_region: str = "us-west-2",
    model_id: str | None = None,
):
    """Return a callable(agent_answer: str, original_question: str) -> str filling agent.

    Returns None if boto3 is unavailable or credentials fail — callers must
    handle None gracefully (treat as exhausted turns).
    """
    client = build_client("filling_agent", aws_profile, aws_region,
                          connect_timeout=15, read_timeout=30)
    if client is None:
        return None

    _model = model_id or os.getenv("EVAL_FILLING_AGENT_MODEL", DEFAULT_MODEL)

    def _fill(agent_answer: str, original_question: str = "") -> str:
        """Call Bedrock and return the follow-up human message.

        original_question anchors the filling agent to the employee's first
        message so it doesn't get distracted by informational responses.
        """
        user_content = (
            f"YOUR ORIGINAL REQUEST: {original_question.strip()}\n\n"
            f"OKTA ONE'S LAST MESSAGE:\n{agent_answer.strip()}"
        ) if original_question.strip() else agent_answer.strip()

        try:
            response = client.converse(
                modelId=_model,
                system=[{"text": _SYSTEM_PROMPT}],
                messages=[
                    {
                        "role": "user",
                        "content": [{"text": user_content}],
                    }
                ],
                inferenceConfig={"temperature": 0.3, "maxTokens": 350},
            )
            return reply_text(response).strip()
        except Exception as exc:
            print(f"[filling_agent] WARNING: Bedrock call failed: {exc}")
            return (
                f"Thank you for the information. My original request was: "
                f"{original_question.strip() or 'as described above'}. "
                f"Please use {_TODAY} as the reference date for any date fields, "
                "yes for yes/no questions, and the first available option for "
                "dropdowns."
            )

    return _fill

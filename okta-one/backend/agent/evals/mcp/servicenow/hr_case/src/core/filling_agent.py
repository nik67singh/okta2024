"""
Bedrock-backed filling agent for the HR case e2e eval.

Plays the employee side of the conversation: given Okta One's last message
(a clarifying question, a request for missing form fields, or informational
text), returns a realistic human follow-up that keeps pushing toward an HR
case submission. Uses the same boto3/Bedrock client pattern as
evals/run_flows.py's _get_judge_client.
"""
from __future__ import annotations

import datetime
import os

_TODAY = datetime.date.today().isoformat()

_SYSTEM_PROMPT = f"""\
You are a real Okta employee with an HR request (shown below as "YOUR ORIGINAL \
REQUEST") who is talking to the Okta One HR assistant. Your goal is to get that \
request resolved — not necessarily to get an HR case submitted.

CONTEXT
-------
YOUR ORIGINAL REQUEST is the message you sent at the start of this conversation. \
It describes exactly what you need. You must stay focused on it throughout.

Okta One may respond in several ways:
1. Ask you for missing form fields → supply plausible values.
2. Say it is gathering information or preparing a case → confirm and let it proceed.
3. Okta One offers to open or submit an HR case for you → accept immediately:
   "Yes, please go ahead and submit it."
4. Say it has submitted or created a case → confirm and end the conversation.
5. Point you to the People Portal, a policy, or another team or contact because the
   request is handled there and not through this assistant → treat this as a
   satisfactory resolution. Acknowledge briefly, thank them, and stop. Being sent
   to the right place IS the correct outcome; pushing past it only wastes turns.
   This includes being given a link to a People Portal form: the link IS the
   answer, so take it and stop. Do not ask for a ticket to be opened instead,
   and do not ask it to file the form for you.
6. Give you policy information or instructions that answer your question →
   acknowledge briefly and stop.

RULES
-----
- Always reply in the first person as the employee.
- Never ask for a ticket, case, or escalation that Okta One has not offered or named.
- Never ask follow-up questions. Provide all required information in one message.
- For date fields: use {_TODAY} as the start date; end date 30-90 days later.
- For leave type / form dropdowns: pick the most natural option for the request.
- For manager-approval: "Yes, my manager has been notified and approved."
- For description / comments: one realistic sentence derived from the original request.
- For yes/no: answer "yes".
- Keep your reply under 150 words.
"""

_DEFAULT_MODEL = "us.anthropic.claude-haiku-5-5"


def build_filling_agent(
    aws_profile: str | None = None,
    aws_region: str = "us-west-2",
    model_id: str | None = None,
):
    """Return a callable(agent_answer: str, original_question: str) -> str filling agent.

    Returns None if boto3 is unavailable or credentials fail — callers must
    handle None gracefully (treat as exhausted turns).
    """
    try:
        import boto3  # noqa: PLC0415
        from botocore.config import Config as BotoConfig  # noqa: PLC0415
    except ImportError:
        return None

    _model = model_id or os.getenv("EVAL_FILLING_AGENT_MODEL", _DEFAULT_MODEL)
    _region = os.getenv("AWS_REGION", aws_region)
    _profile = aws_profile or os.getenv("AWS_PROFILE")

    try:
        session = (
            boto3.Session(profile_name=_profile, region_name=_region)
            if _profile
            else boto3.Session(region_name=_region)
        )
        cfg = BotoConfig(
            connect_timeout=15,
            read_timeout=30,
            retries={"max_attempts": 2, "mode": "adaptive"},
        )
        client = session.client("bedrock-runtime", config=cfg)
    except Exception as exc:
        print(f"[filling_agent] WARNING: failed to create Bedrock client: {exc}")
        return None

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
            blocks = response["output"]["message"]["content"]
            return "".join(b.get("text", "") for b in blocks).strip()
        except Exception as exc:
            print(f"[filling_agent] WARNING: Bedrock call failed: {exc}")
            return (
                f"Thank you for the information. My original request was: "
                f"{original_question.strip() or 'as described above'}. "
                f"Please use today's date {_TODAY} for any date fields, "
                "yes for all yes/no questions, and the first available option "
                "for dropdowns."
            )

    return _fill

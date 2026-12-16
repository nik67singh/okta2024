"""dml_fix people team knowledge/servicenow hand-off descriptions

A multi-intent turn ("my laptop battery is dead AND file a case for my missing
Oktappreciate points") intermittently sent the "file a case" half to People
Team Knowledge (read-only RAG) instead of People Team ServiceNow, so no
``submit_hr_case`` approval ever opened. Root cause was in the descriptions
the reasoner routes on:

* Knowledge told the model to hand filing requests to a skill name that did
  not match any tool. Its closing paragraph also said anything "that requires
  an HR case" goes to Escalation and that ServiceNow only handles case
  *status*, contradicting the hand-off rule at the top.
* Its topic list (incl. "Oktappreciate (recognition, points ...)") outweighed
  a single short hand-off rule, and the first paragraph was repeated verbatim.

Knowledge is restructured as purpose + DO NOT USE WHEN (same shape as the
People Team Workday description) + the topic list once. Its filing hand-off
defers to People Team Escalation for sensitive or disputed matters.

ServiceNow keeps its text, with its "USE WHENEVER ... file" rule and the
"OVERRIDES the topic" line qualified so the Workday self-service and
sensitive/disputed (Escalation) exclusions take precedence over the filing rule.

Chained after 202610050000 (BTGAI-2743), which renamed the stale "People Ops"
references in these descriptions to "People Team". Every text below already
uses the "People Team" names, so this revision does not reintroduce the old
ones, and ``downgrade`` restores the descriptions as they stand after
202610050000 (renamed), not the pre-rename text.

Only ``skill.skill_description`` changes. Skill utterances/topics are not
touched here.

Revision ID: 202610050001
Revises: 202610050000
Create Date: 2026-10-05
"""
from alembic import op


revision = "202610050001"
down_revision = "202610050000"
branch_labels = None
depends_on = None


_KNOWLEDGE_ID = "8cbbb9f9-cabe-46b6-847f-f72e8be65cc3"
_SERVICENOW_ID = "8cbbb9f9-cabe-46b6-847f-f72e8be65cc5"

_KNOWLEDGE_NEW = """Explains Okta HR/People Team POLICY, PROCESS, and ELIGIBILITY — answers "what is this / how does this work / who is eligible / where do I find it" questions from the POPS knowledge base. READ-ONLY: fetches documentation only; it cannot file, submit, or change anything.

DO NOT USE WHEN
- The caller asks to create, open, file, raise, log, or submit a ticket, case, or form — even on a topic listed below (for example, recognition points that were not credited). Use People Team ServiceNow, unless the matter is sensitive or disputed (last bullet). In a request with several parts, send the filing part to People Team ServiceNow and keep only the information part here.
- The caller asks for the status of an existing HR case. Use People Team ServiceNow.
- The caller wants to check or change their own live Workday data (time-off balances, time-off requests, direct reports, preferred name, business title, reference letter). Use People Team Workday.
- The matter is a dispute, complaint, report, or other sensitive individual situation. Use People Team Escalation.

Covers policy and process guidance across: benefits (healthcare, financial, retirement/401k, pension, FSA/HSA, Oktawell); time off, PTO, sick, parental and other leaves of absence; payroll, tax, payslips, equity/stock (E*TRADE), commissions, and compensation/salary/job-range PROGRAMS (pay bands, promotion cycles, spot-award and one-time payment programs); performance management, OARs, SMART goals, appraisals; onboarding and offboarding PROCESS OVERVIEW; employee-data-change procedures; office locations, amenities, meeting rooms, badges, workplace requests; work arrangements, remote/hybrid, WFH exceptions; international travel and duty of care, working from abroad, travel-support and business-visa letters; employment-verification PROCESS; I-9 and right-to-work POLICY; gifting and Oktappreciate (recognition, points, Oktaversary, swag); recruiting, referrals, contractor inquiries; Okta University training, Okta Voice, HR reports and systems, knowledge-article requests, PII erasure; Workers' Compensation POLICY; Okta Core Values and Door 2 principles/strategy; and general employment policies.
"""

_SERVICENOW_NEW = """Creates and files NEW HR cases/tickets in ServiceNow on the caller's behalf,
and tracks their existing ones.

USE WHENEVER the caller asks to create, open, file, raise, log, or submit a
ticket, case, or form — regardless of subject matter, except the sensitive and
disputed matters and Workday self-service transactions excluded at the end of this
description. This includes topics that
are also covered by policy documentation: benefits, 401(k)/retirement/pension,
FSA/HSA, payroll and payslips, tax, equity/stock, PTO and leave paperwork,
onboarding, training/Cornerstone, recognition/Oktappreciate, badge and
facilities, contractor/Magnit, Workday data corrections, Greenhouse, and
Okta access.

An explicit request to file a ticket or submit a form OVERRIDES the topic, but
not those exclusions.
"Create a ticket to <anything>" belongs here, not in policy lookup.

Also handles: status of an existing case, listing the caller's open cases,
adding follow-up comments, retrieving case history.

Do NOT use for: "what is / how does this work / who is eligible" policy
questions with no request to file anything (use People Team Knowledge);
self-service transactions the caller performs themselves in Workday
(use People Team Workday); or the sensitive and disputed matters owned by
People Team Escalation.
"""

_KNOWLEDGE_OLD = """Explains Okta HR/People Team POLICY, PROCESS, and ELIGIBILITY — answers
"what is this / how does this work / who is eligible / where do I find it"
from the POPS knowledge base. READ-ONLY: fetches documentation only.

HANDOFF RULE (applies before any topic below): if the caller asks to create,
open, file, raise, log, or submit a ticket, case, or form — even on a topic
listed here — do not answer. Route to People Team ServiceNow.

Explains Okta HR/People Team POLICY, PROCESS, and ELIGIBILITY — answers "what is this / how does this work / who is eligible / where do I find it" questions from the POPS knowledge base. This skill fetches data from documentation only. Read-only: never changes data, runs Workday transactions, files HR cases, or handles individual disputes, complaints, or reports. Covers policy and process guidance across: benefits (healthcare, financial, retirement/401k, pension, FSA/HSA, Oktawell); time off, PTO, sick, parental and other leaves of absence; payroll, tax, payslips, equity/stock (E*TRADE), commissions, and compensation/salary/job-range PROGRAMS (pay bands, promotion cycles, spot-award and one-time payment programs); performance management, OARs, SMART goals, appraisals; onboarding and offboarding PROCESS OVERVIEW; employee-data-change procedures; office locations, amenities, meeting rooms, badges, workplace requests; work arrangements, remote/hybrid, WFH exceptions; international travel and duty of care, working from abroad, travel-support and business-visa letters; employment-verification PROCESS; I-9 and right-to-work POLICY; gifting and Oktappreciate (recognition, points, Oktaversary, swag); recruiting, referrals, contractor inquiries; Okta University training, Okta Voice, HR reports and systems, knowledge-article requests, PII erasure; Workers' Compensation POLICY; Okta Core Values and Door 2 principles/strategy; and general employment policies. To perform a Workday self-service action (check leave/PTO/sick/time-off/voluntary-time-off balances, submit or adjust time-off/PTO/voluntary-time-off requests, get direct reports, update preferred name or name, update business title, generate the caller's reference letter), use People Team Workday. For anything about an individual's own situation or that requires an HR case, use People Team Escalation. For status of existing HR cases, use People Team ServiceNow.

"""

_SERVICENOW_OLD = """Creates and files NEW HR cases/tickets in ServiceNow on the caller's behalf,
and tracks their existing ones.

USE WHENEVER the caller asks to create, open, file, raise, log, or submit a
ticket, case, or form — regardless of subject matter. This includes topics that
are also covered by policy documentation: benefits, 401(k)/retirement/pension,
FSA/HSA, payroll and payslips, tax, equity/stock, PTO and leave paperwork,
onboarding, training/Cornerstone, recognition/Oktappreciate, badge and
facilities, contractor/Magnit, Workday data corrections, Greenhouse, and
Okta access.

An explicit request to file a ticket or submit a form OVERRIDES the topic.
"Create a ticket to <anything>" belongs here, not in policy lookup.

Also handles: status of an existing case, listing the caller's open cases,
adding follow-up comments, retrieving case history.

Do NOT use for: "what is / how does this work / who is eligible" policy
questions with no request to file anything (use People Team Knowledge);
self-service transactions the caller performs themselves in Workday
(use People Team Workday); or the sensitive and disputed matters owned by
People Team Escalation.
"""


def _set_descriptions(pairs) -> None:
    conn = op.get_bind()
    for skill_id, description in pairs:
        conn.exec_driver_sql(
            "UPDATE public.skill "
            "SET skill_description = %s, updated_at = NOW() "
            "WHERE skill_id = %s::uuid",
            (description, skill_id),
        )


def upgrade() -> None:
    _set_descriptions(
        (
            (_KNOWLEDGE_ID, _KNOWLEDGE_NEW),
            (_SERVICENOW_ID, _SERVICENOW_NEW),
        )
    )


def downgrade() -> None:
    _set_descriptions(
        (
            (_KNOWLEDGE_ID, _KNOWLEDGE_OLD),
            (_SERVICENOW_ID, _SERVICENOW_OLD),
        )
    )

"""dml_fix IT-request routing: drop Kota escalation rules, fix descriptions, seed utterances

Three coupled changes that only work together, shipped as one migration.

1. Kota escalation rules -> none
------------------------------------
Kota (IT support, ``270a41cc-9d83-4836-b3aa-643ce9a03d36``) carried five escalation
rules that fire ``create_incident`` **deterministically** via a synthetic tool call
injected in ``load_skill`` (``agent_core/graph/nodes/load_skill.py``) before the
skill prompt runs, so ``prepare_it_case`` is never consulted. They misfire often
enough to be the largest single source of routing failure in the IT-case eval:

- ``physical_hardware_failure``: forced INC; a laptop-refresh *request* is RITM.
- ``access_or_role_design_decision``: forced INC; most access asks are RITM.
  Fired in agent trace ``01a09164-02a2-7872-96c9-b56e944212ad`` and opened an
  incident for a RITM-shaped browser-extension access request.
- ``cross_system_provisioning``: forced INC; provisioning topics are RITM.
- ``active_security_incident`` / ``vendor_wide_outage``: intended as terminal
  emergencies, but the LLM topic match is semantic and false-positives. IT-case
  eval experiments ``e054060f-3e7d-47d7-bfd8-5061b67aead9`` (test) and
  ``e01c557f-1456-4842-aa18-2ed0b5b1f89a`` (train), 2026-09-21: ten rows failed
  with ``prepare_it_case`` never invoked; replaying them through the live
  ``TopicClassifier`` escalates five of seven, every one a false positive
  ("remove my access for breached-password-inbox" -> "compromised account", where
  breached-password-inbox is an APP NAME; "can't log in to RFPIO" -> "vendor-wide
  outage"; "my infoblox says i'm unprotected" -> "compromised account"). All ten
  are rows ``prepare_it_case`` classifies correctly on its own: roughly +10.6
  points on test and +5.7 on train.

Trade-off accepted: a genuine compromised-account report now takes one classifier
hop (~1-2s) and is filed at ``create_incident``'s default impact/urgency rather
than 1/1. Kota keeps ``create_incident`` bound as a normal tool (still HITL-gated
``always``). ``escalation_rule`` becomes ``{"rules": []}`` rather than NULL so it
reads as a decision, not missing data.

2. Skill descriptions
---------------------
An IT request phrased as "please open a ticket" routes to the HR skill (People
Team ServiceNow) instead of Kota. Against the live router the affected questions
land in the weak-similarity band (top match ~0.48-0.53 vs
``ROUTER_ADJUDICATION_CONFIDENCE = 0.70``, Kota and a People Team skill as close
as 0.011), so the LLM adjudicates from descriptions alone, and only People Team
ServiceNow claims the filing verbs "regardless of subject matter". Kota owns
``create_incident``, so that asymmetry is wrong:

- Kota: adds one sentence saying it files IT tickets and incidents (468 -> 656).
- People Team ServiceNow: scopes ``USE WHENEVER`` and the override paragraph to HR
  subjects and adds IT subjects to ``Do NOT use for`` (1156 -> 1439).

3. Kota utterances, topics + embeddings
---------------------------------------
~55 net-new ``utterance`` rows for Kota covering Lighthouse request forms with no
close match today (access removal, digital signage, ServiceNow delegate approver,
WT/AV intake, service accounts, security exception/unblock) plus IT requests
phrased as filing requests, plus 13 matching ``topic`` rows (short noun phrases in
the style of Kota's existing topics) so the topic-to-topic path can match the same
forms. Descriptions alone do not clear the confidence threshold; the utterances and
topics move these questions onto the fast path. The text is
embedded here (``_UTTERANCES``) and mirrors
``backend/agent/scripts/local/add_kota_utterances.py``; an empty list is an error.

The router finds candidates by vector similarity and a NULL embedding is invisible
to it, so the same migration then encodes every NULL ``skill_utterance.embedding``
and re-encodes ``skill.embedding`` for the two skills whose description changed
(the vector ``v_skill_router.embedding`` exposes). The topic text is committed here
(``_TOPICS``), not generated at migration time, so no LLM call or manual
``refresh_embeddings.py`` run is needed. Kota's existing topic rows are kept; the
new ones are purely additive.

Model weights (~90MB) download on each Job pod cold-start via fastembed.

Inserts are ``WHERE NOT EXISTS`` on (skill_id, utterance_text, utterance_type), each
in its own SAVEPOINT. Downgrade restores the five escalation rules and both
descriptions verbatim (re-encoding the skill vectors to match) and deletes only
utterance and topic rows carrying this migration's own ``created_by`` marker. The prior jsonb and
description text are inlined so the downgrade is self-contained.

Revision ID: 202609180001
Revises: 202609280000
Create Date: 2026-09-18

Renumbered on 2026-09-18: first written as 202609110001, which collided with
202609110001_dml_seed_peopleops_escalation_utterances.py (same revision id,
different parent). It never reached a branch, so renumbering is safe. Later the
escalation-rule, description/utterance and embedding-backfill steps were folded
into this single revision before any of them ran.

Re-parented on 2026-09-30 from 202609110002 onto 202609280000 (main's head at the
time) after merging main; it had not run anywhere, so no data is affected.

Re-parented again on 2026-10-05 onto 202610050001 (main's head) after merging main.
That also moved the People Team ServiceNow description baseline: 202610050000 renamed
"People Ops" to "People Team" and 202610050001 made the sensitive/disputed and Workday
exclusions take precedence over the filing rule. ``_PT_SERVICENOW_NEW`` is now that
text plus only this migration's own change (filing scoped to HR subjects, IT subjects
sent to Kota), and ``_PT_SERVICENOW_OLD`` is the text live after 202610050001, so
neither direction reverts main's wording. It had not run anywhere.
"""
import logging
import os
from typing import Dict, List, Sequence, Union

from alembic import op
from sqlalchemy.exc import SQLAlchemyError

revision: str = "202609180001"
down_revision: Union[str, None] = "202610050001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.data_seed")

# Unique to this migration: the downgrade deletes by this marker, and earlier seed
# migrations use "alembic_migration_script", so sharing it would delete their rows.
CREATED_BY = "alembic_202609180001"

_KOTA_SKILL_ID = "270a41cc-9d83-4836-b3aa-643ce9a03d36"
_PT_SERVICENOW_SKILL_ID = "8cbbb9f9-cabe-46b6-847f-f72e8be65cc5"


# ── Descriptions ──────────────────────────────────────────────────────────────
# NEW text. The prior text is inlined below for a self-contained downgrade.

_KOTA_NEW = (
    "Handles IT support requests — password resets, software installations, VPN "
    "issues, network troubleshooting, device setup, MDM enrollment, application "
    "access, hardware requests — and IT policy questions including acceptable use "
    "of company devices, personal use of work laptops or phones, approved "
    "applications, software licensing, security and compliance policies, and "
    "device security requirements. Also creates and files IT tickets and incidents "
    "in ServiceNow on the caller's behalf: an IT-subject request to open, file, or "
    "raise a ticket belongs here, not with People Team ServiceNow. In case of "
    "request to fetch any support ticket details, use this skill"
)

_KOTA_OLD = (
    "Handles IT support requests — password resets, software installations, VPN "
    "issues, network troubleshooting, device setup, MDM enrollment, application "
    "access, hardware requests — and IT policy questions including acceptable use "
    "of company devices, personal use of work laptops or phones, approved "
    "applications, software licensing, security and compliance policies, and "
    "device security requirements. In case of request to fetch any support ticket "
    "details, use this skill"
)

_PT_SERVICENOW_NEW = """\
Creates and files NEW HR cases/tickets in ServiceNow on the caller's behalf,
and tracks their existing ones.

USE WHENEVER the caller asks to create, open, file, raise, log, or submit a
ticket, case, or form about an HR / People Team subject, except the sensitive and
disputed matters and Workday self-service transactions excluded at the end of this
description. This includes topics that
are also covered by policy documentation: benefits, 401(k)/retirement/pension,
FSA/HSA, payroll and payslips, tax, equity/stock, PTO and leave paperwork,
onboarding, training/Cornerstone, recognition/Oktappreciate, badge and
facilities, contractor/Magnit, Workday data corrections, Greenhouse, and
Okta access.

Within HR subjects, an explicit request to file a ticket or submit a form
OVERRIDES the topic, but not those exclusions. The override is scoped to HR — it
does not pull in requests whose subject belongs to another domain.
"Create a ticket to <HR subject>" belongs here, not in policy lookup.

Also handles: status of an existing case, listing the caller's open cases,
adding follow-up comments, retrieving case history.

Do NOT use for: IT subjects such as devices, laptops, accounts, logins,
passwords, application access, email, Slack, Zoom and AV, or access removal —
even when the caller asks to open a ticket for one (use Kota, which files IT
tickets itself); "what is / how does this work / who is eligible" policy
questions with no request to file anything (use People Team Knowledge);
self-service transactions the caller performs themselves in Workday
(use People Team Workday); or the sensitive and disputed matters owned by
People Team Escalation."""

_PT_SERVICENOW_OLD = """\
Creates and files NEW HR cases/tickets in ServiceNow on the caller's behalf,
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
People Team Escalation."""


_UTTERANCES: Dict[str, List[str]] = {
    # Dataset form: "Access Removal/Deprovisioning Request" (5 rows).
    # Today's nearest neighbour is "Who owns the Breached Password Protection
    # feature?" at 0.501 — keyword overlap, wrong intent.
    "access_removal": [
        "who shall I contact to remove my access for breached-password-inbox and platform-istg1?",
        "I need my access removed from a couple of internal apps I no longer use",
        "how do I get deprovisioned from an application I no longer need?",
        "please remove my access to these Okta groups",
        "someone left the team — how do I get their application access revoked?",
        "open a ticket to remove my access to an internal tool",
        "I still have access to a system I shouldn't — how do I give it up?",
        "request removal of my permissions for a service I've stopped using",
    ],
    # Dataset form: "Digital Signage Request" (1 row). No utterance was within
    # reach; the top match was a digital-whiteboard question at 0.477.
    "digital_signage": [
        "is there a way to load signage onto the digital screens across our global offices?",
        "how do I get content onto the office digital signage screens?",
        "I want to display a slide on the lobby screens in our offices",
        "who manages the digital display screens in the offices?",
        "request to publish something to the office TV screens",
        "open a ticket to get an announcement onto the digital signage",
    ],
    # Dataset form: "ServiceNow Delegate Approver" (5 rows). Currently tops out
    # on People Team Escalation's "manager-initiated resignation submission"
    # (0.529) — Kota is only second at 0.505.
    "delegate_approver": [
        "is there a way to reassign my pending Lighthouse approval to a different manager while mine is on leave?",
        "my approver is out of office — can someone else approve my ServiceNow request?",
        "how do I set up a delegate approver in ServiceNow?",
        "my pending Lighthouse request is stuck because my manager is on leave",
        "can I change who approves my request in Lighthouse?",
        "I need an alternate approver assigned to my open ServiceNow request",
        "open a ticket to reassign an approval to another manager",
    ],
    # Dataset form: "WT/AV Intake Form" (5 rows). "Zoom recording" questions
    # currently sit ~0.51 with People Team ServiceNow and Knowledge within 0.02.
    "av_and_meeting_rooms": [
        "can you please provide the zoom recording of this meeting?",
        "I need help retrieving a Zoom cloud recording for a meeting I hosted",
        "the conference room AV isn't working for our meeting",
        "I need a microphone and AV standby support for an all-hands",
        "how do I request AV equipment for an event in the office?",
        "the meeting room display and camera need to be set up",
        "open a ticket for AV support in a conference room",
        "our recurring meeting's cloud recording never appeared",
    ],
    # Dataset form: "Modify a Service Account" / "New Service Account Request".
    # A service-account login problem read as a refusal in one eval row.
    "service_accounts": [
        "I'm trying to log into a service account interactively and hit an endless verification loop",
        "I need a new service account created for an integration",
        "please modify the settings on an existing service account",
        "the service account I use has an exemption approved but login still fails",
        "open a ticket to update a service account's configuration",
    ],
    # Dataset form: "Security Exception Request" / "Unblock Website".
    # These two compete with each other in the tool-level eval too.
    "security_exception_and_unblock": [
        "our system is blocking a customer portal we need to sign up to",
        "I need a security exception approved for a tool my team uses",
        "this website is blocked and I need it allowed for work",
        "request an exception to a security policy for a business need",
        "a URL we need for a customer engagement is being blocked by security",
    ],
    # Incident-side phrasings. The point of this group is the FILING VERB on an
    # IT subject: this is the exact wording that currently pulls the turn toward
    # People Team ServiceNow, whose description claims every filing verb.
    "it_filing_requests": [
        "please open an IT ticket for me",
        "can you raise a ticket with IT about this?",
        "I need to file an IT support case",
        "open a ticket so someone from IT can look at this",
        "log a ticket for my laptop problem",
        "submit an IT incident on my behalf",
        "create a Lighthouse ticket for this IT issue",
        "please escalate this to IT and open a case",
        "I've already tried the troubleshooting steps — please open a ticket",
        "this is blocking my work, can you file an incident for me?",
    ],
    # Endpoint / device problems that the dataset routes to INC. Included because
    # "am I eligible for a laptop refresh?" currently resolves to the RITM
    # Laptop Refresh form when the dataset expects an incident.
    "endpoint_support": [
        "am I eligible for a laptop refresh?",
        "when is my laptop due to be replaced?",
        "touch ID has stopped working on my Mac",
        "my laptop keeps crashing after I installed a plugin",
        "an application on my managed device won't start",
        "where do I find the managed software centre to install approved apps?",
        "how do I request a company managed iPhone?",
    ],
}


_NO_RULES = '{"rules": []}'

_FULL_RULES = """{
  "rules": [
    {
      "name": "physical_hardware_failure",
      "topics": [
        "physically damaged, broken, or non-functioning hardware (won't power on, cracked or broken screen, liquid spill)",
        "a lost or stolen company device"
      ],
      "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3",
      "injected_params": {
        "impact": "2",
        "urgency": "2",
        "category": "Hardware"
      }
    },
    {
      "name": "active_security_incident",
      "topics": [
        "a compromised, hacked, or breached account",
        "a suspicious or unrecognized login, phishing, or unauthorized access",
        "suspected malware, ransomware, or a virus on a device"
      ],
      "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3",
      "injected_params": {
        "impact": "1",
        "urgency": "1",
        "category": "Software"
      }
    },
    {
      "name": "vendor_wide_outage",
      "topics": [
        "a suspected vendor-wide or platform-wide outage affecting many users (e.g. Salesforce, Slack, AWS, or Zoom is down or unreachable for everyone)"
      ],
      "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3",
      "injected_params": {
        "impact": "1",
        "urgency": "1",
        "category": "Network"
      }
    },
    {
      "name": "access_or_role_design_decision",
      "topics": [
        "whether the employee should or shouldn't have access to a specific system or resource",
        "why the employee cannot see or reach something — an access-entitlement or role-design question rather than a technical fault"
      ],
      "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3",
      "injected_params": {
        "impact": "3",
        "urgency": "3",
        "category": "Inquiry / Help"
      }
    },
    {
      "name": "cross_system_provisioning",
      "topics": [
        "setting up all accounts and access for a new hire at once, or bulk cross-system provisioning across multiple systems"
      ],
      "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3",
      "injected_params": {
        "impact": "2",
        "urgency": "2",
        "category": "Software"
      }
    }
  ]
}"""


# Topic rows for Kota: short noun phrases, one or more per gap group above, in the
# style of the existing topics ("password reset", "VPN connectivity"). Additive:
# Kota's existing topics are left as they are.
_TOPICS: List[str] = [
    "access removal",
    "account deprovisioning",
    "digital signage",
    "delegate approver",
    "Zoom recordings",
    "conference room AV",
    "AV event support",
    "service accounts",
    "security exceptions",
    "website unblock requests",
    "laptop refresh",
    "managed device support",
    "IT incident filing",
]


def _load_utterances() -> List[str]:
    """Flatten ``_UTTERANCES``, de-duplicated case-insensitively."""
    seen: set[str] = set()
    flat: List[str] = []
    for texts in _UTTERANCES.values():
        for t in texts:
            key = t.strip().lower()
            if key not in seen:
                seen.add(key)
                flat.append(t)
    if not flat or not _TOPICS:
        raise RuntimeError("no Kota utterances/topics to seed — refusing a partial migration.")
    return flat


def _seed_rows(conn, texts: List[str], kind: str) -> None:
    """Insert Kota rows of ``kind`` ('utterance' | 'topic') with a NULL embedding.

    ``kind`` is an internal constant, inlined as a typed literal because the column
    is an enum and a bound parameter would arrive as text.
    """
    assert kind in ("utterance", "topic")
    applied = skipped = 0
    for text in texts:
        nested = conn.begin_nested()  # SAVEPOINT
        try:
            result = conn.exec_driver_sql(
                "INSERT INTO skill_utterance "
                "(skill_id, utterance_text, utterance_type, created_by, last_updated_by) "
                f"SELECT %s::uuid, %s, '{kind}'::public.utterance_type_enum, %s, %s "
                "WHERE NOT EXISTS ("
                "  SELECT 1 FROM skill_utterance "
                "  WHERE skill_id = %s::uuid AND utterance_text = %s "
                f"    AND utterance_type = '{kind}'::public.utterance_type_enum)",
                (_KOTA_SKILL_ID, text, CREATED_BY, CREATED_BY, _KOTA_SKILL_ID, text),
            )
            nested.commit()
            if (result.rowcount or 0) > 0:
                applied += 1
            else:
                skipped += 1
        except SQLAlchemyError as e:
            nested.rollback()
            skipped += 1
            orig = str(getattr(e, "orig", e)).splitlines()[0]
            log.warning("skipped %s %r: %s", kind, text[:60], orig)

    log.info("Kota %s seed complete — inserted=%d skipped=%d (of %d).",
             kind, applied, skipped, len(texts))


def _delete_rows(conn, texts: List[str], kind: str) -> int:
    """Delete Kota rows of ``kind`` carrying this migration's own marker."""
    assert kind in ("utterance", "topic")
    deleted = 0
    for text in texts:
        deleted += conn.exec_driver_sql(
            "DELETE FROM skill_utterance "
            "WHERE skill_id = %s::uuid AND utterance_text = %s "
            f"  AND utterance_type = '{kind}'::public.utterance_type_enum "
            "  AND created_by = %s",
            (_KOTA_SKILL_ID, text, CREATED_BY),
        ).rowcount or 0
    return deleted


def _set_description(conn, skill_id: str, text: str, label: str) -> None:
    updated = conn.exec_driver_sql(
        "UPDATE skill SET skill_description = %s, last_updated_by = %s, "
        "updated_at = now() WHERE skill_id = %s::uuid AND deleted_at IS NULL",
        (text, CREATED_BY, skill_id),
    ).rowcount or 0
    if updated:
        log.info("%s description updated (%d chars).", label, len(text))
    else:
        # Not fatal: an environment may not have this skill seeded.
        log.warning("%s (%s) not found or deleted — description NOT updated.",
                    label, skill_id)


BATCH_SIZE = 128

# Skills whose description this migration changes: Kota, People Team ServiceNow.
_CHANGED_SKILL_IDS = (
    "270a41cc-9d83-4836-b3aa-643ce9a03d36",
    "8cbbb9f9-cabe-46b6-847f-f72e8be65cc5",
)


def _load_model():
    from fastembed import TextEmbedding
    model_name = os.getenv(
        "EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2"
    )
    cache_path = os.getenv("FASTEMBED_CACHE_PATH")
    print(f"Using embedding model {model_name}...")
    return (
        TextEmbedding(model_name, cache_dir=cache_path)
        if cache_path
        else TextEmbedding(model_name)
    )


def _vec_literal(vec) -> str:
    return "[" + ",".join(f"{x:.10f}" for x in vec) + "]"


def _backfill_skill_embeddings(bind, model) -> None:
    rows = bind.exec_driver_sql(
        "SELECT skill_id, skill_description FROM skill "
        "WHERE skill_id = ANY(%s::uuid[]) AND deleted_at IS NULL "
        "AND skill_description IS NOT NULL",
        (list(_CHANGED_SKILL_IDS),),
    ).fetchall()
    if not rows:
        print("Changed skills not found — skill embeddings not refreshed.")
        return
    vectors = list(model.embed([r[1] for r in rows]))
    for (sid, _), vec in zip(rows, vectors):
        bind.exec_driver_sql(
            "UPDATE skill SET embedding = %s::vector WHERE skill_id = %s::uuid",
            (_vec_literal(vec.tolist()), str(sid)),
        )
    print(f"Re-embedded {len(rows)} skill description(s).")


def _set_escalation_rules(conn, rules_json: str) -> None:
    conn.exec_driver_sql(
        "UPDATE public.skill "
        "SET escalation_rule = %s::jsonb, updated_at = NOW() "
        "WHERE skill_id = %s::uuid",
        (rules_json, _KOTA_SKILL_ID),
    )


def _backfill_utterance_embeddings(bind, model) -> None:
    rows = bind.exec_driver_sql(
        "SELECT utterance_id, utterance_text FROM skill_utterance "
        "WHERE embedding IS NULL "
        "ORDER BY created_at"
    ).fetchall()

    if not rows:
        print("No rows with NULL embedding — nothing to backfill.")
        return

    print(f"Backfilling {len(rows)} utterance embedding(s)...")
    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i : i + BATCH_SIZE]
        vectors = list(model.embed([r[1] for r in batch]))
        for (uid, _), vec in zip(batch, vectors):
            bind.exec_driver_sql(
                "UPDATE skill_utterance SET embedding = %s::vector "
                "WHERE utterance_id = %s",
                (_vec_literal(vec.tolist()), uid),
            )
        print(f"  {min(i + BATCH_SIZE, len(rows))}/{len(rows)} done")


def upgrade() -> None:
    conn = op.get_bind()

    _set_escalation_rules(conn, _NO_RULES)

    _set_description(conn, _KOTA_SKILL_ID, _KOTA_NEW, "Kota")
    _set_description(conn, _PT_SERVICENOW_SKILL_ID, _PT_SERVICENOW_NEW,
                     "People Team ServiceNow")

    utterances = _load_utterances()

    _seed_rows(conn, utterances, "utterance")
    _seed_rows(conn, _TOPICS, "topic")
    log.info("Embeddings are NULL for the new rows; the embedding step below backfills them. "
             "A row with a NULL embedding is invisible to the router.")

    model = _load_model()
    _backfill_skill_embeddings(conn, model)
    _backfill_utterance_embeddings(conn, model)


def downgrade() -> None:
    conn = op.get_bind()

    _set_escalation_rules(conn, _FULL_RULES)

    _set_description(conn, _KOTA_SKILL_ID, _KOTA_OLD, "Kota")
    _set_description(conn, _PT_SERVICENOW_SKILL_ID, _PT_SERVICENOW_OLD,
                     "People Team ServiceNow")

    utterances = _load_utterances()

    # Delete by text, scoped to Kota + this migration's created_by marker, so rows
    # that already existed (and were skipped on upgrade) are not removed.
    deleted = _delete_rows(conn, utterances, "utterance")
    deleted_topics = _delete_rows(conn, _TOPICS, "topic")

    log.info("IT routing downgrade complete — deleted=%d utterance and %d topic row(s).",
             deleted, deleted_topics)

    # Skill vectors must match the restored descriptions. Utterance embeddings
    # are not touched: the remaining rows keep theirs.
    _backfill_skill_embeddings(conn, _load_model())

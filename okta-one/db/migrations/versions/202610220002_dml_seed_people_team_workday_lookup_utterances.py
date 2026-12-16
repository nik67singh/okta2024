"""dml_seed People Team Workday worker-data utterances, topics and description

Revision ID: 202610220002
Revises: 202610220001
Create Date: 2026-10-22

Adds utterances and topics for worker-data lookups and rewrites the skill
description to cover them. Downgrade deletes this revision's rows and restores
the 202610220001 description unless it has been edited since.
"""
import logging
import math
import os
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "202610220002"
down_revision: Union[str, None] = "202610220001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.data_seed")

_SKILL_ID = "8cbbb9f9-cabe-46b6-847f-f72e8be65cc4"

# Unique to this migration: the downgrade deletes by this marker. 202610220001
# used alembic_202610220001, so sharing a marker would delete its rows.
_ACTOR = "alembic_202610220002"

_BATCH_SIZE = 128

# Grouped by intent for review; flattened and de-duplicated before insert.
_UTTERANCES = {
    "bonus history": [
        "What bonus payments have I received so far this year?",
        "Show me my bonus history in Workday",
        "How much was my last bonus payout?",
        "List the spot bonuses and one-time payments I have been paid",
        "What bonuses did my teammate get this year?",
        "Show me the bonus payments for someone on my team",
    ],
    "worker lookup": [
        "Look up an employee's job title and who they report to",
        "What is Jane Doe's job title and who is her manager?",
        "Find an employee in Workday by last name",
        "Who does this person report to according to Workday?",
        "Search Workday for a worker named Smith",
        "Can you pull up another employee's personal information?",
    ],
    "dependents": [
        "Who are the dependents listed on my record?",
        "Show my dependents and how each one is related to me",
        "Which dependents do I have on file in Workday?",
        "Can you show me the dependents a coworker has on file?",
    ],
    "team and organization": [
        "Who is on my team and how many people report to me?",
        "How many direct reports do I currently have?",
        "Give me a headcount of my direct reports",
        "List the members of my team in Workday",
        "Which organization am I part of in Workday?",
        "Tell me about my org and where it sits in the company",
        "What department and cost center am I assigned to?",
        "Show everyone in my broader organization, including my peers' teams",
        "List all the people under my skip-level manager",
    ],
    "employee ID and hire date": [
        "What is my employee ID and my date of hire?",
        "When did I start at Okta according to Workday?",
        "Look up my worker ID and start date",
    ],
    "phone number update": [
        "Update my phone number in Workday",
        "Change my mobile number on file to a new one",
        "My work phone changed, please update my contact details",
    ],
    "retirement plan enrollment": [
        "Which retirement plan am I enrolled in right now?",
        "What 401(k) plan am I currently contributing to?",
        "Show my retirement plan elections",
        "What retirement plan is my spouse enrolled in?",
    ],
    "compensation": [
        "What is my total compensation package right now?",
        "Break down my current compensation into base, bonus target, and equity",
        "Show my compensation history",
        "How much does my manager make in total compensation?",
        "Show me compensation history for someone who doesn't report to me",
    ],
    "performance goals and ratings": [
        "What goals do I have set for this year in Workday?",
        "Show my current performance goals",
        "List the goals I am being measured on this fiscal year",
        "What goals has my coworker set?",
        "What overall rating did I get on my last performance review?",
        "Show my most recent review results",
        "What was my rating in the last review cycle?",
        "What performance rating did my colleague receive?",
    ],
    "upcoming and team time off": [
        "What time off do I have scheduled for the rest of this month?",
        "Do I have any PTO booked in the next few weeks?",
        "Show me a coworker's time off schedule",
        "Who on my team is out next week?",
        "Which of my direct reports have time off scheduled next week?",
        "Show time off for someone outside my reporting line",
    ],
    "time-off eligibility and holidays": [
        "What kinds of time off am I eligible to take?",
        "Which absence types can I request in Workday?",
        "Am I eligible for a particular leave type like sabbatical or floating holiday?",
        "What company holidays are on the calendar this year?",
        "Which holidays does Okta observe for my location?",
        "List the public holidays I get off this year",
        "Show me the holiday schedule for a past year",
    ],
    "anniversary, promotion and job history": [
        "When is the hire anniversary of one of my direct reports?",
        "What is my direct report's work anniversary date?",
        "How long has my direct report been with the company?",
        "Show the promotion history for my skip-level report",
        "What is the job change history for one of my direct reports?",
        "When was my direct report last promoted?",
        "Show my own job history and past titles",
    ],
}

# Short noun phrases, matching the style of the skill's existing topics
# (e.g. "direct reports", "employment details", "time-off balances").
_TOPICS = (
    "bonus history",
    "worker lookup",
    "manager lookup",
    "dependents",
    "team roster",
    "direct report headcount",
    "organization hierarchy",
    "employee ID",
    "hire date",
    "phone number update",
    "retirement plan enrollment",
    "total compensation",
    "compensation history",
    "performance goals",
    "performance review ratings",
    "upcoming time off",
    "team time-off schedule",
    "time-off eligibility",
    "company holidays",
    "hire anniversaries",
    "promotion history",
    "job change history",
    "other employees' data",
)

# Read by the LLM router and the reasoner's tool schema. The Workday A2A agent
# authorizes each request with the caller's access token, so requests about
# other workers route here instead of being excluded by the description.
_SKILL_DESCRIPTION = (
    "Provides live Workday data and supported self-service transactions for employees and managers. Workday authorizes every request with the caller's own access, so route by subject and operation. Do not avoid this skill because a request concerns another worker; Workday decides what the caller may see or change.\n\n"
    "USE WHEN\n"
    "- The caller asks what Workday records about them: time-off balances, eligible absence types, booked time off and approval status, the company holiday calendar, employment details (employee ID, hire date, position, job and promotion history), organization, department and cost center, compensation including bonus and one-time payment history, benefits and retirement plan enrollment, dependents, personal/contact details, performance goals and review ratings, or available employment/reference letters.\n"
    "- The caller asks about other workers or the organization: an employee's title, manager or record; direct reports and headcount; team time off; reports' work anniversaries, job history and promotions; or the wider organization hierarchy.\n"
    "- The caller wants a supported Workday action: plan, submit, adjust, cancel, or reschedule time off; update a preferred name, home address, or phone number; update a direct report's business title; or request an employment/reference letter.\n\n"
    "DO NOT USE WHEN\n"
    "- The caller wants general policy, program, process, or eligibility guidance, such as how the review cycle works, what the holiday policy is, or how a bonus program works. Use People Team Knowledge. Questions about a specific person's Workday record still belong here.\n"
    "- The caller asks about expenses, expense reports, or reimbursements, including their status or approvals.\n"
    "- The caller asks to create, open, file, raise, log, or submit an HR ticket, case, or form, or to track or comment on an existing case. Use People Team ServiceNow; an explicit case or ticket request overrides the topic.\n"
    "- The requested action is one Workday does not support, such as changing a legal name."
)

# Set by 202610220001; downgrade restores it.
_PREVIOUS_SKILL_DESCRIPTION = (
    "Provides identity-scoped Workday data and supported self-service transactions for employees and managers.\n\n"
    "USE WHEN\n"
    "- The caller asks what is currently recorded in Workday: time-off balances, eligible absence types, booked time off and approval status, employment details, compensation, benefits enrollment, personal/contact details, direct reports, or available employment/reference letters.\n"
    "- The caller wants to perform a supported Workday action: plan, submit, adjust, cancel, or reschedule time off; update a preferred name or home address; update a direct report’s business title; or request an employment/reference letter.\n"
    "- The question is caller-specific, such as “What is my balance/status?”, “What is on file for me?”, or “Change this in Workday.”\n\n"
    "DO NOT USE WHEN\n"
    "- The caller wants general policy, program, process, or eligibility guidance. Use People Team Knowledge. Caller-specific eligibility shown by live Workday data still belongs here.\n"
    "- The caller asks about expenses, expense reports, or reimbursements, including their status or approvals.\n"
    "- The caller asks to create, open, file, raise, log, or submit an HR ticket, case, or form, or to track or comment on an existing case. Use People Team ServiceNow; an explicit case or ticket request overrides the topic.\n"
    "- The requested action is unsupported, such as changing a legal name, managing indirect reports, or changing another worker’s self-service data."
)


def _load_utterances() -> list[str]:
    """Flatten ``_UTTERANCES``, de-duplicated case-insensitively."""
    seen: set[str] = set()
    flat: list[str] = []
    for texts in _UTTERANCES.values():
        for text in texts:
            key = text.strip().lower()
            if key not in seen:
                seen.add(key)
                flat.append(text.strip())
    if not flat or not _TOPICS:
        raise RuntimeError(
            "no People Team Workday utterances/topics to seed — refusing a partial migration."
        )
    return flat


def _seed_rows(conn, texts: list[str], kind: str) -> None:
    """Insert rows of ``kind`` ('utterance' | 'topic') with a NULL embedding."""
    assert kind in ("utterance", "topic")
    inserted = 0
    for text in texts:
        result = conn.exec_driver_sql(
            "INSERT INTO skill_utterance "
            "(skill_id, utterance_text, utterance_type, created_by, last_updated_by) "
            "SELECT %s::uuid, %s, %s::utterance_type_enum, %s, %s "
            "WHERE NOT EXISTS ("
            "  SELECT 1 FROM skill_utterance "
            "  WHERE skill_id = %s::uuid AND utterance_type = %s::utterance_type_enum "
            "    AND lower(utterance_text) = lower(%s))",
            (_SKILL_ID, text, kind, _ACTOR, _ACTOR, _SKILL_ID, kind, text),
        )
        inserted += result.rowcount or 0

    log.info(
        "People Team Workday %s seed complete — inserted=%d existing=%d (of %d).",
        kind, inserted, len(texts) - inserted, len(texts),
    )


def _vector_literal(vector) -> str:
    if len(vector) != 384 or not all(math.isfinite(value) for value in vector):
        raise ValueError("Workday embeddings must have 384 finite dimensions")
    return "[" + ",".join(f"{value:.10f}" for value in vector) + "]"


def _embedding_model():
    from fastembed import TextEmbedding

    model_name = os.getenv(
        "EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2"
    )
    cache_path = os.getenv("FASTEMBED_CACHE_PATH")
    log.info("Loading embedding model %s...", model_name)
    return (
        TextEmbedding(model_name, cache_dir=cache_path)
        if cache_path
        else TextEmbedding(model_name)
    )


def _set_description(bind, model, description: str) -> None:
    """Write ``description`` and its embedding to the skill row."""
    literal = _vector_literal(next(model.embed([description])))
    bind.exec_driver_sql(
        "UPDATE skill SET skill_description = %s, embedding = %s::vector, "
        "updated_at = NOW(), last_updated_by = %s "
        "WHERE skill_id = %s::uuid "
        "AND (skill_description IS DISTINCT FROM %s "
        "OR embedding IS DISTINCT FROM %s::vector)",
        (description, literal, _ACTOR, _SKILL_ID, description, literal),
    )


def _backfill_embeddings(bind, model) -> None:
    """Encode every NULL embedding on this skill's utterance and topic rows."""
    rows = bind.exec_driver_sql(
        "SELECT utterance_id, utterance_text FROM skill_utterance "
        "WHERE skill_id = %s::uuid AND embedding IS NULL "
        "ORDER BY utterance_type, utterance_id",
        (_SKILL_ID,),
    ).fetchall()
    if not rows:
        log.info("No People Team Workday rows with NULL embedding — nothing to backfill.")
        return

    log.info("Backfilling %d embedding(s)...", len(rows))
    for start in range(0, len(rows), _BATCH_SIZE):
        batch = rows[start : start + _BATCH_SIZE]
        vectors = model.embed([text for _, text in batch])
        for (utterance_id, _), vector in zip(batch, vectors, strict=True):
            bind.exec_driver_sql(
                "UPDATE skill_utterance SET embedding = %s::vector, "
                "updated_at = NOW(), last_updated_by = %s "
                "WHERE utterance_id = %s",
                (_vector_literal(vector), _ACTOR, utterance_id),
            )
        log.info("  %d/%d done", min(start + _BATCH_SIZE, len(rows)), len(rows))


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Workday routing embeddings require online migration execution")

    conn = op.get_bind()
    exists = conn.exec_driver_sql(
        "SELECT 1 FROM skill WHERE skill_id = %s::uuid AND deleted_at IS NULL",
        (_SKILL_ID,),
    ).scalar()
    if not exists:
        # Not fatal: an environment may not have this skill seeded.
        log.warning(
            "People Team Workday (%s) not found or deleted — utterance seed skipped.",
            _SKILL_ID,
        )
        return

    _seed_rows(conn, _load_utterances(), "utterance")
    _seed_rows(conn, list(_TOPICS), "topic")
    model = _embedding_model()
    _backfill_embeddings(conn, model)
    _set_description(conn, model, _SKILL_DESCRIPTION)


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Workday routing embeddings require online migration execution")

    conn = op.get_bind()
    deleted = conn.exec_driver_sql(
        "DELETE FROM skill_utterance "
        "WHERE skill_id = %s::uuid AND created_by = %s",
        (_SKILL_ID, _ACTOR),
    ).rowcount or 0
    log.info(
        "People Team Workday lookup utterance seed downgrade complete — deleted=%d row(s).",
        deleted,
    )

    current = conn.exec_driver_sql(
        "SELECT skill_description FROM skill WHERE skill_id = %s::uuid",
        (_SKILL_ID,),
    ).scalar()
    if current != _SKILL_DESCRIPTION:
        log.warning(
            "People Team Workday description missing or edited since %s — not restored.",
            revision,
        )
        return
    _set_description(conn, _embedding_model(), _PREVIOUS_SKILL_DESCRIPTION)
    log.info("Restored the 202610220001 People Team Workday description.")

"""Configure People Team Workday for A2A, creating the skill if absent.

Revision ID: 202610220001
Revises: 202610220000
Create Date: 2026-10-22

Uses the Workday agent URL and connector references verified in DEV.
Copies the description and 34 authored utterances from the manual Workday
setup, reconciles topics with the verified DEV topic set, and refreshes all
Workday routing embeddings. Excludes expense-related routing. Soft-deletes
the skill's tool bindings, which A2A skills do not use; the tools stay
registered and bound to other skills.
Keeps existing policy, prompts, and skill status unchanged. Creates a missing
skill as active in the People category with DEV A2A defaults.
Conflicting A2A configuration fails instead of being overwritten.

Requires online execution and the same 384-dimensional FastEmbed model used
by the agent. Model weights download on a cold cache, as in earlier backfills.
Topic seeding is deterministic and does not call a topic-generation LLM.

Downgrade intentionally retains skill data because it may predate this
revision or have been edited after deployment. The preceding DDL revision
removes a2a_config when the schema itself is downgraded.
"""

import math
import os

from alembic import op


revision: str = "202610220001"
down_revision: str = "202610220000"
branch_labels = None
depends_on = None

_SKILL_ID = "8cbbb9f9-cabe-46b6-847f-f72e8be65cc4"
_CATEGORY_ID = "58679432-c4a7-442d-83bb-3a5bdec816b8"
_A2A_CONFIG = """{
    "agent_card_url": "https://us.agent.workday.com/v1/a2a/osv_okta/6bfadd7c014610000dffae8d77c00000",
    "agent_card_auth": {"method": "okta_bearer", "ref_id_name": "workday"},
    "request_auth": {"method": "okta_bearer", "ref_id_name": "workday"},
    "aws_secret_name": null
}"""

_ACTOR = "alembic_202610220001"
_BATCH_SIZE = 128
_SKILL_DESCRIPTION = (
    "Provides identity-scoped Workday data and supported self-service transactions for employees and managers.\n\n"
    "USE WHEN\n"
    "- The caller asks what is currently recorded in Workday: time-off balances, eligible absence types, booked time off and approval status, employment details, compensation, benefits enrollment, personal/contact details, direct reports, or available employment/reference letters.\n"
    "- The caller wants to perform a supported Workday action: plan, submit, adjust, cancel, or reschedule time off; update a preferred name or home address; update a direct report\u2019s business title; or request an employment/reference letter.\n"
    "- The question is caller-specific, such as \u201cWhat is my balance/status?\u201d, \u201cWhat is on file for me?\u201d, or \u201cChange this in Workday.\u201d\n\n"
    "DO NOT USE WHEN\n"
    "- The caller wants general policy, program, process, or eligibility guidance. Use People Team Knowledge. Caller-specific eligibility shown by live Workday data still belongs here.\n"
    "- The caller asks about expenses, expense reports, or reimbursements, including their status or approvals.\n"
    "- The caller asks to create, open, file, raise, log, or submit an HR ticket, case, or form, or to track or comment on an existing case. Use People Team ServiceNow; an explicit case or ticket request overrides the topic.\n"
    "- The requested action is unsupported, such as changing a legal name, managing indirect reports, or changing another worker\u2019s self-service data."
)
_UTTERANCES = (
    "Change or cancel my existing PTO request",
    "Change my direct reports job title",
    "Update my primary home address in Workday",
    "Change the name I go by at work",
    "Request vacation for me from Monday through Wednesday",
    "What benefits am I enrolled in?",
    "What is my current salary and pay frequency?",
    "Who reports directly to me?",
    "When was I hired and who is my manager?",
    "What is my position, FTE, and management level?",
    "Show my current PTO balance",
    "What personal contact information is on file for me?",
    "Create a proof-of-employment letter for my mortgage",
    "What reference letter templates are available?",
    "What time off do I have booked for next week?",
    "Reschedule my booked vacation to different dates",
    "Can I take a half day off next Friday?",
    "Submit a PTO request for specific dates",
    "Request time off in Workday",
    "Book PTO for August 31",
    "Submit annual leave through Workday",
    "Create a time-off request",
    "What is my paid time-off or leave balance today?",
    "Show my current leave balance.",
    "Submit unpaid leave for these dates.",
    "Request a sick day for today.",
    "Request two hours off this afternoon.",
    "Show my upcoming or booked PTO.",
    "Cancel an approved absence request for one day.",
    "Remove hours from my existing vacation request.",
    "Cancel all of my vacation requests in May.",
    "Request an employment verification letter for a visa or rental application.",
    "Request a certificate of employment with salary details.",
    "Show employment verification or employment-letter templates.",
)
_TOPICS = (
    "absence management",
    "benefits enrollment",
    "business title update",
    "compensation information",
    "direct reports",
    "employment details",
    "employment verification letters",
    "home address update",
    "personal contact details",
    "preferred name update",
    "PTO requests",
    "time-off balances",
    "Workday self-service",
)


def _vector_literal(vector) -> str:
    if len(vector) != 384 or not all(math.isfinite(value) for value in vector):
        raise ValueError("Workday embeddings must have 384 finite dimensions")
    return "[" + ",".join(f"{value:.10f}" for value in vector) + "]"


def _refresh_embeddings(bind) -> None:
    from fastembed import TextEmbedding

    model_name = os.getenv(
        "EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2"
    )
    cache_path = os.getenv("FASTEMBED_CACHE_PATH")
    model = (
        TextEmbedding(model_name, cache_dir=cache_path)
        if cache_path
        else TextEmbedding(model_name)
    )
    rows = [(None, _SKILL_DESCRIPTION)] + bind.exec_driver_sql(
        "SELECT utterance_id, utterance_text FROM skill_utterance "
        "WHERE skill_id = %s::uuid "
        "ORDER BY utterance_type, utterance_id",
        (_SKILL_ID,),
    ).fetchall()

    for start in range(0, len(rows), _BATCH_SIZE):
        batch = rows[start : start + _BATCH_SIZE]
        vectors = model.embed([text for _, text in batch])
        for (utterance_id, _), vector in zip(batch, vectors, strict=True):
            literal = _vector_literal(vector)
            if utterance_id is None:
                bind.exec_driver_sql(
                    "UPDATE skill SET embedding = %s::vector, "
                    "updated_at = NOW(), last_updated_by = %s "
                    "WHERE skill_id = %s::uuid "
                    "AND embedding IS DISTINCT FROM %s::vector",
                    (literal, _ACTOR, _SKILL_ID, literal),
                )
            else:
                bind.exec_driver_sql(
                    "UPDATE skill_utterance SET embedding = %s::vector, "
                    "updated_at = NOW(), last_updated_by = %s "
                    "WHERE utterance_id = %s "
                    "AND embedding IS DISTINCT FROM %s::vector",
                    (literal, _ACTOR, utterance_id, literal),
                )


def _unbind_tools() -> None:
    op.get_bind().exec_driver_sql(
        "UPDATE skill_tool_config SET deleted_at = NOW(), last_updated_by = %s "
        "WHERE skill_id = %s::uuid AND deleted_at IS NULL",
        (_ACTOR, _SKILL_ID),
    )


def _refresh_routing_metadata() -> None:
    bind = op.get_bind()
    bind.exec_driver_sql(
        "UPDATE skill SET skill_description = %s, "
        "updated_at = NOW(), last_updated_by = %s "
        "WHERE skill_id = %s::uuid "
        "AND skill_description IS DISTINCT FROM %s",
        (_SKILL_DESCRIPTION, _ACTOR, _SKILL_ID, _SKILL_DESCRIPTION),
    )
    bind.exec_driver_sql(
        "DELETE FROM skill_utterance "
        "WHERE skill_id = %s::uuid AND utterance_type = 'topic' "
        "AND lower(utterance_text) <> ALL(%s::text[])",
        (_SKILL_ID, [topic.lower() for topic in _TOPICS]),
    )
    for utterance_type, texts in (("utterance", _UTTERANCES), ("topic", _TOPICS)):
        for text in texts:
            bind.exec_driver_sql(
                "INSERT INTO skill_utterance "
                "(skill_id, utterance_text, utterance_type, created_by, last_updated_by) "
                "SELECT %s::uuid, %s, %s::utterance_type_enum, %s, %s "
                "WHERE NOT EXISTS ("
                "SELECT 1 FROM skill_utterance "
                "WHERE skill_id = %s::uuid AND utterance_type = %s::utterance_type_enum "
                "AND lower(utterance_text) = lower(%s))",
                (_SKILL_ID, text, utterance_type, _ACTOR, _ACTOR,
                 _SKILL_ID, utterance_type, text),
            )
    _refresh_embeddings(bind)


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Workday routing embeddings require online migration execution")

    op.get_bind().exec_driver_sql(
        "INSERT INTO skill "
        "(skill_id, skill_name, skill_description, category_id, status, "
        "guardrail_config, created_by, last_updated_by) "
        "SELECT %s::uuid, 'People Team Workday', %s, category_id, 'active', "
        "'{\"pii_policy\": \"allow\"}'::jsonb, %s, %s "
        "FROM skill_category "
        "WHERE category_id = %s::uuid AND deleted_at IS NULL "
        "AND NOT EXISTS (SELECT 1 FROM skill WHERE skill_id = %s::uuid)",
        (_SKILL_ID, _SKILL_DESCRIPTION, _ACTOR, _ACTOR, _CATEGORY_ID, _SKILL_ID),
    )

    op.execute(
        f"""
        DO $$
        DECLARE
            existing_config JSONB;
            desired_config JSONB := '{_A2A_CONFIG}'::jsonb;
        BEGIN
            SELECT a2a_config INTO existing_config
            FROM skill
            WHERE skill_id = '{_SKILL_ID}'::uuid
              AND skill_name = 'People Team Workday'
              AND deleted_at IS NULL
            FOR UPDATE;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'The seeded People Team Workday skill is missing or deleted';
            END IF;

            IF existing_config IS NOT NULL AND existing_config <> desired_config THEN
                RAISE EXCEPTION 'People Team Workday already has a different A2A configuration; review it before upgrading';
            END IF;

            UPDATE skill
            SET a2a_config = desired_config,
                updated_at = NOW(),
                last_updated_by = '{_ACTOR}'
            WHERE skill_id = '{_SKILL_ID}'::uuid
                            AND a2a_config IS DISTINCT FROM desired_config;
        END
        $$
        """
    )
    _unbind_tools()
    _refresh_routing_metadata()


def downgrade() -> None:
    pass
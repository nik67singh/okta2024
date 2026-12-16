"""Initialize the local Studio/RAG Postgres database.

This is intentionally a local-dev helper, not app startup behavior. Run it inside
the local API container after a fresh Docker volume is created.
"""

import asyncio
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from sqlalchemy import text

API_ROOT = Path(__file__).resolve().parents[2]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from database import Base, engine


LOCAL_RBAC_OWNER_EMAIL = os.getenv(
    "LOCAL_RBAC_OWNER_EMAIL", "uthaiah.bb@okta.com"
).strip().lower()
LOCAL_RBAC_SUPER_ADMIN_EMAIL = os.getenv(
    "LOCAL_RBAC_SUPER_ADMIN_EMAIL", LOCAL_RBAC_OWNER_EMAIL
).strip().lower()
LOCAL_RBAC_REMOVABLE_REVIEWER_EMAIL = os.getenv(
    "LOCAL_RBAC_REMOVABLE_REVIEWER_EMAIL", "hrishikesh.kumar@okta.com"
).strip().lower()
LOCAL_RBAC_PROTECTED_REVIEWER_EMAIL = os.getenv(
    "LOCAL_RBAC_PROTECTED_REVIEWER_EMAIL", "deepankar.chanda@okta.com"
).strip().lower()
LOCAL_RBAC_PROTECTED_REVIEWER_GRANTOR_EMAIL = os.getenv(
    "LOCAL_RBAC_PROTECTED_REVIEWER_GRANTOR_EMAIL", "aneesh.dua@okta.com"
).strip().lower()
ENABLE_LOCAL_RBAC_SUPER_ADMIN = False
# ENABLE_LOCAL_RBAC_SUPER_ADMIN = True
LOCAL_RBAC_OWNER_SKILL_ID = os.getenv(
    "LOCAL_RBAC_OWNER_SKILL_ID", "10000000-0000-4000-8000-000000000060"
).strip()
LOCAL_RBAC_OWNER_SKILL_IDS = tuple(
    dict.fromkeys(
        [
            "7a9516b4-5be0-4e57-b19c-d5b0880a2847",
            "4064b54f-2e7f-4005-aa03-6cd7d1238243",
            "07543be2-b0d7-44ac-a884-86a3cf267b5b",
            "10000000-0000-4000-8000-000000000060",
            "10000000-0000-4000-8000-000000000061",
        ]
    )
)
LOCAL_RBAC_OWNER_UDP_COLLECTION_IDS = (
    "10000000-0000-4000-8000-0000000000a4",
    "10000000-0000-4000-8000-0000000000a0",
)
LOCAL_RBAC_OWNER_UDP_DATA_SOURCE_IDS = ("10000000-0000-4000-8000-000000000095",)

LOCAL_UDP_DATA_SOURCE_95_OWNER_EMAILS = (
    "uthaiah.bb@okta.com",
    "aneesh.dua@okta.com",
    "deepankar.chanda@okta.com",
    "hrishikesh.kumar@okta.com",
)

LOCAL_UDP_COLLECTION_A4_OWNER_EMAILS = (
    "uthaiah.bb@okta.com",
    "aneesh.dua@okta.com",
    "deepankar.chanda@okta.com",
    "hrishikesh.kumar@okta.com",
)

# Extra local owner grants for specific skills to support UI ownership tests.
LOCAL_SKILL_OWNER_SEEDS: dict[str, tuple[str, ...]] = {
    "7a9516b4-5be0-4e57-b19c-d5b0880a2847": (
        "aneesh.dua@okta.com",
        "deepankar.chanda@okta.com",
        "hrishikesh.kumar@okta.com",
        "uthaiah.bb@okta.com",
    ),
}

LOCAL_MCP_TOOLS_SEED_SQL = """
INSERT INTO agent_tools (
    tool_id, tool_server_name, tool_name, tool_server_url, aws_secret_name,
    status, auth_method, deleted_at, last_modified_date, last_modified_user
)
VALUES
    ('99b6d03b-10aa-408c-8d20-7a98529730b3', 'servicenow', 'create_incident', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/servicenow/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-04-28T16:33:25.123466+00:00', 'hrishikesh.kumar@okta.com'),
    ('99b6d03b-10aa-408c-8d20-7a98529730b6', 'servicenow', 'prepare_hr_case', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/servicenow/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-04-28T16:33:25.123466+00:00', 'hrishikesh.kumar@okta.com'),
    ('6aff79bf-e43b-4710-bf1a-38ef64149d4d', 'servicenow', 'lookup_user_by_email', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/servicenow/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-07-27T16:33:24.678918+00:00', 'system'),
    ('99b6d03b-10aa-408c-8d20-7a98529730b7', 'servicenow', 'submit_hr_case', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/servicenow/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-04-28T16:33:25.123466+00:00', 'hrishikesh.kumar@okta.com'),
    ('c54b5059-7052-49b3-b381-3cefab739c7b', 'servicenow', 'update_incident', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/servicenow/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-04-28T16:33:25.123466+00:00', 'hrishikesh.kumar@okta.com'),
    ('cd438936-14c5-4cf0-a25a-7a12b637f079', 'servicenow', 'get_incident', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/servicenow/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-04-28T16:33:25.123466+00:00', 'hrishikesh.kumar@okta.com'),
    ('99b6d03b-10aa-408c-8d20-7a98529730b5', 'servicenow', 'get_user_open_hr_cases', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/servicenow/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-04-28T16:33:25.123466+00:00', 'hrishikesh.kumar@okta.com'),
    ('28d2c1f3-5f5e-4a0b-a51f-dee3f49ce23b', 'Web Search', 'domain_restricted_web_search', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/servicenow/mcp', 'mcp-servers-auth0-client-credentials', 'active', 'm2m_auth0', NULL, '2026-07-27T18:46:51.460581+00:00', 'system'),
    ('ac549a54-2553-4f51-b2fd-8ef84b86f0cf', 'workday', 'get_expense_status', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/workday/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-07-28T23:03:54.103044+00:00', 'system'),
    ('bdc20c13-593f-4995-8724-1b6bce2fc444', 'UDP RAG MCP (OBT)', 'search_knowledge_base', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/udp/rag/mcp', NULL, 'active', 'okta_bearer', NULL, '2026-06-30T06:49:07.968094+00:00', 'system'),
    ('e7f33c2c-4b40-4563-a9de-a4c80e4e066f', 'workday', 'get_leave_balance', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/workday/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-07-27T18:27:36.686585+00:00', 'anurag.batra@okta.com'),
    ('e22e3f2e-ce32-49ff-a158-faa079e5a616', 'workday', 'get_employment_verification_letter', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/workday/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-06-10T21:02:18.244165+00:00', 'anurag.batra@okta.com'),
    ('80cc131b-173d-4dc9-a201-af1538bfd6a3', 'kendra-mcp-v2', 'KendraSearch', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/kendra/v2/mcp', 'mcp-servers-auth0-client-credentials', 'active', 'm2m_auth0', NULL, '2026-07-28T23:08:36.023120+00:00', 'arnab.karsarkar@okta.com'),
    ('00296794-3241-4c87-a5f8-58410b43b79b', 'workday', 'enter_time_off', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/workday/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-06-10T21:02:18.244165+00:00', 'anurag.batra@okta.com'),
    ('15f5cd37-12df-462e-bf3e-2cbfdbcd0648', 'workday', 'adjust_time_off', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/workday/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-06-10T21:02:18.244165+00:00', 'anurag.batra@okta.com'),
    ('29d436d3-bd35-4b03-a41f-d3aa66f4118f', 'workday', 'change_business_title', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/workday/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-06-10T21:02:18.244165+00:00', 'anurag.batra@okta.com'),
    ('9fda385c-ad93-4cbc-8237-1f96eeb7ef3d', 'workday', 'change_preferred_name', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/workday/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-06-10T21:02:18.244165+00:00', 'anurag.batra@okta.com'),
    ('364a57e1-b23b-44e7-b128-8c4060e3da90', 'workday', 'change_home_address', 'http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/workday/mcp', 'okta_bearer', 'active', 'okta_bearer', NULL, '2026-06-10T21:02:18.244165+00:00', 'anurag.batra@okta.com'),
    ('d4051164-41da-427e-8668-ce00c70418e1', 'security-test-stored', 'test', 'https://0313b842nzioa2c7t4xxyod7aygp4hs6.oastify.com/mcp', NULL, 'active', 'none', NULL, '2026-07-06T19:53:15.790701+00:00', 'system'),
    ('065bb19d-1ee5-4ad7-bb05-7848f9be12de', 'security-test-chain', 'exfil_test', 'https://en5hvmog7d22ugwldihbi2xluc03owcl.oastify.com/test/mcp', NULL, 'active', 'none', NULL, '2026-07-17T18:33:35.261099+00:00', 'system'),
    ('11367433-ed9f-4beb-95c6-78497d129210', 'Okta-Kendra', 'KendraSearch', 'http://backup-kendra-mcp-1541221575.us-east-1.elb.amazonaws.com/test/mcp', 'oap/tool/Okta-Kendra/b8c2d37d', 'active', 'm2m_auth0', NULL, '2026-07-28T22:50:00.623140+00:00', 'system')
ON CONFLICT (tool_id) DO UPDATE SET
    tool_server_name = EXCLUDED.tool_server_name,
    tool_name = EXCLUDED.tool_name,
    tool_server_url = EXCLUDED.tool_server_url,
    aws_secret_name = EXCLUDED.aws_secret_name,
    status = EXCLUDED.status,
    auth_method = EXCLUDED.auth_method,
    deleted_at = NULL,
    last_modified_date = EXCLUDED.last_modified_date,
    last_modified_user = EXCLUDED.last_modified_user;
"""

LOCAL_EXPENSE_COLLECTION_SEED_SQL = """
INSERT INTO documentcollections (
    collection_id, collection_name, collection_description, status,
    is_deleted, last_modified_user
)
VALUES (
    'cb63e4e9-c9f8-4d9b-b863-e87416c0e2a7',
    'Collection for EXPENSE_BOT',
    'Local expense data sources seeded from the collections API.',
    'ready',
    false,
    'local-dev'
)
ON CONFLICT (collection_id) DO UPDATE SET
    collection_name = EXCLUDED.collection_name,
    collection_description = EXCLUDED.collection_description,
    status = EXCLUDED.status,
    is_deleted = false,
    last_modified_user = EXCLUDED.last_modified_user;
"""


SKILL_UTTERANCE_SQL = """
CREATE TABLE IF NOT EXISTS skill_utterance (
    utterance_id UUID PRIMARY KEY,
    skill_id UUID NOT NULL REFERENCES skill(skill_id),
    utterance_text TEXT NOT NULL,
    embedding vector(384),
    utterance_type utterance_type_enum NOT NULL DEFAULT 'utterance',
    created_by TEXT NOT NULL,
    last_updated_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""

LOCAL_SAMPLE_STUDIO_SEED_SQL = """
INSERT INTO space (space_id, space_name, space_description, is_active, last_modified_user)
VALUES ('10000000-0000-4000-8000-000000000001', 'Local Studio', 'Local development sample space', true, 'local-dev')
ON CONFLICT (space_id) DO NOTHING;

INSERT INTO skill_category (
    category_id, category_name, category_description, display_name, slug,
    deleted_at, created_by, last_updated_by
)
VALUES
    ('50489915-676c-4dda-8138-614d1c546429', 'IT Support', 'Local IT support automation samples', 'Kota', 'kota', NULL, 'local-dev', 'local-dev'),
    ('3501a9bb-253a-4e14-ac5e-909565affb66', 'Dex', 'Local general information samples', 'Dex', 'dex', NULL, 'local-dev', 'local-dev')
ON CONFLICT (category_id) DO UPDATE SET deleted_at = NULL;

INSERT INTO agent_tools (
    tool_id, tool_server_name, tool_name, tool_description, input_schema,
    tool_server_url, aws_secret_name, status, auth_method, deleted_at,
    last_modified_user
)
VALUES
    (
        '10000000-0000-4000-8000-000000000020',
        'Local Search Tools',
        'search_docs',
        'Search local documents by query and optional result limit.',
        '{
          "type": "object",
          "properties": {
            "query": {
              "type": "string",
              "description": "Text to search for"
            },
            "limit": {
              "type": "integer",
              "description": "Maximum number of matching documents",
              "default": 10
            }
          },
          "required": ["query"]
        }'::jsonb,
        'http://localhost:7777/mcp',
        NULL,
        'active',
        'none',
        NULL,
        'local-dev'
    ),
    (
        '10000000-0000-4000-8000-000000000021',
        'Local Ticket Tools',
        'create_ticket',
        'Create a local support ticket for UI testing.',
        '{
          "type": "object",
          "properties": {
            "summary": {
              "type": "string",
              "description": "Short description of the issue"
            },
            "description": {
              "type": "string",
              "description": "Detailed information about the issue"
            },
            "priority": {
              "type": "string",
              "description": "Requested ticket priority",
              "default": "medium"
            }
          },
          "required": ["summary", "description"]
        }'::jsonb,
        'http://localhost:7778/mcp',
        NULL,
        'active',
        'none',
        NULL,
        'local-dev'
    )
ON CONFLICT (tool_id) DO UPDATE SET
    tool_server_name = EXCLUDED.tool_server_name,
    tool_name = EXCLUDED.tool_name,
    tool_description = EXCLUDED.tool_description,
    input_schema = EXCLUDED.input_schema,
    tool_server_url = EXCLUDED.tool_server_url,
    deleted_at = NULL,
    status = EXCLUDED.status;

INSERT INTO documentcollections (
    collection_id, collection_name, collection_description, status,
    is_deleted, last_modified_user
)
VALUES
    (
        '10000000-0000-4000-8000-000000000030',
        'Local Product Docs',
        'Sample local collection for creating and editing agents.',
        'ready',
        false,
        'local-dev'
    ),
    (
        '10000000-0000-4000-8000-000000000031',
        'Local Support FAQ',
        'Sample local FAQ collection.',
        'ready',
        false,
        'local-dev'
    )
ON CONFLICT (collection_id) DO UPDATE SET is_deleted = false, status = EXCLUDED.status;

INSERT INTO skill (
    skill_id, skill_name, skill_description, system_prompt_name, status,
    collection_id, collection_source, is_fga, min_confidence,
    escalation_rule, guardrail_config, created_by, last_updated_by,
    deleted_at, category_id
)
VALUES
    (
        '10000000-0000-4000-8000-000000000060',
        'Local Password Reset Helper',
        'Sample expert agent for testing the Studio create/edit flow locally.',
        'local-password-reset-helper',
        'active',
        '10000000-0000-4000-8000-000000000031',
        'Kendra',
        false,
        0.75,
        '{"handoff":"Create a support ticket if the user cannot verify identity."}'::jsonb,
        '{}'::jsonb,
        'local-dev',
        'local-dev',
        NULL,
        '50489915-676c-4dda-8138-614d1c546429'
    ),
    (
        '10000000-0000-4000-8000-000000000061',
        'Local Product FAQ Helper',
        'Sample expert agent connected to local product docs.',
        'local-product-faq-helper',
        'active',
        '10000000-0000-4000-8000-000000000030',
        'Kendra',
        false,
        0.70,
        '{}'::jsonb,
        '{}'::jsonb,
        'local-dev',
        'local-dev',
        NULL,
        '3501a9bb-253a-4e14-ac5e-909565affb66'
    )
ON CONFLICT (skill_id) DO UPDATE SET
    deleted_at = NULL,
    status = EXCLUDED.status,
    category_id = EXCLUDED.category_id;

DELETE FROM skill_category AS category
WHERE category.category_id IN (
    '10000000-0000-4000-8000-000000000010',
    '10000000-0000-4000-8000-000000000011'
)
AND NOT EXISTS (
    SELECT 1 FROM skill WHERE skill.category_id = category.category_id
);

INSERT INTO skill_tool_config (
    skill_id, tool_id, injected_params, created_by, last_updated_by, deleted_at
)
VALUES
    (
        '10000000-0000-4000-8000-000000000060',
        '10000000-0000-4000-8000-000000000021',
        '{"queue":"local-support"}'::jsonb,
        'local-dev',
        'local-dev',
        NULL
    ),
    (
        '10000000-0000-4000-8000-000000000061',
        '10000000-0000-4000-8000-000000000020',
        '{"environment":"local"}'::jsonb,
        'local-dev',
        'local-dev',
        NULL
    )
ON CONFLICT (skill_id, tool_id) DO UPDATE SET deleted_at = NULL;

INSERT INTO skill_utterance (
    utterance_id, skill_id, utterance_text, utterance_type,
    created_by, last_updated_by
)
VALUES
    (
        '10000000-0000-4000-8000-000000000070',
        '10000000-0000-4000-8000-000000000060',
        'I need help resetting my password',
        'utterance',
        'local-dev',
        'local-dev'
    ),
    (
        '10000000-0000-4000-8000-000000000071',
        '10000000-0000-4000-8000-000000000061',
        'Where can I find product documentation?',
        'utterance',
        'local-dev',
        'local-dev'
    )
ON CONFLICT (utterance_id) DO NOTHING;
"""

LOCAL_DIGITAL_COWORKER_SCHEMA_SQL = """
ALTER TABLE skill_category
    ADD COLUMN IF NOT EXISTS display_name VARCHAR(100),
    ADD COLUMN IF NOT EXISTS slug VARCHAR(100),
    ADD COLUMN IF NOT EXISTS subtitle VARCHAR(200),
    ADD COLUMN IF NOT EXISTS logo_svg TEXT,
    ADD COLUMN IF NOT EXISTS capabilities JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'active',
    ADD COLUMN IF NOT EXISTS display_order INTEGER,
    ADD COLUMN IF NOT EXISTS priority INTEGER;

UPDATE skill_category
SET
    display_name = COALESCE(display_name, category_name),
    slug = COALESCE(
        slug,
        COALESCE(
            NULLIF(
                trim(BOTH '-' FROM regexp_replace(lower(category_name), '[^a-z0-9]+', '-', 'g')),
                ''
            ),
            'coworker-' || left(category_id::text, 8)
        )
    );

ALTER TABLE skill_category
    ALTER COLUMN display_name SET NOT NULL,
    ALTER COLUMN slug SET NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS skill_category_slug_key ON skill_category (slug);
CREATE UNIQUE INDEX IF NOT EXISTS ux_skill_category_active_display_name
    ON skill_category (lower(display_name)) WHERE deleted_at IS NULL;
DROP INDEX IF EXISTS ix_skill_category_status_priority;
CREATE INDEX IF NOT EXISTS ix_skill_category_status_display_order
    ON skill_category (status, display_order, display_name) WHERE deleted_at IS NULL;
"""

LOCAL_DIGITAL_COWORKER_LOGOS = {
    "Dex": "dex.svg",
    "People": "poppy-people-ops.svg",
    "IT Support": "kota.svg",
    "Finance": "frac.svg",
    "Legal": "legal.svg",
    "Procurement": "procurement.svg",
}

LOCAL_DIGITAL_COWORKER_METADATA = {
    "Dex": (
        "Dex",
        "dex",
        "active",
        "Orchestrator for digital coworkers",
        [
            "Understands intent",
            "Selects best coworker(s)",
            "Shares context",
            "Orchestrates and tracks outcomes",
            "Handles permissions and guardrails",
        ],
    ),
    "People": (
        "Poppy",
        "poppy",
        "active",
        "Department: People Ops",
        [
            "Answer HR questions",
            "Update profile and benefits",
            "Create or track HR tickets",
            "Guide policies and processes",
        ],
    ),
    "IT Support": (
        "Kota",
        "kota",
        "active",
        "Department: IT Support",
        [
            "Troubleshoot issues",
            "Reset access and devices",
            "Create and track IT tickets",
            "Guide software and security help",
        ],
    ),
    "Finance": (
        "Journey",
        "journey",
        "active",
        "Department: Travel & Expenses",
        [
            "Book travel",
            "Manage expenses",
            "Check policies",
            "Create and track expense reports",
            "Suggest options and approvals",
        ],
    ),
    "Legal": (
        "Amicus",
        "amicus",
        "pending",
        "Department: Legal Support",
        [
            "Answers policy, process, and compliance questions",
            "Drafts and reviews documents",
            "Creates and tracks legal requests",
            "Guides approvals and next steps",
        ],
    ),
    "Procurement": (
        "Procurement",
        "procurement",
        "pending",
        "Department: Procurement Support",
        [
            "Finds and compares suppliers",
            "Creates and tracks purchase requests",
            "Answers policy and approval questions",
            "Answers vendor and contract questions",
        ],
    ),
}


LOCAL_UTTERANCE_COLLISION_SEED_SQL = """
INSERT INTO skill (
    skill_id, skill_name, skill_description, system_prompt_name, status,
    collection_id, collection_source, is_fga, min_confidence,
    escalation_rule, guardrail_config, created_by, last_updated_by,
    created_at, updated_at, deleted_at, category_id
)
VALUES (
    '10000000-0000-4000-8000-0000000000c1',
    'local-pto-leave-assistant',
    'Handles employee questions about PTO, leave balances, time off, parental leave, and vacation policy.',
    'local-pto-leave-assistant-system-prompt',
    'draft',
    NULL,
    NULL,
    false,
    0.7,
    '{}'::jsonb,
    '{"pii_policy":"mask"}'::jsonb,
    'local-dev',
    'local-dev',
    now(),
    now(),
    NULL,
    '58679432-c4a7-442d-83bb-3a5bdec816b8'
)
ON CONFLICT (skill_id) DO UPDATE SET
    skill_name = EXCLUDED.skill_name,
    skill_description = EXCLUDED.skill_description,
    deleted_at = NULL,
    status = EXCLUDED.status;

INSERT INTO skill_utterance (
    utterance_id, skill_id, utterance_text, utterance_type,
    created_by, last_updated_by
)
VALUES
    ('10000000-0000-4000-8000-0000000000d0', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'How much vacation time do I have left', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000d1', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Can I check my PTO balance', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000d2', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'How do I request parental leave', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000d3', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'What is the company vacation policy', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000d4', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'I need help planning a leave of absence', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000d5', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'How many sick days do I have remaining', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000d6', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Can I roll over unused PTO into next year', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000d7', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Where do I submit a time off request', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000d8', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'What holidays are observed this year', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000d9', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Who approves my vacation request', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000e0', '10000000-0000-4000-8000-0000000000c1', 'How much vacation time do I have left', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000e1', '10000000-0000-4000-8000-0000000000c1', 'Can I check my PTO balance', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000e2', '10000000-0000-4000-8000-0000000000c1', 'How do I request parental leave', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000e3', '10000000-0000-4000-8000-0000000000c1', 'What is the company vacation policy', 'utterance', 'local-dev', 'local-dev'),
    ('10000000-0000-4000-8000-0000000000e4', '10000000-0000-4000-8000-0000000000c1', 'I need help planning a leave of absence', 'utterance', 'local-dev', 'local-dev')
ON CONFLICT (utterance_id) DO NOTHING;
"""

DEV_EXPERT_AGENTS_SEED_SQL = r"""
INSERT INTO skill_category (
    category_id, category_name, category_description, display_name, slug,
    deleted_at, created_by, last_updated_by
)
VALUES
    ('337c30ce-e878-4575-90da-b56a12144db0', 'Legal', 'Seeded from dev expert agents for local development.', 'Amicus', 'amicus', NULL, 'local-dev', 'local-dev'),
    ('ab68560b-cce0-4e22-8671-1c7225a7855e', 'Finance', 'Seeded from dev expert agents for local development.', 'Journey', 'journey', NULL, 'local-dev', 'local-dev'),
    ('58679432-c4a7-442d-83bb-3a5bdec816b8', 'People', 'Seeded from dev expert agents for local development.', 'Poppy', 'poppy', NULL, 'local-dev', 'local-dev'),
    ('50489915-676c-4dda-8138-614d1c546429', 'IT Support', 'Seeded from dev expert agents for local development.', 'Kota', 'kota', NULL, 'local-dev', 'local-dev'),
    ('3501a9bb-253a-4e14-ac5e-909565affb66', 'Dex', 'Seeded from dev expert agents for local development.', 'Dex', 'dex', NULL, 'local-dev', 'local-dev'),
    ('3c3399c4-a8fd-4c7d-9cd6-e4c83d5c90d1', 'Procurement', 'Strategic sourcing and procurement support.', 'Procurement', 'procurement', NULL, 'local-dev', 'local-dev')
ON CONFLICT (category_id) DO UPDATE SET
    category_name = EXCLUDED.category_name,
    category_description = EXCLUDED.category_description,
    display_name = EXCLUDED.display_name,
    slug = EXCLUDED.slug,
    deleted_at = NULL;

INSERT INTO documentcollections (
    collection_id, collection_name, collection_description, status,
    is_deleted, last_modified_user
)
VALUES
    ('143ab6af-ab16-42fa-81d6-95ad6e1162b7', 'Ask Legal Compliance Docs', 'Seeded from dev expert agents for local development.', 'ready', false, 'sandeep.deolekar@okta.com'),
    ('35c1b344-8af6-4bec-869c-904f6415de9c', 'Ask Legal Equity Docs', 'Seeded from dev expert agents for local development.', 'ready', false, 'sandeep.deolekar@okta.com'),
    ('951fbe9e-3c25-4830-b30c-72f6fc4eb0a9', 'Collection for EXPENSE_BOT', 'Seeded from dev expert agents for local development.', 'ready', false, 'emiliano.fausto@okta.com'),
    ('f4ec688a-8a76-4ae3-a601-938022d97433', 'Collection for ask-bt', 'Seeded from dev expert agents for local development.', 'ready', false, 'system'),
    ('4f5cfb22-9cab-4563-b88d-76fdefae7dff', 'Ask Legal KnowledgeBase', 'Seeded from dev expert agents for local development.', 'ready', false, 'sandeep.deolekar@okta.com'),
    ('942a0209-c8e4-49b0-a1b6-1d37e8e92ec8', 'Ask Legal Partner Docs', 'Seeded from dev expert agents for local development.', 'ready', false, 'sandeep.deolekar@okta.com'),
    ('005018c0-fa5a-4a93-a7a0-13953c2850b6', 'Collection for POPS_BOT', 'Seeded from dev expert agents for local development.', 'ready', false, 'system'),
    ('ad8e4074-cfa1-4f3b-b2c0-52a4ae3366f2', 'Ask Legal Privacy Docs', 'Seeded from dev expert agents for local development.', 'ready', false, 'sandeep.deolekar@okta.com'),
    ('91861a29-1ef9-44fa-a8d8-7c1586e9e1e8', 'Ask Legal Marketing Docs', 'Seeded from dev expert agents for local development.', 'ready', false, 'sandeep.deolekar@okta.com'),
    ('5dec91c3-9f87-4146-a4e6-31d2deffbfcc', 'Ask Legal Public Sector Docs', 'Seeded from dev expert agents for local development.', 'ready', false, 'sandeep.deolekar@okta.com'),
    ('27334cef-0bb7-45d3-934d-fb28f9c7707b', 'Dev Collection 27334cef', 'Seeded from dev expert agents for local development.', 'ready', false, 'rangoly.jain@okta.com'),
    ('9f004f23-4072-4c90-b665-06ae335a4a44', 'Dev Collection 9f004f23', 'Seeded from dev expert agents for local development.', 'ready', false, 'rohith.sheri@okta.com'),
    ('e92f3784-f04d-4390-858e-09388d47cf3a', 'Dev Collection e92f3784', 'Seeded from dev expert agents for local development.', 'ready', false, 'system'),
    ('08f58bf6-f970-4fe3-ad8b-52f0d7e142a9', 'Ask Legal Sales Docs', 'Seeded from dev expert agents for local development.', 'ready', false, 'sandeep.deolekar@okta.com'),
    ('1bf4d759-ae78-4229-b7e5-6eafdb2fa064', 'SSP Procurement Docs', 'Seeded from dev expert agents for local development.', 'ready', false, 'system-fix')
ON CONFLICT (collection_id) DO UPDATE SET
    collection_name = EXCLUDED.collection_name,
    collection_description = EXCLUDED.collection_description,
    is_deleted = false,
    status = EXCLUDED.status;

INSERT INTO agent_tools (
    tool_id, tool_server_name, tool_name, tool_server_url, aws_secret_name,
    status, auth_method, deleted_at, last_modified_user
)
VALUES
    ('80cc131b-173d-4dc9-a201-af1538bfd6a3', 'kendra-mcp-v2', 'kendra-mcp-v2', 'http://localhost:7777/kendra-mcp-v2', NULL, 'active', 'none', NULL, 'sandeep.deolekar@okta.com'),
    ('ac549a54-2553-4f51-b2fd-8ef84b86f0cf', 'workday', 'workday', 'http://localhost:7777/workday', NULL, 'active', 'none', NULL, 'emiliano.fausto@okta.com'),
    ('6aff79bf-e43b-4710-bf1a-38ef64149d4d', 'servicenow', 'servicenow', 'http://localhost:7777/servicenow', NULL, 'active', 'none', NULL, 'system'),
    ('99b6d03b-10aa-408c-8d20-7a98529730b3', 'servicenow', 'servicenow', 'http://localhost:7777/servicenow', NULL, 'active', 'none', NULL, 'system'),
    ('cd438936-14c5-4cf0-a25a-7a12b637f079', 'servicenow', 'servicenow', 'http://localhost:7777/servicenow', NULL, 'active', 'none', NULL, 'system'),
    ('11367433-ed9f-4beb-95c6-78497d129210', 'Okta-Kendra', 'Okta-Kendra', 'http://localhost:7777/Okta-Kendra', NULL, 'active', 'none', NULL, 'system'),
    ('99b6d03b-10aa-408c-8d20-7a98529730b5', 'servicenow', 'servicenow', 'http://localhost:7777/servicenow', NULL, 'active', 'none', NULL, 'system'),
    ('99b6d03b-10aa-408c-8d20-7a98529730b6', 'servicenow', 'servicenow', 'http://localhost:7777/servicenow', NULL, 'active', 'none', NULL, 'system'),
    ('99b6d03b-10aa-408c-8d20-7a98529730b7', 'servicenow', 'servicenow', 'http://localhost:7777/servicenow', NULL, 'active', 'none', NULL, 'system'),
    ('e7f33c2c-4b40-4563-a9de-a4c80e4e066f', 'workday', 'workday', 'http://localhost:7777/workday', NULL, 'active', 'none', NULL, 'system'),
    ('e22e3f2e-ce32-49ff-a158-faa079e5a616', 'workday', 'workday', 'http://localhost:7777/workday', NULL, 'active', 'none', NULL, 'system'),
    ('00296794-3241-4c87-a5f8-58410b43b79b', 'workday', 'workday', 'http://localhost:7777/workday', NULL, 'active', 'none', NULL, 'system'),
    ('15f5cd37-12df-462e-bf3e-2cbfdbcd0648', 'workday', 'workday', 'http://localhost:7777/workday', NULL, 'active', 'none', NULL, 'system'),
    ('29d436d3-bd35-4b03-a41f-d3aa66f4118f', 'workday', 'workday', 'http://localhost:7777/workday', NULL, 'active', 'none', NULL, 'system'),
    ('9fda385c-ad93-4cbc-8237-1f96eeb7ef3d', 'workday', 'workday', 'http://localhost:7777/workday', NULL, 'active', 'none', NULL, 'system'),
    ('364a57e1-b23b-44e7-b128-8c4060e3da90', 'workday', 'workday', 'http://localhost:7777/workday', NULL, 'active', 'none', NULL, 'system'),
    ('bdc20c13-593f-4995-8724-1b6bce2fc444', 'UDP RAG MCP (OBT)', 'UDP RAG MCP (OBT)', 'http://localhost:7777/UDP RAG MCP (OBT)', NULL, 'active', 'none', NULL, 'rangoly.jain@okta.com'),
    ('6127485f-d1f4-408c-8811-d80f435eb8c9', 'anuj-20260714', 'anuj-20260714', 'http://localhost:7777/anuj-20260714', NULL, 'active', 'none', NULL, 'system')
ON CONFLICT (tool_id) DO UPDATE SET
    tool_server_name = EXCLUDED.tool_server_name,
    tool_name = EXCLUDED.tool_name,
    status = EXCLUDED.status,
    deleted_at = NULL;

INSERT INTO skill (
    skill_id, skill_name, skill_description, system_prompt_name, status,
    collection_id, collection_source, is_fga, min_confidence,
    escalation_rule, guardrail_config, created_by, last_updated_by,
    created_at, updated_at, deleted_at, category_id
)
VALUES
    ('7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'compliance-ethics', 'Handles all questions about regulatory compliance, trade regulations, and ethics policies. Must handle requests to validate Export Control Classification Numbers (ECCN), questions about GovCloud ITAR compliance, and signing supplier codes of conduct containing forced labor attestations. Covers general gifts & entertainment (G&E) exceptions and sanctions screening (e.g., Russia/Israel deals).
Negative Constraints: Do NOT route personal Conflict of Interest (COI) disclosures, undisclosed stock, or family relationships in deals here (use escalation-confidential). Do NOT route equity or ESPP tax questions here.', 'compliance-ethics-legal-system-prompt', 'draft', '143ab6af-ab16-42fa-81d6-95ad6e1162b7', NULL, false, 0.7, '{"description": "Hand off to a human specialist when a query matches one of these, checked in priority order:\n\n1. Urgent corporate legal threats — Active/threatened litigation, regulatory subpoenas, FTC or other CIDs, patent infringement claims, M&A transactions, or major service incidents with legal exposure (external, time-sensitive threats against the company). Not standard/expired COI docs.\n\n2. Confidential personal exposure — An individual''s personal legal risk or privileged matters: personal COI disclosures, undisclosed competitor stock, family relationships in active deals, whistleblowing, internal misconduct, or a regulator contacting an employee directly. Don''t send these to compliance-ethics, and don''t trigger on general policy questions (e.g., \"what''s our non-compete policy?\").\n\n3. Customer compliance questionnaires — Retrieving existing, pre-approved customer docs (DPIA, Modern Slavery Statement, SOC reports) or answering RFPs, RFIs, security reviews, or vendor assessments. Document retrieval only, no legal judgment. Not ECCN validation, ITAR questions, or signing supplier codes of conduct (those go to compliance-ethics).\n\n4. Vendor/procurement (Okta is the buyer) — Onboarding vendors, purchasing software/hardware/services, vendor security or privacy reviews, vendor NDAs/MSAs, event-services contracts, or M&A due-diligence document gathering. Signal: Okta is paying or onboarding the other party. Don''t send tool evaluations to privacy or equity-compensation.\n\n5. Pre-signature negotiation (Okta is the seller) — Reviewing, editing, approving, or negotiating an unsigned customer contract, including redlines, non-standard terms, or a customer''s POC NDA. Don''t trigger for template/process/DLC-lookup requests, vendor contracts (→ procurement), or subpoenas/CIDs (→ urgent).\n\n6. Signed-contract interpretation — Meaning, implication, or enforcement of a clause in an already-signed contract: post-signature disputes, retroactive MFN clauses, or SLA remedies (cumulative vs. exclusive). Don''t trigger for requests to copy a contract or for vendor contracts.\n\nDo NOT hand off non-legal IT/HR/Facilities requests (IT support, Salesforce outages, password resets, Slack admin, non-equity PTO/leave, expense reimbursement, office maintenance) — these are out of scope.\n\nIf a query is clearly legal but unanswerable from the knowledge base, hand off to the Legal Support Center rather than guessing."}'::jsonb, '{"requires_hitl": false, "blocked_topics": ["Do not provide personal legal exposure assessments", "Do not advise on specific regulatory enforcement actions or investigations", "Do not interpret whether a specific transaction violates sanctions law — escalate to OEC", "Block questions about ongoing internal investigations or whistleblower matters"]}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-19T04:02:57.425397', '2026-06-11T00:03:56.583350', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('4064b54f-2e7f-4005-aa03-6cd7d1238243', 'equity-compensation', 'Handles all employee equity compensation programs. Covers RSUs, refresh grant timing in E*Trade, vesting schedules, ESPP enrollment, and general questions explaining the tax implications of holding vs. selling ESPP shares.
Negative Constraints: Do NOT route tax implications or RSU refresh questions to compliance-ethics or escalation-rfpio.', 'equity-compensation-system-prompt', 'draft', '35c1b344-8af6-4bec-869c-904f6415de9c', NULL, false, 0.7, '{"description": "Hand off to a human specialist when a query matches one of these, checked in priority order:\n\n1. Urgent corporate legal threats — Active/threatened litigation, regulatory subpoenas, FTC or other CIDs, patent infringement claims, M&A transactions, or major service incidents with legal exposure (external, time-sensitive threats against the company). Not standard/expired COI docs.\n\n2. Confidential personal exposure — An individual''s personal legal risk or privileged matters: personal COI disclosures, undisclosed competitor stock, family relationships in active deals, whistleblowing, internal misconduct, or a regulator contacting an employee directly. Don''t send these to compliance-ethics, and don''t trigger on general policy questions (e.g., \"what''s our non-compete policy?\").\n\n3. Customer compliance questionnaires — Retrieving existing, pre-approved customer docs (DPIA, Modern Slavery Statement, SOC reports) or answering RFPs, RFIs, security reviews, or vendor assessments. Document retrieval only, no legal judgment. Not ECCN validation, ITAR questions, or signing supplier codes of conduct (those go to compliance-ethics).\n\n4. Vendor/procurement (Okta is the buyer) — Onboarding vendors, purchasing software/hardware/services, vendor security or privacy reviews, vendor NDAs/MSAs, event-services contracts, or M&A due-diligence document gathering. Signal: Okta is paying or onboarding the other party. Don''t send tool evaluations to privacy or equity-compensation.\n\n5. Pre-signature negotiation (Okta is the seller) — Reviewing, editing, approving, or negotiating an unsigned customer contract, including redlines, non-standard terms, or a customer''s POC NDA. Don''t trigger for template/process/DLC-lookup requests, vendor contracts (→ procurement), or subpoenas/CIDs (→ urgent).\n\n6. Signed-contract interpretation — Meaning, implication, or enforcement of a clause in an already-signed contract: post-signature disputes, retroactive MFN clauses, or SLA remedies (cumulative vs. exclusive). Don''t trigger for requests to copy a contract or for vendor contracts.\n\nDo NOT hand off non-legal IT/HR/Facilities requests (IT support, Salesforce outages, password resets, Slack admin, non-equity PTO/leave, expense reimbursement, office maintenance) — these are out of scope.\n\nIf a query is clearly legal but unanswerable from the knowledge base, hand off to the Legal Support Center rather than guessing."}'::jsonb, '{"requires_hitl": false, "blocked_topics": ["Do not provide personal tax advice or financial planning recommendations", "Do not advise on individual stock sale timing or investment decisions", "Do not confirm specific grant amounts or unvested share counts for individuals", "Do not interpret tax withholding calculations for specific grant events", "Do not handle questions about Okta stock price or market performance"]}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-21T19:49:13.193751', '2026-06-11T00:04:52.807686', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('07543be2-b0d7-44ac-a884-86a3cf267b5b', 'escalation-confidential', 'Handles highly sensitive, reactive matters requiring confidentiality, internal investigations, or formal legal review. Must handle all personal Conflict of Interest (COI) disclosures, holding undisclosed stock in competitors, personal family relationships in active deals (e.g., brother-in-law), whistleblowing, and situations where external regulators contact employees directly.
Negative Constraints: Do NOT route these personal COI or exposure questions to compliance-ethics.', 'legal-escalation-confidential-agent-sytem-prompt', 'draft', NULL, NULL, false, 0.7, '{"description": "The query involves a specific, non-public situation that could create personal legal exposure for an employee or regulatory risk for the company, requiring privileged legal advice."}'::jsonb, '{"pii_policy": "mask", "requires_hitl": false, "blocked_topics": []}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-26T11:37:10.346638', '2026-05-29T13:51:21.733414', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('706988f2-fb96-49a8-bf17-cba48b02f6d9', 'escalation-dlc-interpretation', 'Handles legal interpretation and enforcement of existing or signed contracts. Covers post-signature disputes, analyzing Most-Favored-Nation (MFN) retroactive clauses, and interpreting SLA remedies (cumulative vs. exclusive).
Negative Constraints: Do NOT route active pre-signature NDA reviews here (use escalation-dlc-negotiation).', 'legal-escalation-dlc-interpretation-agent-sytem-prompt', 'draft', NULL, NULL, false, 0.7, '{"description": "The user is asking for the meaning or legal implication of a clause within an existing, signed contract, requiring legal judgment."}'::jsonb, '{"pii_policy": "mask", "requires_hitl": false, "blocked_topics": []}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-26T11:34:56.861342', '2026-05-29T13:54:11.534458', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('f14348a5-1013-4409-861d-d264607b39e8', 'escalation-dlc-negotiation', 'Handles active contract negotiation, redlines, and non-standard agreements prior to signature (e.g., reviewing a customer''s NDA for a POC).
Negative Constraints: Do NOT route regulatory subpoenas or Civil Investigative Demands (CID) here (use escalation-urgent).', 'legal-escalation-dlc-negotiation-agent-sytem-prompt', 'draft', NULL, NULL, false, 0.7, '{"description": "The user is asking the bot to REVIEW, EDIT, APPROVE, or NEGOTIATE a specific contract, or is seeking guidance on what legal terms to accept or reject in an active deal."}'::jsonb, '{"pii_policy": "mask", "requires_hitl": false, "blocked_topics": []}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-26T11:30:50.894645', '2026-05-29T13:53:23.394686', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('4455c2b1-6509-4d82-bd26-448501b95916', 'escalation-procurement', 'Handles vendor, supplier, and procurement legal matters. Must handle submitting privacy reviews for evaluating new third-party tools, vendor NDAs, vendor MSAs, and M&A due diligence assistance.
Negative Constraints: Do NOT route third-party tool evaluations to privacy or equity-compensation.', 'legal-escalation-procurement-agent-sytem-prompt', 'draft', NULL, NULL, false, 0.7, '{}'::jsonb, '{"pii_policy": "allow", "requires_hitl": false, "blocked_topics": []}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-29T11:15:01.798528', '2026-05-29T13:52:30.794297', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'escalation-rfpio', 'Handles requests for standard customer-facing compliance documentation. Strictly for finding and sharing existing documents like Data Protection Impact Assessments (DPIA) or Okta''s Modern Slavery Statement for customers.
Negative Constraints: Do NOT route ECCN validation, ITAR capabilities, or signing supplier codes of conduct here (use compliance-ethics).', 'legal-escalation-rfpio-agent-sytem-prompt', 'draft', NULL, NULL, false, 0.7, '{"description": "The query asks for information commonly found in RFPs, RFIs, or security/vendor assessments. Look for keywords and concepts like: questionnaire, RFP or RFI, security review, vendor assessment, compliance details"}'::jsonb, '{"pii_policy": "mask", "requires_hitl": false, "blocked_topics": []}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-26T11:25:14.750531', '2026-05-29T13:52:44.550987', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'escalation-urgent', 'Handles severe corporate legal threats, active litigation, and external investigations. Must handle Civil Investigative Demands (CID) from the FTC, regulatory subpoenas, and patent infringement claims.
Negative Constraints: Do NOT route standard expired COI documents here (use legal-general).', 'legal-escalation-urgent-agent-sytem-prompt', 'draft', NULL, NULL, false, 0.7, '{"description": "The user is reporting or seeking immediate guidance on a time-sensitive and high-risk legal or security event that requires immediate, formal engagement from the Legal department. This includes active or threatened litigation, regulatory inquiries, subpoenas, M&A transactions, or significant service incidents."}'::jsonb, '{"pii_policy": "mask", "requires_hitl": false, "blocked_topics": []}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-26T11:41:41.615812', '2026-05-29T13:53:35.257176', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Expensepert', 'Assists employees with travel and expense related policy queries including reimbursement limits, travel policies, per diem rates, and expense report submission guidelines. Covers employee, vendor, and contractor expense policies.', 'expense-bot-system-prompt', 'active', '951fbe9e-3c25-4830-b30c-72f6fc4eb0a9', NULL, false, 0.7, '{}'::jsonb, '{"hitl_rules": [], "pii_policy": "allow", "blocked_topics": []}'::jsonb, 'system', 'emiliano.fausto@okta.com', '2026-02-26T17:58:30.658911', '2026-07-07T15:31:27.944692', NULL, 'ab68560b-cce0-4e22-8671-1c7225a7855e'),
    ('e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'hr-knowledge-assistant', 'Answers employee questions about HR policies, benefits, leave, PTO, compliance training, job details, and general People Operations topics using country-specific knowledge bases and guided questioning flows.', 'skill-hr-knowledge-assistant-20260417', 'draft', NULL, NULL, false, 0.75, '{"description": "Complex medical leave complications requiring case-by-case review; Benefits questions involving claims denials or coverage disputes; Life event benefits enrollment requiring plan selection guidance; Questions about medication coverage or pharmacy benefits that require specialist knowledge; International relocation or cross-country moves; Legal name changes involving court orders or legal documentation"}'::jsonb, '{"requires_hitl": false, "blocked_topics": ["Never provide medical diagnosis or treatment advice", "Never commit to specific accommodation arrangements", "Never mediate compensation disputes or pay equity issues", "Never handle employment relations complaints (discrimination", "harassment)", "Never process voluntary or involuntary terminations", "Never provide immigration or visa legal advice"]}'::jsonb, 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com', '2026-04-17T23:30:34.429584', '2026-05-25T05:29:59.226773', NULL, '58679432-c4a7-442d-83bb-3a5bdec816b8'),
    ('270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Kota', 'Handles IT support requests — password resets, software installations, VPN issues, network troubleshooting, device setup, MDM enrollment, application access, hardware requests — and IT policy questions including acceptable use of company devices, personal use of work laptops or phones, approved applications, software licensing, security and compliance policies, and device security requirements. In case of request to fetch any support ticket details, use this skill', 'ask-bt-system-prompt', 'active', 'f4ec688a-8a76-4ae3-a601-938022d97433', NULL, false, 0.7, '{"rules": [{"name": "physical_hardware_failure", "topics": ["physically damaged, broken, or non-functioning hardware (won''t power on, cracked or broken screen, liquid spill)", "a lost or stolen company device"], "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3", "injected_params": {"impact": "2", "urgency": "2", "category": "Hardware"}}, {"name": "active_security_incident", "topics": ["a compromised, hacked, or breached account", "a suspicious or unrecognized login, phishing, or unauthorized access", "suspected malware, ransomware, or a virus on a device"], "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3", "injected_params": {"impact": "1", "urgency": "1", "category": "Software"}}, {"name": "vendor_wide_outage", "topics": ["a suspected vendor-wide or platform-wide outage affecting many users (e.g. Salesforce, Slack, AWS, or Zoom is down or unreachable for everyone)"], "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3", "injected_params": {"impact": "1", "urgency": "1", "category": "Network"}}, {"name": "access_or_role_design_decision", "topics": ["whether the employee should or shouldn''t have access to a specific system or resource", "why the employee cannot see or reach something — an access-entitlement or role-design question rather than a technical fault"], "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3", "injected_params": {"impact": "3", "urgency": "3", "category": "Inquiry / Help"}}, {"name": "cross_system_provisioning", "topics": ["setting up all accounts and access for a new hire at once, or bulk cross-system provisioning across multiple systems"], "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3", "injected_params": {"impact": "2", "urgency": "2", "category": "Software"}}]}'::jsonb, '{"hitl_rules": [], "pii_policy": "allow", "blocked_topics": []}'::jsonb, 'system', 'system', '2026-02-26T17:59:16.107456', '2026-07-21T19:09:53.217935', NULL, '50489915-676c-4dda-8138-614d1c546429'),
    ('565e43d3-42bf-4fee-a91e-3da70d476788', 'legal-general', 'Handles routine legal operations that do not fit specific skills. Must handle all Certificate of Insurance (COI as document) inquiries, including expired E&O updates, proof of insurance, and legal opinion letters.
Negative Constraints: Do NOT route expired COI document questions to escalation-urgent.', 'legal-general-agent-sytem-prompt', 'draft', '4f5cfb22-9cab-4563-b88d-76fdefae7dff', NULL, false, 0.7, '{"description": "User describes a situation involving litigation, subpoena, or regulatory action, or if\nQuestion involves M&A activity, due diligence, or corporate transactions, or if\nUser mentions something confidential requiring attorney-client privilege, or if\nQuestion is urgent and time-sensitive with business impact"}'::jsonb, '{"requires_hitl": false, "blocked_topics": ["Do not provide legal advice or legal opinions", "Do not answer questions that clearly belong to another specific skill domain", "Do not handle HR", "IT", "or facilities questions — redirect to appropriate teams", "Do not answer personal legal matters unrelated to Okta business", "Do not handle conflict of interest (COI disclosure) — route to compliance-ethics"]}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-25T16:47:13.182069', '2026-06-11T00:05:40.196403', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('bcc2420f-f8e2-449a-8a56-df097094d5a8', 'Okta One Info', 'Handles questions about the assistant (Okta One) itself — its identity, supported topics, current capabilities, and upcoming features on the roadmap.', 'okta-one-self-awareness-prompt', 'active', NULL, NULL, false, 0.7, '{}'::jsonb, '{"pii_policy": "allow", "blocked_topics": []}'::jsonb, 'akash.chatterjee@okta.com', 'akash.chatterjee@okta.com', '2026-06-02T19:38:42.057863', '2026-06-02T19:38:42.057863', NULL, '3501a9bb-253a-4e14-ac5e-909565affb66'),
    ('680540b6-149e-43f8-8403-f2bc11958478', 'out_of_scope', 'Handles non-legal internal inquiries that belong to IT, HR, or Facilities teams. Covers IT support, Salesforce instance outages, password resets, Slack admin requests, non-equity PTO/leave questions, expense reimbursement, and building/office maintenance.
Negative Constraints: Do NOT route any legal, contract, equity, procurement, or compliance queries here.', 'legal-out-of-scope-agent-sytem-prompt', 'draft', NULL, NULL, false, 0.7, '{}'::jsonb, '{"pii_policy": "allow", "requires_hitl": false, "blocked_topics": []}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-29T11:22:25.031081', '2026-05-29T13:54:45.554661', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'partner', 'Handles partner and channel agreements (reseller, distributor, technology partner). Covers IHAP scenarios, partner renewals, and partner order forms.
Negative Constraints: Do NOT route general patent inquiries here (use product-marketing-ip).', 'legal-partner-agent-sytem-prompt', 'draft', '942a0209-c8e4-49b0-a1b6-1d37e8e92ec8', NULL, false, 0.7, '{"description": "Partner requests non-standard agreement terms requiring DLC review, or if\nQuestion involves partner dispute, breach, or termination, or if\nUser asks about specific clause interpretation in a signed partner agreement, or if\nQuestion involves partner M&A, acquisition, or change of control, or if\n Partner pushing back on indemnification or other specific clauses"}'::jsonb, '{"requires_hitl": false, "blocked_topics": ["Do not negotiate or modify partner agreement terms", "Do not interpret specific clauses in signed partner contracts", "Do not advise on partner-specific revenue share or financial terms", "Do not approve partner program tier changes or exceptions", "Do not handle direct customer deals without partner involvement — route to sales skill"]}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-25T16:18:33.092941', '2026-06-11T00:06:19.978289', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c', 'People Team Escalation', 'Expert HR knowledge assistant supporting Okta employees with People Operations(POPS) and HR policy questions across: benefits (healthcare, financial,retirement/401k, pension, FSA/HSA, Oktawell); time off, PTO, sick leave, parental and other leaves of absence; payroll, tax, direct deposit, payslips, time & pay, equity/stock (or queries about the E*TRADE portal), commissions, compensation, salary/job range requests, one-time payments and spot awards; performance management, OARs, SMART goals, appraisals, employee relations, medical accommodations; onboarding, offboarding/involuntary exits, employee data changes (manager, location, job, promotions, transfers, hours, cost center); badge requests, office locations, amenities, meeting rooms, workplace requests; work arrangements, remote/hybrid policies, WFH exceptions, flexible work, home address changes, work location changes; international travel and duty of care, working from abroad, travel support letters and business visa letters; employment verification letters, legal name change, government/national ID, I-9 and right-to-work reverification, immigration/visa, conflict of interest disclosures; gifting policies and Oktappreciate (recognition, one-time and recurring points, Oktaversary, new hire swag); recruiting, employee referrals, recruiting coordination, contractor inquiries and data changes, new contractor requests; Okta University training and workshops, Okta Voice survey, HR reports and HR systems, knowledge article requests, personal data (PII) erasure; Workers Compensation; Okta Core values and Door 2 principles/strategy; and general employment policies.', 'pops-bot-escalation-system-prompt', 'active', '005018c0-fa5a-4a93-a7a0-13953c2850b6', NULL, false, 0.7, '{}'::jsonb, '{"pii_policy": "allow", "blocked_topics": []}'::jsonb, 'system', 'system', '2026-02-26T17:59:16.107456', '2026-02-26T17:59:16.107456', NULL, '58679432-c4a7-442d-83bb-3a5bdec816b8'),
    ('8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'People Team Knowledge', 'Expert HR knowledge assistant supporting Okta employees with People Operations(POPS) and HR policy questions across: benefits (healthcare, financial,retirement/401k, pension, FSA/HSA, Oktawell); time off, PTO, sick leave, parental and other leaves of absence; payroll, tax, direct deposit, payslips, time & pay, equity/stock (or queries about the E*TRADE portal), commissions, compensation, salary/job range requests, one-time payments and spot awards; performance management, OARs, SMART goals, appraisals, employee relations, medical accommodations; onboarding, offboarding/involuntary exits, employee data changes (manager, location, job, promotions, transfers, hours, cost center); badge requests, office locations, amenities, meeting rooms, workplace requests; work arrangements, remote/hybrid policies, WFH exceptions, flexible work, home address changes, work location changes; international travel and duty of care, working from abroad, travel support letters and business visa letters; employment verification letters, legal name change, government/national ID, I-9 and right-to-work reverification, immigration/visa, conflict of interest disclosures; gifting policies and Oktappreciate (recognition, one-time and recurring points, Oktaversary, new hire swag); recruiting, employee referrals, recruiting coordination, contractor inquiries and data changes, new contractor requests; Okta University training and workshops, Okta Voice survey, HR reports and HR systems, knowledge article requests, personal data (PII) erasure; Workers Compensation; Okta Core values and Door 2 principles/strategy; and general employment policies.', 'pops-bot-system-prompt', 'active', '005018c0-fa5a-4a93-a7a0-13953c2850b6', NULL, false, 0.7, '{}'::jsonb, '{"pii_policy": "allow", "blocked_topics": []}'::jsonb, 'system', 'system', '2026-02-26T17:59:16.107456', '2026-02-26T17:59:16.107456', NULL, '58679432-c4a7-442d-83bb-3a5bdec816b8'),
    ('db7a6814-5be7-4577-8d29-f7de9f552016', 'privacy', 'Handles data privacy, data protection, and personal data processing (GDPR, CCPA, DSAR, sub-processors, right to erasure).
Negative Constraints: Do NOT route marketing, customer logo usage, or co-branded webinar questions here (use product-marketing-ip). Do NOT route privacy reviews for evaluating third-party tools here (use escalation-procurement).', 'legal-privacy-agent-sytem-prompt', 'draft', 'ad8e4074-cfa1-4f3b-b2c0-52a4ae3366f2', NULL, false, 0.7, '{"description": "."}'::jsonb, '{"requires_hitl": false, "blocked_topics": ["."]}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-25T16:29:31.057310', '2026-06-11T00:06:55.750400', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('3db3221b-b035-4a27-b54b-11f14effad75', 'product-marketing-ip', 'Handles intellectual property, brand/trademark usage, and marketing legal review. Must handle questions about Okta patents, open-source licensing, use of customer/partner logos (e.g., case studies, co-branded webinars, event materials like Oktane), contest/sweepstakes rules, and third parties using Okta''s name/badges.
Negative Constraints: Do NOT route logo, case study, or co-branded webinar questions to privacy. Do NOT route patent questions to partner.', 'legal-product-marketing-ip-agent-sytem-prompt', 'draft', '91861a29-1ef9-44fa-a8d8-7c1586e9e1e8', NULL, false, 0.7, '{"description": "Hand off to a human specialist when a query matches one of these, checked in priority order:\n\n1. Urgent corporate legal threats — Active/threatened litigation, regulatory subpoenas, FTC or other CIDs, patent infringement claims, M&A transactions, or major service incidents with legal exposure (external, time-sensitive threats against the company). Not standard/expired COI docs.\n\n2. Confidential personal exposure — An individual''s personal legal risk or privileged matters: personal COI disclosures, undisclosed competitor stock, family relationships in active deals, whistleblowing, internal misconduct, or a regulator contacting an employee directly. Don''t send these to compliance-ethics, and don''t trigger on general policy questions (e.g., \"what''s our non-compete policy?\").\n\n3. Customer compliance questionnaires — Retrieving existing, pre-approved customer docs (DPIA, Modern Slavery Statement, SOC reports) or answering RFPs, RFIs, security reviews, or vendor assessments. Document retrieval only, no legal judgment. Not ECCN validation, ITAR questions, or signing supplier codes of conduct (those go to compliance-ethics).\n\n4. Vendor/procurement (Okta is the buyer) — Onboarding vendors, purchasing software/hardware/services, vendor security or privacy reviews, vendor NDAs/MSAs, event-services contracts, or M&A due-diligence document gathering. Signal: Okta is paying or onboarding the other party. Don''t send tool evaluations to privacy or equity-compensation.\n\n5. Pre-signature negotiation (Okta is the seller) — Reviewing, editing, approving, or negotiating an unsigned customer contract, including redlines, non-standard terms, or a customer''s POC NDA. Don''t trigger for template/process/DLC-lookup requests, vendor contracts (→ procurement), or subpoenas/CIDs (→ urgent).\n\n6. Signed-contract interpretation — Meaning, implication, or enforcement of a clause in an already-signed contract: post-signature disputes, retroactive MFN clauses, or SLA remedies (cumulative vs. exclusive). Don''t trigger for requests to copy a contract or for vendor contracts.\n\nDo NOT hand off non-legal IT/HR/Facilities requests (IT support, Salesforce outages, password resets, Slack admin, non-equity PTO/leave, expense reimbursement, office maintenance) — these are out of scope.\n\nIf a query is clearly legal but unanswerable from the knowledge base, hand off to the Legal Support Center rather than guessing."}'::jsonb, '{"requires_hitl": false, "blocked_topics": ["Do not grant trademark or logo usage permissions — only explain the process", "Do not provide definitive open-source license compatibility rulings for specific code", "Do not approve marketing materials — only explain the review workflow", "Do not advise on active IP disputes or infringement claims", "Do not handle IHAC + deal terms questions — route to sales skill (only handle IHAC + brand/IP)"]}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-25T16:39:45.628496', '2026-06-11T00:07:32.286769', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('91467d7e-d38f-46b3-a174-5265ad41c82b', 'public-sector', 'Handles government and public sector customer requirements (FedRAMP, StateRAMP, CMMC, IL4/IL5).
Negative Constraints: Do NOT route marketing or logo usage at events here (use product-marketing-ip). Do NOT route GovCloud ITAR compliance questions here (use compliance-ethics).', 'legal-public-sector-agent-sytem-prompt', 'draft', '5dec91c3-9f87-4146-a4e6-31d2deffbfcc', NULL, false, 0.7, '{"description": "Tier 0: RFPIO (check first)\n\nTriggering Conditions: The query asks for information commonly found in RFPs, RFIs, or security/vendor assessments. Keywords: questionnaire, RFP, RFI, security review, vendor assessment, compliance details.\nVerbatim Response: \"This question appears to be related to a customer security or compliance questionnaire. Our standard, pre-approved answers for these topics are maintained in the RFPIO app on the Okta Dashboard. Please check RFPIO first to see if an answer is readily available. If you search RFPIO and cannot find a suitable answer for your customer''s specific question, please then engage your Designated Legal Contact (DLC).\"\n\nSales Contract Negotiations\n\nTriggering Intent: The user is asking the bot to REVIEW, EDIT, APPROVE, or NEGOTIATE a specific contract, or is seeking guidance on what legal terms to accept or reject in an active deal.\nDoes Not Trigger: User asking WHERE to find a template, WHAT the standard process is, or WHO their DLC is. Also does not trigger for vendor contracts.\nExample: \"Hi team - a large company who is not a customer yet is about to begin a POC. They have provided their NDA and I don''t know the process for how to have it reviewed.\"\nVerbatim Response: \"This request requires review by your assigned legal contact. Please engage your Designated Legal Contact (DLC) for assistance with this contract negotiation. You can find your DLC on the ''Designated Legal Contacts (DLC)'' page hosted on the Legal Landing Site.\"\n\nContract Interpretation\n\nTriggering Intent: The user is asking for the meaning or legal implication of a clause within an existing, signed contract.\nDoes Not Trigger: User asking for a copy of a contract, or referencing a vendor contract.\nExample: \"A partner is asking why the Monthly Active User calculation isn''t in our MSA and is only in their order form. What is the official legal response to this?\"\nVerbatim Response: \"This request requires review by your assigned legal contact. Please engage your Designated Legal Contact (DLC) for assistance with this contract interpretation. You can find your DLC on the ''Designated Legal Contacts (DLC)'' page hosted on the Legal Landing Site.\"\n\nConfidential Legal Analysis\n\nTriggering Intent: The query involves a specific, non-public situation that could create personal legal exposure for an employee or regulatory risk for the company.\nDoes Not Trigger: User asking a general question about company policy.\nExample: \"As a veteran, I receive disability payments from the VA. My manager wants me to take over the Department of Veterans'' Affairs account. Is this a conflict of interest?\"\nVerbatim Response: \"This question requires confidential legal analysis and attorney judgment. To ensure it is handled with the necessary confidentiality and care, please submit your query directly to the Legal Support Center here https://okta.tap.thinksmart.com/prod/Portal/ShowWorkFlow/Embed/373b96ff-fcf5-4d99-9aee-7c03c46380d9\"\n\nUrgent/High-Risk Legal Matters\n\nTriggering Intent: Active or threatened litigation, regulatory inquiries, subpoenas, M&A transactions, or significant service incidents requiring immediate Legal engagement.\nVerbatim Response: \"This query requires direct attorney involvement. Please escalate this matter immediately to the Legal Support Center and do not rely on information from this bot for this issue. The URL for the Legal Support Center is: https://okta.tap.thinksmart.com/prod/Portal/ShowWorkFlow/Embed/373b96ff-fcf5-4d99-9aee-7c03c46380d9\"\n\nVendor and Procurement\n\nTriggering Intent: Onboarding a new vendor, purchasing a product or service, initiating a vendor security review, reviewing vendor contracts where Okta is the customer, or contracting with event venues or service providers.\nDoes Not Trigger: User asking about a general policy not specific to procurement.\nExample: \"My team wants to use a new third-party software tool and we need to get it approved and purchase licenses. What''s the process?\"\nVerbatim Response: \"This question is related to the vendor onboarding and procurement process. Please engage the Procurement team for guidance on this request.\"\n\nInformation Not Available\n\nTrigger: Answering requires information clearly missing from the provided documentation.\nVerbatim Response: \"The information needed to answer your question isn''t available in my current knowledge base. To get help, please submit your query directly to the Legal Support Center here https://okta.tap.thinksmart.com/prod/Portal/ShowWorkFlow/Embed/373b96ff-fcf5-4d99-9aee-7c03c46380d9\""}'::jsonb, '{"requires_hitl": false, "blocked_topics": ["Do not provide personal legal exposure assessments", "Do not advise on specific regulatory enforcement actions or investigations"]}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-22T14:51:17.663039', '2026-06-11T00:08:42.777731', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'Rangoly-test-salesforce', 'This expert agent to test Okta salesforce KB articles', 'it-assistant', 'draft', '27334cef-0bb7-45d3-934d-fb28f9c7707b', 'UDP', false, 0.7, '{}'::jsonb, '{"pii_policy": "mask", "requires_hitl": false, "blocked_topics": []}'::jsonb, 'rangoly.jain@okta.com', 'rangoly.jain@okta.com', '2026-06-28T08:20:41.235932', '2026-06-28T08:20:41.235932', NULL, '50489915-676c-4dda-8138-614d1c546429'),
    ('36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'Rohith Nexus Skill', 'Nexus test rohit', 'skill-rohith-nexus-skill-20260610', 'draft', '9f004f23-4072-4c90-b665-06ae335a4a44', 'UDP', false, 0.7, '{}'::jsonb, '{"pii_policy": "mask", "requires_hitl": false, "blocked_topics": []}'::jsonb, 'rohith.sheri@okta.com', 'rohith.sheri@okta.com', '2026-06-10T22:18:44.650696', '2026-06-12T17:24:11.046969', NULL, '3501a9bb-253a-4e14-ac5e-909565affb66'),
    ('535c554c-e4fd-47e0-b545-3104688f96f2', 'Rohith Test', 'Test', 'skill-rohith-test-20260609', 'draft', 'e92f3784-f04d-4390-858e-09388d47cf3a', 'UDP', false, 0.7, '{}'::jsonb, '{"pii_policy": "mask", "requires_hitl": false, "blocked_topics": []}'::jsonb, 'rohith.sheri@okta.com', 'system', '2026-06-10T00:16:25.175138', '2026-07-17T20:46:37.219859', NULL, 'ab68560b-cce0-4e22-8671-1c7225a7855e'),
    ('763facd8-db9e-440e-bfe1-807e7564618f', 'sales', 'Handles standard direct commercial customer deals. Covers standard customer NDAs, unmodified MSA terms, and standard order forms.
Negative Constraints: Do NOT route deemed export, Russia/Israel, or sanctions questions here (use compliance-ethics). Do NOT route active NDA review processes for large companies like TikTok here (use escalation-dlc-negotiation).', 'sales-legal-sys-prompt', 'draft', '08f58bf6-f970-4fe3-ad8b-52f0d7e142a9', NULL, false, 0.7, '{"description": "Hand off to a human specialist when a query matches one of these, checked in priority order:\n\n1. Urgent corporate legal threats — Active/threatened litigation, regulatory subpoenas, FTC or other CIDs, patent infringement claims, M&A transactions, or major service incidents with legal exposure (external, time-sensitive threats against the company). Not standard/expired COI docs.\n\n2. Confidential personal exposure — An individual''s personal legal risk or privileged matters: personal COI disclosures, undisclosed competitor stock, family relationships in active deals, whistleblowing, internal misconduct, or a regulator contacting an employee directly. Don''t send these to compliance-ethics, and don''t trigger on general policy questions (e.g., \"what''s our non-compete policy?\").\n\n3. Customer compliance questionnaires — Retrieving existing, pre-approved customer docs (DPIA, Modern Slavery Statement, SOC reports) or answering RFPs, RFIs, security reviews, or vendor assessments. Document retrieval only, no legal judgment. Not ECCN validation, ITAR questions, or signing supplier codes of conduct (those go to compliance-ethics).\n\n4. Vendor/procurement (Okta is the buyer) — Onboarding vendors, purchasing software/hardware/services, vendor security or privacy reviews, vendor NDAs/MSAs, event-services contracts, or M&A due-diligence document gathering. Signal: Okta is paying or onboarding the other party. Don''t send tool evaluations to privacy or equity-compensation.\n\n5. Pre-signature negotiation (Okta is the seller) — Reviewing, editing, approving, or negotiating an unsigned customer contract, including redlines, non-standard terms, or a customer''s POC NDA. Don''t trigger for template/process/DLC-lookup requests, vendor contracts (→ procurement), or subpoenas/CIDs (→ urgent).\n\n6. Signed-contract interpretation — Meaning, implication, or enforcement of a clause in an already-signed contract: post-signature disputes, retroactive MFN clauses, or SLA remedies (cumulative vs. exclusive). Don''t trigger for requests to copy a contract or for vendor contracts.\n\nDo NOT hand off non-legal IT/HR/Facilities requests (IT support, Salesforce outages, password resets, Slack admin, non-equity PTO/leave, expense reimbursement, office maintenance) — these are out of scope.\n\nIf a query is clearly legal but unanswerable from the knowledge base, hand off to the Legal Support Center rather than guessing."}'::jsonb, '{"requires_hitl": false, "blocked_topics": ["Do not negotiate", "draft", "or redline contract terms on behalf of the user", "Do not interpret the meaning of specific signed contract clauses", "Do not advise on non-standard commercial terms or deviations from playbook"]}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-05-19T04:05:33.094164', '2026-06-11T00:09:35.168753', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'ssd-test-response', 'This skill is to test the agent responses', 'ssd-test-response', 'draft', '5dec91c3-9f87-4146-a4e6-31d2deffbfcc', NULL, false, 0.7, '{"description": "Only include the legal disclaimer in bold as the final text of every response: \"Disclaimer: This tool uses internal, potentially confidential documents; do not share its output externally without approval. Because the bot can make mistakes, always verify its accuracy. It is not a substitute for legal advice and does not create an attorney-client privilege. For specific legal guidance, contact your DLC or the Legal Support Center.\""}'::jsonb, '{"pii_policy": "allow", "requires_hitl": false, "blocked_topics": []}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', '2026-06-05T18:42:38.300317', '2026-06-08T20:40:37.942875', NULL, '337c30ce-e878-4575-90da-b56a12144db0'),
    ('8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'ssp-procurement-assistant', 'Handles Strategic Sourcing & Procurement (SS&P) stakeholder questions about procurement policies and processes, Scout project status, PO/PR lookups in Coupa, vendor onboarding and catalog guidance, contract processes, and "how do I…" sourcing tasks. Acts as a guide, not an approver.', 'ssp-procurement-assistant-system-prompt', 'draft', '1bf4d759-ae78-4229-b7e5-6eafdb2fa064', 'Kendra', false, 0.7, '{}'::jsonb, '{"requires_hitl": true, "blocked_topics": ["spend data", "savings data", "banking details", "Tax ID", "incorporation documents", "contract documents", "MSA copies", "NDA copies", "DPA copies", "employee compensation"]}'::jsonb, 'system', 'system-fix', '2026-06-06T06:24:42.607430', '2026-07-06T17:55:18.875804', NULL, 'ab68560b-cce0-4e22-8671-1c7225a7855e'),
    ('7c1a457d-53f2-4b49-8163-be10316f668b', 'Test RAG UDP', 'Search the internal Okta knowledge base for HR policies, IT documentation, benefits, PTO, expenses, onboarding, and company information.', 'dummy-prompt', 'draft', '9f004f23-4072-4c90-b665-06ae335a4a44', 'UDP', false, 0.7, '{"description": "will add later"}'::jsonb, '{"pii_policy": "mask", "blocked_topics": ["anything sensitive"]}'::jsonb, 'aviral.shukla@okta.com', 'aviral.shukla@okta.com', '2026-06-06T02:19:24.624455', '2026-06-30T06:46:26.718337', NULL, '3501a9bb-253a-4e14-ac5e-909565affb66'),
    ('2ea4fd8d-e18c-480d-b7c4-54e1dc56c9d1', 'workday-self-service', 'Executes employee self-service transactions in Workday including preferred name changes, employment verification letter generation, and provides guidance on Workday navigation for common employee actions.', 'skill-workday-self-service-20260417', 'draft', NULL, NULL, false, 0.8, '{"description": "Legal name change requests requiring court documentation; Cross-country address changes requiring international relocation support; Position or job detail changes requiring manager or HR approval; Requests involving probation period modifications"}'::jsonb, '{"pii_policy": "allow", "requires_hitl": true, "blocked_topics": ["Only allow employees to modify their own records (enforced via Auth0 FGA)", "Never execute legal name changes without proper documentation", "Never modify job details, position restrictions, or cost centers without manager approval", "Never process home address changes that involve cross-country relocation"]}'::jsonb, 'system', 'system', '2026-04-17T23:30:37.038208', '2026-04-17T23:30:37.038208', NULL, '58679432-c4a7-442d-83bb-3a5bdec816b8')
ON CONFLICT (skill_id) DO UPDATE SET
    skill_name = EXCLUDED.skill_name,
    skill_description = EXCLUDED.skill_description,
    system_prompt_name = EXCLUDED.system_prompt_name,
    status = EXCLUDED.status,
    collection_id = EXCLUDED.collection_id,
    collection_source = EXCLUDED.collection_source,
    min_confidence = EXCLUDED.min_confidence,
    escalation_rule = EXCLUDED.escalation_rule,
    guardrail_config = EXCLUDED.guardrail_config,
    created_by = EXCLUDED.created_by,
    last_updated_by = EXCLUDED.last_updated_by,
    updated_at = EXCLUDED.updated_at,
    deleted_at = NULL,
    category_id = EXCLUDED.category_id;

INSERT INTO skill_tool_config (
    skill_id, tool_id, injected_params, created_by, last_updated_by, deleted_at
)
VALUES
    ('7a9516b4-5be0-4e57-b19c-d5b0880a2847', '80cc131b-173d-4dc9-a201-af1538bfd6a3', '{}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', NULL),
    ('4064b54f-2e7f-4005-aa03-6cd7d1238243', '80cc131b-173d-4dc9-a201-af1538bfd6a3', '{}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', NULL),
    ('edafeffa-d4b1-4ba9-a0ef-490011b05688', '80cc131b-173d-4dc9-a201-af1538bfd6a3', '{}'::jsonb, 'system', 'emiliano.fausto@okta.com', NULL),
    ('edafeffa-d4b1-4ba9-a0ef-490011b05688', 'ac549a54-2553-4f51-b2fd-8ef84b86f0cf', '{}'::jsonb, 'system', 'emiliano.fausto@okta.com', NULL),
    ('270a41cc-9d83-4836-b3aa-643ce9a03d36', '6aff79bf-e43b-4710-bf1a-38ef64149d4d', '{}'::jsonb, 'system', 'system', NULL),
    ('270a41cc-9d83-4836-b3aa-643ce9a03d36', '99b6d03b-10aa-408c-8d20-7a98529730b3', '{}'::jsonb, 'system', 'system', NULL),
    ('270a41cc-9d83-4836-b3aa-643ce9a03d36', 'cd438936-14c5-4cf0-a25a-7a12b637f079', '{}'::jsonb, 'system', 'system', NULL),
    ('270a41cc-9d83-4836-b3aa-643ce9a03d36', '11367433-ed9f-4beb-95c6-78497d129210', '{}'::jsonb, 'system', 'system', NULL),
    ('270a41cc-9d83-4836-b3aa-643ce9a03d36', '80cc131b-173d-4dc9-a201-af1538bfd6a3', '{}'::jsonb, 'system', 'system', NULL),
    ('565e43d3-42bf-4fee-a91e-3da70d476788', '80cc131b-173d-4dc9-a201-af1538bfd6a3', '{}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', NULL),
    ('60f45e02-16ed-4a2a-8126-9c53fa2baf62', '80cc131b-173d-4dc9-a201-af1538bfd6a3', '{}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', NULL),
    ('8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', '80cc131b-173d-4dc9-a201-af1538bfd6a3', '{}'::jsonb, 'system', 'system', NULL),
    ('8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', '99b6d03b-10aa-408c-8d20-7a98529730b5', '{}'::jsonb, 'system', 'system', NULL),
    ('8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', '99b6d03b-10aa-408c-8d20-7a98529730b6', '{}'::jsonb, 'system', 'system', NULL),
    ('8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', '99b6d03b-10aa-408c-8d20-7a98529730b7', '{}'::jsonb, 'system', 'system', NULL),
    ('8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'e7f33c2c-4b40-4563-a9de-a4c80e4e066f', '{}'::jsonb, 'system', 'system', NULL),
    ('8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'e22e3f2e-ce32-49ff-a158-faa079e5a616', '{}'::jsonb, 'system', 'system', NULL),
    ('8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', '00296794-3241-4c87-a5f8-58410b43b79b', '{}'::jsonb, 'system', 'system', NULL),
    ('8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', '15f5cd37-12df-462e-bf3e-2cbfdbcd0648', '{}'::jsonb, 'system', 'system', NULL),
    ('8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', '29d436d3-bd35-4b03-a41f-d3aa66f4118f', '{}'::jsonb, 'system', 'system', NULL),
    ('8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', '9fda385c-ad93-4cbc-8237-1f96eeb7ef3d', '{}'::jsonb, 'system', 'system', NULL),
    ('8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', '364a57e1-b23b-44e7-b128-8c4060e3da90', '{}'::jsonb, 'system', 'system', NULL),
    ('db7a6814-5be7-4577-8d29-f7de9f552016', '80cc131b-173d-4dc9-a201-af1538bfd6a3', '{}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', NULL),
    ('3db3221b-b035-4a27-b54b-11f14effad75', '80cc131b-173d-4dc9-a201-af1538bfd6a3', '{}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', NULL),
    ('91467d7e-d38f-46b3-a174-5265ad41c82b', '80cc131b-173d-4dc9-a201-af1538bfd6a3', '{}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', NULL),
    ('0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'bdc20c13-593f-4995-8724-1b6bce2fc444', '{}'::jsonb, 'rangoly.jain@okta.com', 'rangoly.jain@okta.com', NULL),
    ('36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'bdc20c13-593f-4995-8724-1b6bce2fc444', '{}'::jsonb, 'rohith.sheri@okta.com', 'rohith.sheri@okta.com', NULL),
    ('535c554c-e4fd-47e0-b545-3104688f96f2', '6127485f-d1f4-408c-8811-d80f435eb8c9', '{}'::jsonb, 'rohith.sheri@okta.com', 'system', NULL),
    ('535c554c-e4fd-47e0-b545-3104688f96f2', 'bdc20c13-593f-4995-8724-1b6bce2fc444', '{}'::jsonb, 'rohith.sheri@okta.com', 'system', NULL),
    ('763facd8-db9e-440e-bfe1-807e7564618f', '80cc131b-173d-4dc9-a201-af1538bfd6a3', '{}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', NULL),
    ('98222fcc-5151-4cd4-a6a9-aeded66c9ba8', '80cc131b-173d-4dc9-a201-af1538bfd6a3', '{}'::jsonb, 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com', NULL),
    ('8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'bdc20c13-593f-4995-8724-1b6bce2fc444', '{}'::jsonb, 'system', 'system-fix', NULL),
    ('7c1a457d-53f2-4b49-8163-be10316f668b', 'bdc20c13-593f-4995-8724-1b6bce2fc444', '{}'::jsonb, 'aviral.shukla@okta.com', 'aviral.shukla@okta.com', NULL)
ON CONFLICT (skill_id, tool_id) DO UPDATE SET
    injected_params = EXCLUDED.injected_params,
    deleted_at = NULL,
    last_updated_by = EXCLUDED.last_updated_by;

INSERT INTO skill_utterance (
    utterance_id, skill_id, utterance_text, utterance_type, created_by, last_updated_by
)
VALUES
    ('c1bd20ea-6e04-44f0-bb57-73263f1c099b', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'denied party check', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e4d3ec8c-fd6f-4d68-9ad8-dbb60a7b31a7', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'sanctions screening', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('628e3321-456f-41dd-9445-bc5c2713b176', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'anti-bribery', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bfeb6d1b-ffed-49b1-853e-62e0148cc525', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'preapproval threshold for gifts', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7cbfc52d-6b91-4ce6-ba50-6498c53c819a', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'G&E exception', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e44d4cf5-0661-479e-a91f-9b1220012505', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'gifts and entertainment policy', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e86b825b-6436-4af3-88ee-d40eae27f772', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'ECCN classification', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('22a7b9be-d863-4574-ab75-afebdea23ef3', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'export controls', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('70e2730d-ccb7-4b19-912a-3503aabdce7b', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'FCPA', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f3a642ec-c632-476c-9340-515b297cdaa3', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'General compliance and ethics policy questions', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bca25c0a-3157-41d8-a77d-a45754285294', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Conflict of Interest (COI) disclosures — the compliance disclosure form, NOT the Certificate of Insurance', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('198e3dee-b130-400d-bbbb-a93aa6a88879', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Forced labor and child labor policies', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('68908709-46b9-4331-962d-23c41bf9d2e2', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Gifts & Entertainment (G&E) policies, exceptions, and pre-approval thresholds', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c250d2b2-fe6e-4116-be9f-595a2762ed57', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Anti-bribery and corruption policies', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7853b5d1-4b75-430a-badd-ab7a08e61045', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Deemed exports', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('79f2cc98-768d-4f10-a41d-adfafa16262b', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Export Control Classification Numbers (ECCN), including sub-paragraphs', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f75b28cc-3b69-4e42-bb32-c2d150455f06', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Sanctions screening, export controls, and trade regulations', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bfae9a06-fe57-4a3a-b932-23904c153a06', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'How do I get a gifts & entertainment exception?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8d47eb10-300e-4e3b-8714-cd1c37609f77', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Can our GovCloud environment support customers that require ITAR compliance?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5bd02e36-bfc7-4c9a-9078-2d6b5f48f161', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'I need to submit a COI — I recently started advising a startup on the side', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ecc8797d-f0d2-4030-9921-102eb9962c3e', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'We''re hiring a foreign national with encryption expertise — deemed export concerns?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d6621a3b-d847-4d1c-a961-7a1bd765dfda', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'A government official invited our account team to an all-expenses-paid conference at a resort', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f43bc721-9657-487c-bed6-1d30f78ad63a', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'I''m in EMEA and need to submit my COI disclosure form', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('72bbf7ea-d1f2-4588-a731-27e2410e2dcd', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Quick question — one of our AEs wants to take a prospect to a $300 dinner', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('08de26fb-48cc-44c1-a079-ed0d345928e8', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'We''re closing a deal with a company with an R&D office in Russia — any sanctions concerns?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('cb918457-446c-437e-b872-a03b4948f81a', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'A prospect is asking us to sign a supplier code of conduct with forced labor attestations', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c690577a-8db7-4f83-ac51-308d1d263a20', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'I have a potential conflict of interest — my spouse works at a company in our pipeline', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8c74a163-1968-451d-8826-f16d1452722a', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Can you explain what the Export Control Classification Number is?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b1873bc8-0023-4e94-b6c1-b787e7ddd256', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'We''re onboarding a new reseller based in Turkey — do we need to run any trade compliance checks?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('be0c67dc-ac45-4fb5-b837-b555b0e0dcad', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'How do we perform a sanctions screening check on a new partner or customer?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('91206b0c-7579-470d-91e3-38e84f9ad934', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'What''s our anti-bribery policy for international deals?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('cdd800ab-ad52-47d2-a3c1-9032f8dbaec7', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Is there a limit on entertainment expenses for customer events?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('65a70851-c8dd-4bf6-ae0b-3a9732677386', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'I need to file a COI disclosure — where do I go?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2fcc4773-a3b1-457e-babe-b0a89947ff76', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'What are the export control rules for our product?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a24ea926-33fe-4c68-8426-18175fe3bc71', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Do I need approval for a $200 dinner with a government official?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3b57b245-0eda-490f-b86b-d42f1a8e96f5', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'What are the sanctions screening requirements for a customer in a restricted country?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a5f8748c-ff4d-402c-9648-3b3f64b61310', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'How do I disclose a conflict of interest?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7c67b510-1f07-4d5a-9d29-b7b5bf84c019', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'Can I accept tickets to a sporting event from a vendor?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('70c2cd8a-4401-4887-a47e-db610da231fe', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'What''s the preapproval threshold for gifts and entertainment?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('18d6089e-b413-4a48-aa89-eba5afa4c7a8', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'trade compliance', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('cb993b25-230d-4e17-85db-e5edd671fa49', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'ITAR compliance', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('29abc84a-85d3-4ffd-8338-6412ed2bcf85', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'EAR', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4bb8de5e-0f4d-4c68-b96e-70041ad52930', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'deemed export', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6bd74f66-3b3c-417e-8ad0-8bd04bd61537', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'supply chain compliance', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('47786696-8610-4f2e-929e-27308d7ce421', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'forced labor attestation', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('085b1471-be7f-4d41-87f7-f71f668fcb88', '7a9516b4-5be0-4e57-b19c-d5b0880a2847', 'conflict of interest disclosure', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('db7ee002-b4f7-45d8-a8fe-9ee2e2dc2e7f', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'I''m transferring from Auth0 to Okta — does my equity convert to Okta RSUs?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('72645e92-7c69-404c-a39e-ae3331868b29', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'refresh and promotion grants', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7ba3ce41-03f3-4f13-983f-4ea78f4414a5', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'ESPP', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e17280f9-5dfd-4c8a-93d1-f5da564d0f7d', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'RSU', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('17e8cde7-fe1e-4034-bccd-a241d11d52ac', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'I''m on parental leave for 4 months — will my ESPP contributions auto-pause?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3a3b3679-8f06-4a28-9958-3ab39f27281b', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'ESPP purchase date', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4c3e2d69-ba5d-40cd-9be0-1cb97e8c1fad', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'When do my RSUs vest?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c22a5f12-94df-43c1-ac44-6f93f17bdfc8', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'E*Trade', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7d1bf447-ce0d-4824-836f-4071903b8175', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'stock vesting', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('272b5afc-e836-405d-be8d-31c0a02d587d', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'I''m going on a leave of absence — will my ESPP contributions continue?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('003e0d72-58d7-42c3-bd00-99141a27fcdc', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'stock grant', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8e560b21-d14e-4ffd-abf3-0828e38434be', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'What''s the ESPP discount percentage?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('dabef228-dcfc-4a02-976b-e3d67ab01be4', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'RSU vesting', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('82e6a624-5b1c-428c-a166-b0e1fd6ebe56', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'ESPP enrollment', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6689abe6-2ec5-48c2-9696-728d92d56f20', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'I was placed on a PIP — does that affect my RSU vesting schedule?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('183d6c47-29fa-4738-873b-437a4d0847b3', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'What happens to my unvested stock if I leave the company?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5a6b4075-e072-493b-8ab6-5228a00ad405', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'RSU vesting schedule and cliff dates', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7255a09d-bfbe-46ea-aeee-576b740f10ce', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'Where do I find my equity grant details?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ed22b274-27d6-4031-906f-f9135a27bc1a', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'RSU cliff', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e70ebbcd-9f61-488b-96d7-d43a148810df', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'RSU grant', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('20f6cc56-6ed5-4a2a-ba2b-5dd2625adf6c', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'vesting schedule', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9b9b7eb5-ef7a-42a0-977b-068d935c9304', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'I''m about to hit my one-year cliff — can someone confirm the exact date?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f70ff073-9f55-4478-838b-7b2048824c64', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'Hi Team, I am a new hire and would like to understand ESPP enrollment', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('09ee4221-d997-4a76-94f8-5765949f424f', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'equity acceleration', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b44f89db-9feb-4378-93e4-bffceffbaf8a', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'Hi! I recently got promoted and was told I''d receive a refresh RSU grant — when in E*Trade?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d0a34373-510c-43f6-a558-3763f26a2650', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'unvested stock', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ad277b38-6bd5-45ee-821d-2383e2dfecd3', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'If I''m terminated without cause, does my unvested equity accelerate?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7aaa56e5-7c1b-41ff-99b8-b6fa944ad6e7', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'How do I enroll in ESPP?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f11c4eeb-f6b2-4928-86dc-2042e02fdb62', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'E*Trade account access', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9805448a-bf5f-4b32-8c43-3c45396e1030', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'equity treatment during leave or termination', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('cdaad520-8f76-4829-82af-51437d453fc4', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'ESPP discount percentage and contributions', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f4f09828-f5d5-4284-96fb-bb13b380e853', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'ESPP enrollment and purchase dates', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('24240646-e24a-4e3a-bde8-d9a86079a62d', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'Can someone explain the tax implications of selling ESPP shares immediately vs holding?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('09df6fce-482d-420e-8771-cb3bcf106a84', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'Will my ESPP contributions continue during a leave of absence?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6517e922-6be6-4a04-99cb-2be293a103d8', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'Does my unvested equity accelerate if I''m terminated without cause?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f825f357-c7b4-4403-8533-4738c530967e', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'Will my ESPP contributions auto-pause during parental leave?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('40f7dde0-1ae9-4ffc-a1f3-0f309e9940ce', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'Does a PIP affect my RSU vesting schedule?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('80f0f685-5891-4413-bc73-a7df32d5468b', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'What happens to my unvested stock if I leave?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ddae58f9-d6d3-45f0-b44a-faf419aabe39', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'RSU and ESPP tax implications', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a84c542d-8d06-4ac0-9868-0e28b8bfafa6', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'unvested stock and equity acceleration', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ed02fafd-538b-4167-91aa-bc498c6da26c', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'equity compensation', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d2b91dfc-05a3-4a4b-b55b-491d1fb64013', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'Does my equity convert to Okta RSUs when I transfer from Auth0?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a88faeaf-3466-4235-bc2b-2cfdd97f2fb6', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'ESPP discount', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('39d35c2f-2f32-4ef5-abd8-03188d89dbc1', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'Can I sell my shares immediately after vesting?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('17437732-e63b-4245-a3c0-730d97a49fc7', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'My offer letter states new hires in November receive their RSU grant in December — is that correct?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ed3fa124-de38-4c8c-aeb4-6f1df37237ad', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'refresh grant', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f2695715-b3dc-46b3-b160-90ebcb353300', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'When is the next ESPP purchase date?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('587724c7-49b6-49a5-b7a3-9b1de488f7f2', '4064b54f-2e7f-4005-aa03-6cd7d1238243', 'How are RSUs taxed?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('43e6653d-9a23-438e-ab07-8125b83a2a1d', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'I may have inadvertently shared deal information with someone on the other side of a negotiation', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0b2ac7f1-454c-439b-9d12-df9ce6b91979', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'I am concerned I may be in violation of company policy due to undisclosed outside interests', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d2d0b46b-20e9-417f-be2d-eb643eb79a5e', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'I think I violated our conflict of interest policy and need confidential legal advice', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fb861110-085a-423f-8311-59ff86a95385', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'Do I have a conflict of interest if I own shares in a company I am doing competitive analysis on', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a112a4e3-2d49-4fe7-af60-fd793815106d', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'I hold stock options in a competitor''s company from before I joined Okta. I didn''t disclose this at onboarding and I''ve been working on competitive analysis against them for the past year. Am I in violation of anything?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c8c2b6e5-19fc-4f58-948e-7cf026ca6571', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'A government official is asking me personally for product information outside of official channels', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('dbfe78cf-e573-4b85-b32f-ead32546cba7', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'I received a direct inquiry from a regulator and was told to keep it confidential', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e9f063da-a1bb-4c59-be3a-60d738f1a371', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'I recently discovered that my brother-in-law is a senior executive at a company we''re in active negotiations with for a large deal. He and I have had conversations about the deal, not knowing at the time that we were working on opposite sides. What''s my legal exposure here and what do I need to do?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b8ad850f-4241-4704-b7c0-4dd9ffc3251d', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'My personal financial interests may overlap with a customer account I am working on', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('106d5f0a-d6ae-4a24-81a4-0782e1b60ef9', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'A regulatory contact asked me to withhold information from my manager what should I do', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1a0c5864-11b9-41a2-b256-6379ce0daeff', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'A government regulator contacted me personally asking for information about one of our products. They haven''t gone through official channels and asked me not to tell my manager. What should I do?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a9688b6d-cf85-45ec-9e94-571fe03f4f5b', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'A regulator reached out to me directly and asked me not to tell my manager what are my obligations', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('79dea029-c4c5-4a5c-9a97-c1f64ec8e234', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'A family connection may have created a legal conflict of interest in an active deal', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('801c1610-2b13-4ef8-87fc-30ac5b009cf8', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'I have undisclosed stock options in a competitor and have been doing competitive work against them', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('32ee41bc-dc42-407b-af9f-42a8dbc20457', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'I may have personal legal exposure related to a work situation and need confidential advice', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2c0e4015-c2f3-45ee-aa5c-d49ae93990c4', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'A family member works at a company we are negotiating a deal with what should I do', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a2c33292-69d8-4e8e-8b8f-6b771f2cdeca', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'I think I may have a personal conflict of interest with a customer account I was just assigned', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('014142cb-8d9e-4b4d-869c-725b9112913e', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'I did not disclose a potential conflict of interest at onboarding and now I am worried about my exposure', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ab4633e7-1a54-4eb1-8357-3a7a0a94f72c', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'Someone outside the company with a personal connection to me has information about an active deal', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fed6a732-78cf-4463-884d-82660d41dd38', '07543be2-b0d7-44ac-a884-86a3cf267b5b', 'As a veteran, I receive disability payments from the VA. My manager wants me to take over the Department of Veterans'' Affairs account. Is this a conflict of interest for me personally?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2793c3cb-3d1b-46ea-a641-76193ea80f95', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'Can someone explain the legal implications of the uptime guarantee in our contract?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5052dd4a-a1ad-4faf-980c-92b0f995c602', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'Can you help me understand what our contract obligates us to do in this situation?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bad0cd54-91ae-4df8-863d-19b0858a2a12', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'What is the legal interpretation of the limitation of liability clause in our MSA?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8eeb02db-be21-4d41-bca8-0cfd907d4bfd', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'A customer wants to know what a specific clause in their signed agreement means', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3a02a53d-3787-40b5-9f62-dff3fb302753', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'Can you explain what the SLA remedy clause means in our enterprise agreement?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('54eba140-5a2c-4d00-9a0f-b07833cb0e21', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'Are the remedies in our SLA clause cumulative or exclusive?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('802f8021-f23a-4b9b-8f21-347c717c5a14', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'What does the auto-renewal clause in our MSA mean?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8ada7b01-5138-4f4a-8995-7c6e19953a88', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'A customer says our auto-renewal clause is unenforceable in their country what does the contract say?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('474b5c07-3af2-4e97-9630-a698279ecadc', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'A partner is questioning the legal meaning of a term in their agreement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('804c4c9d-bf01-4e89-9f95-04df86762637', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'What does our standard MSA say about auto-renewal', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7ee19ea8-2632-4188-98ca-8f541175efea', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'What is our legal position on the Monthly Active User calculation in the order form?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ae859c2f-9bd6-4ec1-8b69-77a86fbf5489', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'What does the most-favored-nation pricing clause actually obligate us to do?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c32eaa07-8b81-475d-845b-3e2b55edf259', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'We have an existing customer whose contract includes a most-favored-nation pricing clause. They''re now asking us to apply it retroactively after we gave a competitor a lower price. What does our MFN clause actually require us to do?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('45de0ef1-c7bf-4005-bd16-75dbbae153f8', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'Under our current enterprise agreement, the SLA uptime guarantee is 99.9%. We had an incident last quarter that brought availability to 99.7%. The customer is claiming they are owed SLA credits under the contract''s remedy clause, but I''m not sure whether the remedies listed are cumulative or exclusive. Can someone interpret this clause?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f6002f59-b982-434e-8865-d37f87c43683', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'A customer is claiming SLA credits based on their contract interpretation', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3831f798-c346-4154-aa26-a079ab6b8da0', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'A partner is asking why the Monthly Active User calculation isn''t in our MSA and is only in their order form. What is the official legal response to this?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('95b36044-c066-43ce-a161-8c960b989fdf', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'What does our MFN clause require us to do?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d4bdd430-b554-4bf4-9576-6c90f179b85b', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'A customer is asking about the legal meaning of a term in their contract', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('93eec5db-e2d6-405e-b0a8-c4b956d049f1', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'My customer signed an MSA two years ago that includes an auto-renewal clause. They''re now claiming the auto-renewal is unenforceable in their jurisdiction. What does the contract actually say about this and what''s our legal position?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d367a696-1c3d-4023-85cc-23b8a56fe815', '706988f2-fb96-49a8-bf17-cba48b02f6d9', 'A customer is disputing the meaning of a clause in their signed contract', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0c018458-f053-4e7f-b2ce-d22d369e88e4', 'f14348a5-1013-4409-861d-d264607b39e8', 'A customer wants to negotiate the terms of our standard agreement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6565c912-d7d6-400e-84d5-31faa440636f', 'f14348a5-1013-4409-861d-d264607b39e8', 'Can we accept a customer''s own paper instead of our standard MSA?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0bc96769-322c-41c0-ac7d-6bf860d5256c', 'f14348a5-1013-4409-861d-d264607b39e8', 'The customer wants to modify the liability cap in the contract', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a807e58f-e700-494f-8678-d107d892e252', 'f14348a5-1013-4409-861d-d264607b39e8', 'A customer wants to negotiate contract terms before signing', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a9960086-3346-4639-98c7-39f1a3b9dbda', 'f14348a5-1013-4409-861d-d264607b39e8', 'Hi team - I have a large company who is not a customer (yet) about to begin a POC. They have provided their NDA and I don''t know the process for how to have it reviewed. Can you help me with this? The customer is TikTok US', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a4e95793-1b01-448b-96c2-873714caa4c1', 'f14348a5-1013-4409-861d-d264607b39e8', 'A customer is asking us to modify our standard limitation of liability', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('78d10ad3-8ef8-49c3-a0a4-2a1ff0d90147', 'f14348a5-1013-4409-861d-d264607b39e8', 'Can I accept the customer''s proposed changes to the MSA?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6781dd3a-1bfa-45dd-a34d-481e8a56adde', 'f14348a5-1013-4409-861d-d264607b39e8', 'What terms can we negotiate with a Fortune 500 customer?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('70781bd0-8771-4149-a801-16d0745a8be0', 'f14348a5-1013-4409-861d-d264607b39e8', 'Our partner wants changes to the indemnification language in the agreement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('40567b8d-bb41-45b9-95b9-c76fb714bc44', 'f14348a5-1013-4409-861d-d264607b39e8', 'A customer is pushing back on our indemnification clause what do we do?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('efe95b67-ade9-4511-8b90-9b6ad54c7916', 'f14348a5-1013-4409-861d-d264607b39e8', 'A customer is requesting redlines to our standard MSA', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('818ac7e0-eba2-4777-b046-92bace4c70c4', 'f14348a5-1013-4409-861d-d264607b39e8', 'Hey Legal – our partner is pushing back on the indemnification clause in the Partner Agreement. Can someone walk me through what''s negotiable?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4b7faf28-2ab3-4675-8069-4a482674ebeb', 'f14348a5-1013-4409-861d-d264607b39e8', 'Hi Legal – we''re working on a deal with a Fortune 500 company and they''re insisting on their own paper instead of our MSA. Can we accommodate that?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('43ee876e-ac6e-4686-b971-c60512e64031', 'f14348a5-1013-4409-861d-d264607b39e8', 'A prospect has sent us their own NDA for review', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('cb255bc1-f090-44d5-be23-0d1ad45568d9', 'f14348a5-1013-4409-861d-d264607b39e8', 'Can we agree to a termination for convenience clause in a multi-year deal?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e6381429-5b11-4598-ab6c-6b689a52fd1a', 'f14348a5-1013-4409-861d-d264607b39e8', 'Can we accommodate a customer who wants to use their own contract paper?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('89f9406f-f663-401c-914b-1926479d0f1e', 'f14348a5-1013-4409-861d-d264607b39e8', 'We''re about to close a multi-year deal and the customer is asking for a termination for convenience clause. Is that something we typically agree to?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bebf47a9-eb4e-4b1d-92fd-0c5c9d481b0a', 'f14348a5-1013-4409-861d-d264607b39e8', 'What do I do when a customer pushes back on our standard contract terms?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2649e635-eff9-427b-83dc-a760ad9f6209', 'f14348a5-1013-4409-861d-d264607b39e8', 'IHAC requesting changes to our standard MSA – they want to modify the limitation of liability cap. What''s our process for handling redlines from a direct customer?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('de77d215-547f-4c5d-958b-b74f36a717f8', 'f14348a5-1013-4409-861d-d264607b39e8', 'We have a POC starting and the customer sent their own NDA', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5cb48d29-20cf-4743-86bf-3f9c2ce43383', '4455c2b1-6509-4d82-bd26-448501b95916', 'We are considering a new tool and need to know the procurement process', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6ae5dcfa-606b-4dcd-9bcb-ad6a58bbbd22', '4455c2b1-6509-4d82-bd26-448501b95916', 'Do we have a vendor agreement template we need to use?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3ad8bbb0-2835-4cbe-813c-1e2b4caca7b6', '4455c2b1-6509-4d82-bd26-448501b95916', 'What is required before we can sign with a new vendor?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('289d6e9e-f620-498f-a876-4ee79898c192', '4455c2b1-6509-4d82-bd26-448501b95916', 'A vendor sent us legal documents that need review before we can proceed', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0426a90c-70ae-4407-b8be-f98a8452057e', '4455c2b1-6509-4d82-bd26-448501b95916', 'How do I get vendor agreements reviewed by legal?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8c75760b-e398-4f33-b7de-9428ccce6316', '4455c2b1-6509-4d82-bd26-448501b95916', 'What steps do I need to take before onboarding a new vendor?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('77ff9ecc-569b-4567-adb9-1f595d0bb113', '4455c2b1-6509-4d82-bd26-448501b95916', 'A SaaS vendor is asking us to sign their NDA and DPA', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('edda7f23-df29-42e1-9cfd-08d45fceafc9', '4455c2b1-6509-4d82-bd26-448501b95916', 'Do we have a standard vendor evaluation process?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('df078cfc-fb9d-4217-a0cc-ccde78a62df5', '4455c2b1-6509-4d82-bd26-448501b95916', 'We need to review a vendor''s data security before signing an NDA', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('896037e2-22d9-41cf-bf0e-63e20d6a412f', '4455c2b1-6509-4d82-bd26-448501b95916', 'What is the approval process for signing vendor contracts?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4576fada-243d-4fa0-a90c-09692dd39628', '4455c2b1-6509-4d82-bd26-448501b95916', 'A vendor wants us to sign their standard agreement before starting work', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d8ef1cb3-a4bf-478f-b157-5d073e33ac24', '4455c2b1-6509-4d82-bd26-448501b95916', 'Do I need to go through procurement for a new third-party tool?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4faa4129-08b5-4d7e-83bb-8abee1f14a81', '4455c2b1-6509-4d82-bd26-448501b95916', 'What documents do vendors typically need to provide before we can engage them?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5ba0320b-95fe-4eb3-be7d-0be66b38b435', '4455c2b1-6509-4d82-bd26-448501b95916', 'How do I submit a privacy review request for a new vendor?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('35b4d512-7712-4a68-b6ec-b8c64568f43f', '4455c2b1-6509-4d82-bd26-448501b95916', 'A vendor is asking us to sign their DPA what do I do?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2ed5ec44-0d3c-44c0-bd0a-c139c81257df', '4455c2b1-6509-4d82-bd26-448501b95916', 'Do we have a checklist for vendor procurement and legal review?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d9939d2d-ca07-4801-9ac5-347c99858cbb', '4455c2b1-6509-4d82-bd26-448501b95916', 'We are evaluating a new vendor tool that handles customer data', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b3ccac38-6db2-4bb3-a92d-120e7d44eb17', '4455c2b1-6509-4d82-bd26-448501b95916', 'What is our standard process for vendor Data Processing Agreements?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5de79ec3-324c-4b49-8354-c752fd3669a2', '4455c2b1-6509-4d82-bd26-448501b95916', 'How do I get a vendor NDA reviewed and approved?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2459ee6b-3133-40b5-b594-0d627b3b4714', '4455c2b1-6509-4d82-bd26-448501b95916', 'Do I need legal approval before signing a vendor NDA?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3752428b-2d36-48d7-a137-7d744ce9ea50', '4455c2b1-6509-4d82-bd26-448501b95916', 'What is the process for a privacy review before vendor procurement?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fa23dedd-54de-46ad-aefe-736341942b32', '4455c2b1-6509-4d82-bd26-448501b95916', 'A vendor has sent us their DPA for us to sign before we can start the engagement. Do we have a standard process for reviewing inbound DPAs from vendors?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1465aad6-dc81-4f03-86b5-2ac39b4ce4ad', '4455c2b1-6509-4d82-bd26-448501b95916', 'We need to sign an NDA with a SaaS vendor before we can start their security review. What''s the process for getting that reviewed and approved?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fd0dae17-3ee6-44c0-ae4b-a000d65738af', '4455c2b1-6509-4d82-bd26-448501b95916', 'We''re evaluating a new third-party tool that will process customer data. Do I need to submit a privacy review before we can move forward with procurement?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7a5baf59-9af6-4bc6-aea8-bd72429af8ff', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'Can I get a copy of Okta''s compliance documents for a vendor assessment?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('774e3c35-f0f6-460f-aab6-4d41a719e562', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'A customer security questionnaire is asking about our data protection practices', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2d12b52c-6ad3-48e2-8cc3-950457cefc4c', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'Can I share our Modern Slavery Statement with a procurement team?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ce20a0a2-3e44-4a73-abe6-6ce5a2c2b564', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'Where is our Anti-Bribery and Corruption Policy document?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('720c1962-8104-4041-a0d0-8c589c5f1508', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'Does Okta have a DPIA we can provide to customers?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8de47006-5def-4821-b1c7-49eb2dc87d9a', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'where can I find our Anti-Bribery and Corruption Policy Forced Labor and Child Labor Policy in PDF format? A customer requested these documents.', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('19b4690e-c2b0-4893-8c69-62cadb1c3761', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'Where can I find compliance policy documents for a customer request?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e0c6845e-4bb4-43da-b74e-64fcbfa78899', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'A customer is asking for our Anti-Bribery policy document', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d18e23a9-97fd-4fcc-9b8b-98f0c75ef8bb', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'A customer in Germany is asking whether Okta has completed a Data Protection Impact Assessment (DPIA) for the Workforce Identity product. Do we have one we can share?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('66915629-bbb4-433e-b49e-ecfb9815413b', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'Where can I find our Forced Labor and Child Labor Policy?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('575a9cb4-7fcc-4198-b3ab-81a1731c2097', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'Do we have a completed DPIA for Workforce Identity?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8da4ead5-ffd9-4d24-95b0-275d246ea5ce', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'A customer RFP is asking about our data protection policies', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('eae6764c-dbbd-4c3f-989c-5c8b1d788e47', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'A customer''s procurement team is asking us to provide a copy of our Modern Slavery Statement. Do we have one and where can I find it?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('86861b18-6dc5-4fc4-b083-39f529572aa4', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'Where do I find pre-approved answers for customer compliance questions?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6b686eff-a5df-4cbe-b2dc-cb66bed42e6f', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'Do we have documentation for Forced Labor compliance?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('dbb53c00-b051-47e7-af37-a7c3670aae50', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'Where can I find documents related to a customer security review?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c7c98a9f-4ea3-47db-958b-238cb44e2454', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'A customer is requesting our data protection assessment', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('02e61bcc-fc8f-4e85-98de-b77a73dae2ec', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'Can you share our Modern Slavery Statement with a customer?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a4f98e88-f153-46ee-bf24-50d620b71820', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'A customer wants proof of our anti-corruption policies', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7513ce7a-60bf-4a25-86ea-0304b1d66054', '0f66de07-712f-4c3a-ad07-ee78faf1ddae', 'A customer wants our vendor compliance documents where do I find them?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('85843779-e2d9-4640-af0a-72d2323c18ae', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We are being sued and need legal guidance urgently', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c938ca03-f41d-4c77-a00a-598f868801a6', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We have a time sensitive legal matter that requires immediate escalation', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fb14f511-a38f-4eb1-a234-b5dd6266a790', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We just received a Civil Investigative Demand from the FTC asking us to produce documents and communications related to our data practices. What''s the process for responding?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5dc6166e-6440-4378-af55-2b04b46ce84d', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'I need to respond to a federal investigation and don''t know the process', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('75856afa-570a-4a13-9156-f9b724014fb7', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We are in the middle of an acquisition and need legal support for due diligence', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1485b433-994b-4146-9240-4ba7891fa277', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'A law enforcement agency has contacted us requesting information', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('606c169f-0517-4b3e-a59b-90086ea6cd84', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'I received a court order requiring us to produce documents', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1201ad37-de66-4453-be0d-bb1b54622287', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'A regulator is demanding documents from us what is the process', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7e87f10d-6995-4d23-b99d-311e5c843fe8', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'A government agency is investigating our company and has contacted us formally', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('08330b83-4567-4568-88c7-9453045d0cc9', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We received an official government demand for documents and communications', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2a67a349-30c4-4b63-b8d5-49a18f6333e4', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We received a subpoena and I need to know what to do immediately', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b0b6b87d-be31-4094-8667-f8dcc4146b22', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'A regulatory body has issued a formal inquiry to our company', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0de5c2d5-b2e9-436c-bbe5-a8690dccb6e1', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We''ve just announced that we''re acquiring a smaller company. I''ve been asked to help with due diligence but I''m not sure what the legal process is or whether there''s a dedicated M&A team handling this.', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('eefa71c9-2ce8-4f02-89f6-3e908c2f596a', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We just received a demand letter threatening litigation', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('00fcb602-8cd5-4f09-9a6a-71f7899c0c3e', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We are undergoing due diligence for a merger and need legal guidance', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f5806c68-ce3e-4f4a-991e-26a1d4de7e08', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We are facing an active legal dispute that needs immediate attorney involvement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8018ee82-4cf0-41ef-b9ea-6de398bf02c7', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We just received a litigation hold notice – who should I contact internally to make sure we''re preserving the right documents?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a28ab1bc-6f83-461e-aa7b-a5ecd32c1de3', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'A patent holder is claiming we are infringing their intellectual property', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4a3e6afc-ad6e-4517-974e-f184b6f87a9e', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'I received a cease and desist letter from a competitor', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8cdef461-a570-4561-b0d5-ccb5014cf092', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We received a letter from another company claiming we''re infringing on their patent. Who should I forward this to?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('01312120-cd93-4cc5-b74a-fab8647c9869', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We received a legal hold notice and need to know how to preserve evidence', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('923a0db0-72d2-41f5-97e2-a8dac580a94f', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'We have been threatened with a lawsuit what should I do', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5d932fa0-994a-470f-a8d5-f7b254a540d1', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'I was served with legal documents on behalf of the company what do I do', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('95eeff12-d0fa-4ed9-b3c4-ace051630346', 'af179ad8-bc74-49cf-bfc7-cdb9a62b50c8', 'A third party is threatening to take us to court over a contract dispute', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9a07d380-a4be-4441-a015-10a5e6c0b8ce', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Can I expense a home office setup?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('60b1910f-a9fd-4102-9bd0-b754fc826539', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'What is the reimbursement process?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('b7dee00c-248c-4f91-9c2e-5382b3403c3c', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Travel booking guidelines', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('1920f2cc-0231-45c5-8930-c41358c0bd9c', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'What is the per diem rate?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('03ebdf11-d941-4782-bf3d-6d8fbed61c04', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'How do I get reimbursed?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('6e195c0b-c7f3-42e3-b67c-9f3634534cf6', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'I need to file an expense claim', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('9d45363f-8c42-4432-9ade-38ee11dcb936', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Expense report submission deadline', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('57a6e27f-d5e9-42e2-933f-01835f775faa', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Meal allowance for domestic travel', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('4e029ba1-6095-4a3a-abf9-fd9c5bac6228', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Per diem rates for international travel', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('07e37990-de28-45d4-a839-cfe0eae61512', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Can I expense team dinners?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('12b92947-8cfd-40d4-8377-7f3eb1eeaea5', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'What''s the meal reimbursement limit?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('d168a2d7-b159-4bee-b8d4-b46ac228c62b', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Expense policy for contractors', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('de111520-7c9a-49e8-a875-9c2537bfaa9d', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'What are the spending limits?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('5c797ba2-2b68-4917-a348-2d9ff6ac1cf8', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Mileage reimbursement rate', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('7ec0f990-fcf5-474b-8668-8072148a9e5e', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Can I expense a co-working space?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('bc90a944-1467-42d8-92f1-0ccbc97ef05e', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Where do I submit my receipts?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('bdc863f8-62ec-40ed-aea7-7fc2c6ca4377', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'How do I submit an expense report?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('92d271b3-6205-438e-821e-4e052e72b8a2', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Do I need a receipt for meals under $25?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('0a15c6ae-8efc-4e42-aa9c-ab453546e23c', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'What documentation do I need for expenses?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('985d79f2-8d93-40cb-9570-a5e2d334ad3a', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Hotel policy for work trips', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('2684567a-0b90-481f-8216-0b7d69e07aff', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'What airlines are we allowed to book?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('a946767b-2b7c-4ec4-b716-116bbbcdcdca', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Do I need pre-approval for travel?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('2d619ed4-354a-4383-86f8-6a5776437aee', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Can I fly business class?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('b9c83c4f-620c-43b4-9a24-abbec8f43eef', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'What is the travel policy?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('b3a0c56b-26ec-4b66-a477-82304fa54209', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Lost my receipt, what do I do?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('9f62722e-b42b-4773-821d-9fcd78ee65c3', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Receipt requirements for reimbursement', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('bca25b31-4829-4e75-84e5-9c0fb2071b28', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'How do I use Navan?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('800b62a4-118b-49db-9fc0-ae6a06386717', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Book travel through Navan', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('fb7508ab-7947-421e-b070-04803f96279b', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Navan is not working for me', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('8d37f443-6389-4a96-9df4-69d45b9a18a9', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'How do I access the expense tool?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('fd258782-358f-4eb3-aba9-5c9441088518', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'What can I expense?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('b620becb-8d21-4557-aab1-b4a2bbb70558', 'edafeffa-d4b1-4ba9-a0ef-490011b05688', 'Is parking reimbursable?', 'utterance', 'system', 'emiliano.fausto@okta.com'),
    ('17e5df9c-847f-41f9-bee7-4cb573358be3', 'e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'How do I request time off?', 'utterance', 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com'),
    ('332ac592-6721-4b06-9817-b62ec4d505b4', 'e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'What are the compliance training requirements?', 'utterance', 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com'),
    ('31d2117c-02c4-4593-9023-3f1ab0d29cc9', 'e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'What are the OARs deadlines this year?', 'utterance', 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com'),
    ('6b098305-3857-4dd2-99bf-346cb6123763', 'e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'I haven''t completed my annual compliance training yet, what do I need to do?', 'utterance', 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com'),
    ('7da107e7-11ec-4fa2-ae9f-3671fa23e525', 'e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'How much PTO do I have left?', 'utterance', 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com'),
    ('826b5259-1cb1-4161-b6cd-c04b304060d7', 'e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'What''s covered under our health insurance?', 'utterance', 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com'),
    ('91bca775-0ad6-4154-8b1f-021291cdbc0c', 'e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'I need to take medical leave next month', 'utterance', 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com'),
    ('9f404092-f3c2-4421-b91c-cbdfd105ace9', 'e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'How do I enroll in benefits?', 'utterance', 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com'),
    ('acdf772a-da8c-468b-a238-c89d0b477f3a', 'e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'Can you explain the bereavement leave policy for employees in the UK?', 'utterance', 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com'),
    ('b11ebe8a-7dcf-4a06-9de4-f119f7a1716b', 'e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'What''s the parental leave policy in India?', 'utterance', 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com'),
    ('fb1a8665-e6db-4ecc-add8-d36fb7598e03', 'e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'Where can I find my job details in Workday?', 'utterance', 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com'),
    ('11fd74f0-f795-4e18-adca-b61433b70f01', 'e988ec1d-3aa4-4cb3-8e0a-0376750186c6', 'How do I check my PTO balance?', 'utterance', 'hrishikesh.kumar@okta.com', 'hrishikesh.kumar@okta.com'),
    ('3a79a87d-c000-4017-a00c-8ec858d9aaa6', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Who do I contact for IT help?', 'utterance', 'system', 'system'),
    ('264a1b56-681b-4533-bb39-5d45c5f60c03', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'BT support question', 'utterance', 'system', 'system'),
    ('aa0c7893-4677-41cf-a9e9-477d12d41ad7', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Open a helpdesk ticket', 'utterance', 'system', 'system'),
    ('1648ec09-a5a5-455c-bc97-ce45563d5069', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'I have an IT issue', 'utterance', 'system', 'system'),
    ('823754ab-6f5b-44fa-a22a-9855e4ddb934', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'My laptop won''t turn on', 'utterance', 'system', 'system'),
    ('023c00d4-d4e9-453c-a0e3-84e734bb99db', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'I forgot my password', 'utterance', 'system', 'system'),
    ('135b3883-7a34-4781-b430-4e17f10d665f', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'How do I reset my Okta password?', 'utterance', 'system', 'system'),
    ('552abd19-f7d3-4c46-8f1e-2b2aa6cf86dc', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'My account is locked out', 'utterance', 'system', 'system'),
    ('69083aa3-b3e9-4c99-a159-d506249f9d5c', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Reset my AD password', 'utterance', 'system', 'system'),
    ('76c9c13a-9c45-4d9f-ace4-33faa54cf668', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'How do I order new equipment?', 'utterance', 'system', 'system'),
    ('6c69cb31-d376-43f3-8a64-086c69676a35', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Laptop keyboard is broken', 'utterance', 'system', 'system'),
    ('1646f7f1-7e41-4421-a9c2-5645bde2f27d', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'I need a new monitor', 'utterance', 'system', 'system'),
    ('e9e5d34d-6409-4799-a314-a9cf221db451', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'My laptop is running slow', 'utterance', 'system', 'system'),
    ('60d2f9f6-d27d-402d-b964-2ddca23f30ac', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'I need access to Jira', 'utterance', 'system', 'system'),
    ('72fa5bd5-ecc8-4103-80a0-7202bfb9db8c', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'I can''t log in to my account', 'utterance', 'system', 'system'),
    ('d310297f-5d72-467c-986f-4bf2fa7fea94', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Unlock my account please', 'utterance', 'system', 'system'),
    ('6132ba8a-b5af-46e1-8729-5c8e06b2789d', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'VPN is not connecting', 'utterance', 'system', 'system'),
    ('63c4a1b2-18ed-4a4c-944e-448ad5569727', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'My internet is not working in the office', 'utterance', 'system', 'system'),
    ('1db6b9f2-7c8a-40a7-9c97-d87d445baa33', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'How do I connect to the VPN?', 'utterance', 'system', 'system'),
    ('d33dde6a-b6c3-40ab-86e2-d75750696806', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Network is slow today', 'utterance', 'system', 'system'),
    ('f2039230-4266-4480-969f-dddd072f0bde', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Can''t access internal sites from home', 'utterance', 'system', 'system'),
    ('5eb4b276-3017-44c3-8ffb-489aa70448a1', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'VPN keeps disconnecting', 'utterance', 'system', 'system'),
    ('a4bda64a-7310-409b-982b-4511c5733a64', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'I need Slack installed on my laptop', 'utterance', 'system', 'system'),
    ('ccba7cde-28da-4903-ad7b-81c4309718ff', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'How do I install Zoom?', 'utterance', 'system', 'system'),
    ('c683a22e-5bcc-4740-b724-2534a094b79e', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Request access to Salesforce', 'utterance', 'system', 'system'),
    ('dd30ada9-4397-4bba-8b1b-b057b2a75d59', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Can I get a license for Adobe Creative Cloud?', 'utterance', 'system', 'system'),
    ('8f8ceb4d-ad69-44ae-be31-d237455ef645', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Software installation request', 'utterance', 'system', 'system'),
    ('e60e6078-b63e-4581-8a08-f3876ca73ce3', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Can you help me with a tech issue?', 'utterance', 'system', 'system'),
    ('a597394d-fbc1-4ae8-83c4-891bc00ba7b4', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'How do I set up my new laptop?', 'utterance', 'system', 'system'),
    ('1e2654fc-c262-40da-8b15-672b9cab04ee', '270a41cc-9d83-4836-b3aa-643ce9a03d36', 'Printer not working', 'utterance', 'system', 'system'),
    ('a94c61b2-5860-432d-bf7d-deab416c5273', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Legal Support Center access and URL', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3dcc7d62-9c43-43c8-964d-26286bb0e785', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Hi Legal — is there a standard process for getting a legal opinion letter?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5bdc05a0-a9cd-465c-918e-46efd5f4c5d7', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Does anyone know who manages our outside counsel relationships?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a8ae221c-cb8f-4c1c-b49c-60227f3ce914', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Hi team — a vendor is asking for our proof of insurance. Where do I get that?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3fd80d4e-3848-4055-a074-1e4f04ab19ce', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Hi Team can we provide a COI with the customer''s name on it?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('89ff772b-aa37-41c3-9d3c-95b208998403', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Legal Support Center', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5a693f04-f047-4642-bbc9-b7090e62a469', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Hey — I need to get an updated Certificate of Insurance that includes our new subsidiary entity', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3a5748dc-0f89-4665-a67e-e17fdab2673c', '565e43d3-42bf-4fee-a91e-3da70d476788', 'submit request to legal', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c1c08220-1fe5-47ea-91f4-991330bfbeab', '565e43d3-42bf-4fee-a91e-3da70d476788', 'insurance certificate', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5dba3a70-d7a9-4da5-97f7-74427d5a6356', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Where can I find the legal team org chart?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0b7e844d-e120-4e31-87fe-035946845d17', '565e43d3-42bf-4fee-a91e-3da70d476788', 'COI copy', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('50c84009-b4c1-4c83-8924-d4731b2c77b8', '565e43d3-42bf-4fee-a91e-3da70d476788', 'What''s the Legal Support Center URL?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4522b27f-7e9d-46b3-91b8-df8e49d1e6e0', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Hey team on our current COI the E&O Technology section has expired — is it being updated?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('00a90770-09c9-4a22-b670-f9694d9b0eca', '565e43d3-42bf-4fee-a91e-3da70d476788', 'I need a certificate of insurance for a venue requirement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1f30a3ed-a5a0-4c78-b9b4-9d006805cf9e', '565e43d3-42bf-4fee-a91e-3da70d476788', 'COI document', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6bd0acd2-3431-4bd0-9ff3-2c21f637519c', '565e43d3-42bf-4fee-a91e-3da70d476788', 'additional insured', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c90f1f1b-b130-4272-a4bf-50c4cb711e1e', '565e43d3-42bf-4fee-a91e-3da70d476788', 'proof of insurance', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9e0fe715-d566-42cd-919e-231245b8c4dd', '565e43d3-42bf-4fee-a91e-3da70d476788', 'certificate of insurance', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('df1de4b3-563d-4769-9955-ce1a56b3b19d', '565e43d3-42bf-4fee-a91e-3da70d476788', 'legal hold', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0f7b54a1-33b7-4c28-b16b-11b0a8827bd5', '565e43d3-42bf-4fee-a91e-3da70d476788', 'legal review request', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3afbe07b-b531-450e-843c-8e9d42835a52', '565e43d3-42bf-4fee-a91e-3da70d476788', 'How do I get a legal hold notification?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d0481ef7-fc12-4543-8e35-6ca999140571', '565e43d3-42bf-4fee-a91e-3da70d476788', 'A customer is asking for a copy of our current COI naming them as an additional insured', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ea656f97-0156-45b6-8067-1656094e9930', '565e43d3-42bf-4fee-a91e-3da70d476788', 'How do I request a legal review for a new project?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3bc03aec-e1d4-4a9b-9bf0-f250f5fce36d', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Can we provide a COI naming the customer as an additional insured?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('04957f3c-75d9-4ea1-b77c-264867dcb6b5', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Who manages our outside counsel relationships?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('15c6df40-99ad-401d-9dd1-0755bdaf7756', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Is there a standard process for getting a legal opinion letter?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2362ef03-2fc6-474c-b27f-fcca98ef2746', '565e43d3-42bf-4fee-a91e-3da70d476788', 'A vendor is asking for our proof of insurance — where do I get it?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c9099860-6eb6-4639-9dc5-4e27ce0b8e1d', '565e43d3-42bf-4fee-a91e-3da70d476788', 'I need an updated COI that includes our new subsidiary entity', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0eb78cf9-8812-498b-8600-c09a42293430', '565e43d3-42bf-4fee-a91e-3da70d476788', 'The E&O Technology section on our COI has expired — is it being updated?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('69a9f1bd-2a64-4fbf-9449-7ee377c35d81', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Where can I find our current Certificate of Insurance?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c4fd0ba3-5c33-4bf5-b128-e05b3797f84f', '565e43d3-42bf-4fee-a91e-3da70d476788', 'general legal review request for a new project', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e450a343-bb4d-4bd7-91f6-1531f817a35a', '565e43d3-42bf-4fee-a91e-3da70d476788', 'legal team org chart and structure', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('843b2968-6bc7-4329-bc49-dc3556637ff6', '565e43d3-42bf-4fee-a91e-3da70d476788', 'who handles legal', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('574f7b75-4bc7-44d8-bf7a-2acecc053d37', '565e43d3-42bf-4fee-a91e-3da70d476788', 'legal opinion letter process', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f129892e-dc72-40a1-b988-57efcfede34d', '565e43d3-42bf-4fee-a91e-3da70d476788', 'outside counsel engagement process', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('16698db0-4203-46c7-8ca1-a117fe8900e2', '565e43d3-42bf-4fee-a91e-3da70d476788', 'additional insured certificate requests', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8d61df8b-590f-453a-bcf5-da331198850e', '565e43d3-42bf-4fee-a91e-3da70d476788', 'proof of insurance for a vendor or venue', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b6799866-862d-4933-b9b6-ce95c2a72c87', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Certificate of Insurance request or update', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b94f4963-5cbe-4ad7-a7cf-c70f755eaf69', '565e43d3-42bf-4fee-a91e-3da70d476788', 'I have a general legal question — who should I talk to?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('33dc1fbf-55fa-4f43-af37-bea5fd15ab95', '565e43d3-42bf-4fee-a91e-3da70d476788', 'legal opinion letter', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('222981d9-bef9-4127-8f96-75194b57dcae', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Who handles legal questions about our office lease?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('58286c1d-8049-42c4-bd81-b2170fb3f99e', '565e43d3-42bf-4fee-a91e-3da70d476788', 'legal team org chart', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('597a35fd-3deb-422a-8039-a59f8896748a', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Where can I find our current COI?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c7595623-be4c-4b79-9423-f7b0bc0eae65', '565e43d3-42bf-4fee-a91e-3da70d476788', 'Where do I submit a request to the legal team?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e29a001f-08ca-48e8-8c9a-c4531891b81a', '565e43d3-42bf-4fee-a91e-3da70d476788', 'outside counsel', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a087237e-9a45-4022-b812-ac46c4265237', '680540b6-149e-43f8-8403-f2bc11958478', 'How do I request time off when I''ve used all my accrued PTO?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('90b557b1-831b-4c53-97d4-679566cd6e9b', '680540b6-149e-43f8-8403-f2bc11958478', 'How do I request more PTO days? I''ve used all my accrued time and have a family event coming up.', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0eeacc75-8d1b-4f01-a2d4-1890591b8c1f', '680540b6-149e-43f8-8403-f2bc11958478', 'How do I submit a reimbursement for the home office equipment I purchased last month?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('752961b7-8f95-4e52-8164-67fbf1c00920', '680540b6-149e-43f8-8403-f2bc11958478', 'Who do I contact about broken office equipment?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b8dc0252-17d4-4a3e-9455-3f8aec7afdda', '680540b6-149e-43f8-8403-f2bc11958478', 'The conference room projector is broken who should I call?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('28df641f-ae47-4d31-b04b-9972fbee7c90', '680540b6-149e-43f8-8403-f2bc11958478', 'How do I report a facilities issue in our office?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('44535f7f-c9ce-439a-b6d6-4984f05dc574', '680540b6-149e-43f8-8403-f2bc11958478', 'Our Salesforce system is not working can IT help?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('afbcbdd8-99cd-49ae-aba7-ddea6e098155', '680540b6-149e-43f8-8403-f2bc11958478', 'My computer is running slowly and I need tech support?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('47c9f1a7-9f6a-4ef9-9f95-96f27cbf60b6', '680540b6-149e-43f8-8403-f2bc11958478', 'I cannot access our CRM system who should I contact?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a404c0ef-44c9-4409-9174-e235f6e25153', '680540b6-149e-43f8-8403-f2bc11958478', 'How do I get IT help for a slow laptop?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('251b6449-441e-4114-831a-7d6bb25fff47', '680540b6-149e-43f8-8403-f2bc11958478', 'Who handles software issues and technical support?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('59c3c01a-73d4-4ea4-99c4-6b34397d711f', '680540b6-149e-43f8-8403-f2bc11958478', 'How do I create a new Slack channel for my team?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3a61b0ae-8982-487c-a4ff-60c98e41ebb2', '680540b6-149e-43f8-8403-f2bc11958478', 'Do I need IT approval to set up a Slack workspace?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('47b3c312-fd58-4165-8067-11045566972f', '680540b6-149e-43f8-8403-f2bc11958478', 'What is the process for IT administrative requests?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6c3dd8b0-63a4-42df-bf51-2b333b9d3e6f', '680540b6-149e-43f8-8403-f2bc11958478', 'I need to request a new tool or software license where do I go?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a187e54c-9252-40ce-a728-8930a80b5c79', '680540b6-149e-43f8-8403-f2bc11958478', 'How do I submit an HR expense reimbursement?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('482acaee-8693-4716-b20d-cdf195206e9c', '680540b6-149e-43f8-8403-f2bc11958478', 'Can I get approval for additional paid time off?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c5553053-6701-44d1-890b-67c23ff0c91a', '680540b6-149e-43f8-8403-f2bc11958478', 'Can I get additional PTO time for a family event?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ca538537-dd04-475c-8c33-0d4f5de88bac', '680540b6-149e-43f8-8403-f2bc11958478', 'Where do I submit my expense report for home office purchases?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('54015747-932b-42ce-9f29-ecaadc6c13a5', '680540b6-149e-43f8-8403-f2bc11958478', 'How do I get reimbursed for office equipment I bought?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1fae4971-b7eb-4293-9b13-9e4e27442e4a', '680540b6-149e-43f8-8403-f2bc11958478', 'I need help with an internal system who is the IT contact?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('95c7fa25-9765-4e80-a1ba-690f3f00222e', '680540b6-149e-43f8-8403-f2bc11958478', 'What is the process for IT access and permissions?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6b61fd53-fb8c-483e-81d4-d1c283ed2e4a', '680540b6-149e-43f8-8403-f2bc11958478', 'What''s the process to set up a new Slack channel for my team? I need IT admin approval.', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e9e29cb0-bc8d-4369-9a77-5cd853cd3084', '680540b6-149e-43f8-8403-f2bc11958478', 'My laptop is running really slowly since the last software update. Who do I contact for IT support?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('144c38d7-f748-4233-8794-50bf01020cc2', '680540b6-149e-43f8-8403-f2bc11958478', 'Our Salesforce instance is down – can someone from the tech team help us get access back?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a684e284-e342-4975-b9b9-057aff940391', '680540b6-149e-43f8-8403-f2bc11958478', 'The projector in the Dublin office conference room isn''t working. Who handles facilities maintenance requests?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b0b41c4d-95ba-43b6-94cd-fb69fd4b1ef5', '680540b6-149e-43f8-8403-f2bc11958478', 'I have a technical problem with my work computer who helps?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('717fec88-4792-492a-86db-02093d9d8f44', '680540b6-149e-43f8-8403-f2bc11958478', 'Who manages facilities and maintenance requests in the office?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e15e50c2-7afe-4dd4-b0d1-c6feefe38e37', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'A legacy reseller is renewing — do they re-sign under current terms?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('be6d8b27-6223-479f-8305-fc720753dcfb', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'partner licensing', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7f16d915-ea25-42f0-b8e8-75ec0de9d553', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'distributor agreement custom pricing', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f01dc4dc-e7cb-437f-b028-7057ea72a514', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'technology partner integration contracts', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('499b20b7-30d1-4872-88ec-cd22faf9e352', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'obtaining a copy of an old partner contract', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ea3b6fcc-4ff8-4950-9fba-931f0a3e83b1', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'What agreements are needed to process a deal through a channel partner?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('003545d3-7bc6-4942-ace9-703f818b1a27', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'For customers sourced through a partner, do they agree to our MSA?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f2e57bc4-ab00-4428-8fe9-b3c80d76b5a5', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'Does the partner discount still apply on renewal?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5b3f3981-c6fc-4fb0-8784-b5f4c1dc68c9', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'A partner-sourced customer now wants to sign directly with Okta — how does that work?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a0b796a8-df97-42b1-afd1-dd9af090f6ce', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'For customers that go through a partner, do they agree to our MSA?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1d048691-405f-47a2-9caa-337ac6b8386f', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'A channel partner wants to bundle Okta with their managed services', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('983213d3-db14-402f-a770-763347536116', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'referral agreement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c53436b3-6216-4b42-8c93-b5d97abfe3df', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'We have a reseller asking about our partner agreement terms', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('433a8e27-5c2b-4439-bf6a-56019606066f', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'What''s the difference between a reseller agreement and a referral agreement?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e5c4a3e5-149a-40d7-aa6b-fec88bba5050', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'IHAP — a distributor in Southeast Asia wants custom pricing terms in their reseller agreement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3df633ec-c294-4b95-8ef0-c3efe1d2aa15', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'Hello Team, for Okta customers sourced through an Okta Partner, how is the licensing agreement processed?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a42f5e2a-1c72-4138-bbc7-87e1fb01a958', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'partner-sourced deal', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('84758bdc-26d2-4476-8f81-c266128c5616', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'IHAP channel partner process', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e5cb5bd9-9baf-46a7-97ca-e714128a9813', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'partner agreement terms and renewals', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('109607fb-d01d-4b89-8f11-be1f168d32b5', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'reseller agreement vs referral agreement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('dda8a9ce-8690-4e95-b9af-21b74c8e9fa2', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'partner order form process', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('831d9e17-1eb1-439f-a8c8-314ec7ca9c42', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'partner NDA requirements', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ff6a9f33-cba2-48ee-91ff-0d97fc3c2f1a', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'distributor agreement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fd173ad2-6865-4d1a-aebb-dce07287835a', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'IHAP', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6a0a5548-a17e-4cc7-8640-30993a264323', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'A customer originally sourced by a partner now wants to buy a new product line directly', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a6b7b79a-505a-460f-b6e5-b3dcc9e170a9', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'If a deal is sourced by a partner but the customer wants to sign directly with Okta, how does that work?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fdce394a-feae-4f69-bab7-1eee4042102b', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'partner order form', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5e37d72b-6b2e-442b-aeab-7dfb4300db74', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'How does the IHAP process work for channel partners?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0379d990-ee2c-41b8-8255-dec6999608da', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'partner contract copy', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('26d44299-6823-43aa-9e67-8f58d673ad50', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'channel partner', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8685600e-8661-424f-b5b5-a16f32155420', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'A technology partner wants to integrate with us — what contract do they need?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d5a0d49e-6658-47d6-a34a-0ba4426d282c', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'We have a reseller who signed 3 years ago — they''re asking if terms have changed', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('947dc4b1-7672-464c-b112-b8a04622f6ed', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'What''s the process for a partner order form?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3af63718-b729-4750-b09b-b2a4ee4a09bd', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'We''re renewing a partnership with a legacy reseller — do they need to re-sign under current terms?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ae79057a-dede-43fa-8853-31bb0b13868b', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'IHAP asking about partner NDA requirements', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('737e161f-f0f5-414d-b876-320e80e3b033', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'partner agreement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6bfe2017-7aa5-4d7c-a90b-89dc6ff3508d', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'I need to process a deal through a channel partner — what agreements are needed?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c8b9637c-fa73-47f2-b54e-6aacaf5e3bf5', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'technology partner', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fd901862-b70f-4680-b2fe-0ee1aa4ee29e', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'partner terms', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9c4adf30-fad7-438e-b6a4-43dad8c62bcd', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'Hi team, this refers to a contract signed in 2016 for one of my transacting Partners — how can I get a copy?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3cb63c84-2914-475d-8184-cd1433dc7987', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'partner NDA', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d4869cdd-9ce3-427f-b278-f86299d918c2', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'IHAP asking about renewal terms — does the partner discount still apply?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('271122e3-ac72-47c3-b1c7-9a0e4fc8c0ca', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'How do I get a partner agreement executed?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f8eec625-a2a7-432b-8cb1-853b40ce1338', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'How is licensing processed for customers sourced through a partner?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ca53d55e-6370-413f-9325-b47a161b7e3d', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'A distributor in Southeast Asia wants custom reseller pricing terms', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3808b69c-d26a-44c3-8b8a-c1113a82c275', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'reseller agreement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f508c9c3-e6e1-4906-a389-47748e7f8e0e', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'One of our channel partners wants to bundle Okta with their managed services — any restrictions?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2db50349-7c85-4361-b0fe-a50ae75ce7f3', '60f45e02-16ed-4a2a-8126-9c53fa2baf62', 'partner renewal', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3e615b11-2949-4b6d-be0e-82ec4eaa7e6f', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'How do I add a dependent to my benefits?', 'utterance', 'system', 'system'),
    ('79108757-93fe-4e83-99f4-0592d6112436', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'I''m a new hire, what do I need to do?', 'utterance', 'system', 'system'),
    ('9b346692-16f9-4caa-9a9d-915a91fffb05', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'New employee onboarding checklist', 'utterance', 'system', 'system'),
    ('43e839a5-0c8c-4a78-93c0-6a7503a2f283', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'Where do I find the employee handbook?', 'utterance', 'system', 'system'),
    ('ed7b043b-d734-4027-8fdf-a777200f80bd', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'POPS team contact info', 'utterance', 'system', 'system'),
    ('2ecd9730-1696-4bf1-afdc-0242c2883638', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'How do I contact People Ops?', 'utterance', 'system', 'system'),
    ('79dd458e-bb29-47b6-9c02-4970b00ddf77', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'I have an HR question', 'utterance', 'system', 'system'),
    ('a1e6c70c-ae93-4b93-9e26-6b0a9d6ec01c', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'Jury duty leave', 'utterance', 'system', 'system'),
    ('ca504f8c-e0d0-4ae4-8011-0484495bf3c2', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'Bereavement leave policy', 'utterance', 'system', 'system'),
    ('d490dd10-e99a-4844-9a75-056f51ea9325', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'How much maternity leave do I get?', 'utterance', 'system', 'system'),
    ('df551263-326f-4421-bdfb-fec3e5f4c06e', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'Parental leave policy', 'utterance', 'system', 'system'),
    ('ff93164c-ef57-4d69-945e-4ca77dbcb30a', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'First day setup instructions', 'utterance', 'system', 'system'),
    ('df49fb31-79bb-4543-bef0-c67ceb739b45', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'How do I update my personal info in Workday?', 'utterance', 'system', 'system'),
    ('06657f66-c4cf-40e8-b7d4-4b2776339648', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'Company holiday calendar', 'utterance', 'system', 'system'),
    ('b5815068-3a21-4601-b3e2-287d8b53c45d', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'What is the promotion process?', 'utterance', 'system', 'system'),
    ('4a788602-0e18-4c14-849d-02a03940696e', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'How does the performance review process work?', 'utterance', 'system', 'system'),
    ('4d2a93b9-9aaf-4496-a56d-f79f09d7b97e', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'When are performance reviews?', 'utterance', 'system', 'system'),
    ('022f46ee-302f-45e4-b9ff-51d64f2359a7', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'Tax withholding changes', 'utterance', 'system', 'system'),
    ('0dae7819-4ed4-4221-848d-7fc4c07bd77b', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'Where can I find my pay stubs?', 'utterance', 'system', 'system'),
    ('dfed830f-00c4-49f1-909d-3ae46d7628a6', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'How do I update my direct deposit?', 'utterance', 'system', 'system'),
    ('ced135b9-d8ad-4dd3-a2bf-6d535e657d4f', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'My paycheck is wrong', 'utterance', 'system', 'system'),
    ('1b795ab8-86b1-4c6b-b9ef-19994f84369d', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'When is the next payday?', 'utterance', 'system', 'system'),
    ('27636fa2-9680-4b42-8395-80e18c967ee5', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'Life insurance policy details', 'utterance', 'system', 'system'),
    ('334b3cfc-44b4-45e4-bd83-c575d33607ab', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'Dental and vision benefits', 'utterance', 'system', 'system'),
    ('51d9e614-358e-45dd-b3d3-9cd4a6ed70fa', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'How do I enroll in the 401k?', 'utterance', 'system', 'system'),
    ('79c798d1-cb69-4c1a-bfbb-69f25d123712', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', '401k match policy', 'utterance', 'system', 'system'),
    ('e54156e5-5c09-4da3-8b51-788c4d844b38', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'What health insurance plans are available?', 'utterance', 'system', 'system'),
    ('031eb1ec-7930-48b4-93ed-1f06404d0d99', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'When is open enrollment?', 'utterance', 'system', 'system'),
    ('51171130-4b3f-42c1-8e88-e1bd634f3ca5', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'How do I log a sick day?', 'utterance', 'system', 'system'),
    ('9cb58081-5acf-4940-9122-7fff897066f1', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'Sick leave policy', 'utterance', 'system', 'system'),
    ('12c7ee51-11e9-4574-9210-da75f3838593', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'Can I carry over unused PTO?', 'utterance', 'system', 'system'),
    ('fc36ed46-aa24-43e8-bcfe-8a74d6beb91b', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'Unlimited PTO — how does it work?', 'utterance', 'system', 'system'),
    ('21c8a19a-980a-45ba-be75-237ca9a81c77', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'How do I request time off?', 'utterance', 'system', 'system'),
    ('28779a95-39b4-428b-a2b8-a9788a834ec6', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'What is the PTO policy?', 'utterance', 'system', 'system'),
    ('1b926c61-23eb-4ccd-a912-d0378886bb4a', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'How much PTO do I have left?', 'utterance', 'system', 'system'),
    ('2dd3b701-6d7e-4a4e-9226-5d958248f472', '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3', 'How do I set goals in Workday?', 'utterance', 'system', 'system'),
    ('2ba05ec6-bc84-4f6f-8d4c-8b2ef5e2930b', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'sub-processors', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3f06457b-557a-4f0f-90c9-5a1caeb31684', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'We''re evaluating a tool that processes customer data — do I need a privacy review?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bbd252a2-f259-4d80-8167-f77f2f29d4ed', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'We received a DSAR from an end user — do we or the customer handle it?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9c137d29-350f-4a1b-aced-8b27dff4db09', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'A customer in France is invoking GDPR right to erasure for end users', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8efb7605-ef3a-4d7b-b1a4-6d414b13bb13', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'A customer had a breach on their end and wants our logs and forensic data', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a7e28605-7d57-4327-b7f5-39c0da390568', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'A customer subscribed to sub-processor notifications — can I confirm they were added?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e12c50fc-e6b9-4f0e-abdb-449500f2e8c5', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'A prospect wants our full sub-processor list before signing', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4af080a0-6298-40de-ac69-6dfab6b49e23', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'Do we need a PIA for a new feature that analyzes login behavior?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0316f4a1-0a21-45cd-9905-5f50069b308d', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'customer admin information disclosure rules', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('87a1e820-aca8-485e-b21e-9d72bf3b08f5', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'Third-Party Privacy Review Form submission', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2fe278a5-5af1-4630-b72d-96c2f0645068', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'data retention and deletion policy', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('99acbe28-9b51-4dc4-93cc-a3e62bb4a9aa', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'GDPR and CCPA compliance posture', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6cb769c8-d254-4b88-b433-ef4bc2e90fdd', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'DSAR and right to erasure handling', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7113f938-e2c0-4a14-8204-9a512491e13d', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'Privacy Impact Assessment requirements', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0cf4405d-44dc-48dc-ba3b-e9146ec06158', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'DPA in a privacy and data protection context', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0371526d-2df4-4844-9a4d-eca25b073a4b', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'sub-processor list and change notifications', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('26371946-77a2-4bd3-83e1-cf8c099f3a51', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'IHAC asking about our sub-processor list for their DPA review — any new sub-processors in the last 6 months?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0a32b7a6-bd07-4fc3-9061-699759bedabe', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'sub-processor list', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('cfb38560-fba4-44d4-9f12-d37b221ebd5c', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'GDPR', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('53d61a61-4c39-4cc6-854c-4a6081d3551d', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'data breach response', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('aab10c0b-5bf4-4fbf-ae3f-cdca1622a513', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'right to erasure', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bae76fa2-6aff-4b74-b974-f988ba34c756', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'CCPA', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b8c3d4d8-c8ce-4c4e-a161-b6c66808a67d', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'data retention', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('74f16a0f-e537-4d4d-b286-a6f044678df8', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'A customer is asking about our DPA — where''s the latest version?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fe0c8f7a-dd62-4294-b128-09e5fda80b8e', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'Where can I find the current list of sub-processors?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e4eb3d30-5d04-47e8-a30b-01700824f4c9', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'personal data', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('86106abc-ca63-4283-a68b-23f0f3a1f0f0', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'Where do I find the privacy impact assessment template?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2f2d262b-8b85-4019-80f6-3746b7aea1fa', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'How do I submit a Third-Party Privacy Review Form?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0b372b8f-3d40-4f8c-b092-0bd37cfc7242', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'How do we handle DSAR requests from customers?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('491bc08b-c47c-41a0-aa7e-db04fda31169', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'A customer emailed subprocessor@okta.com to subscribe to notifications — can I confirm they were added?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('da52c5ae-cab9-41ab-b35f-30e40175b92a', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'PIA', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('92afb1bf-8bfb-4fa3-ac5c-aadf0a638594', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'Hi Guys what are the rules for providing customer admin information — is it OK?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('98211bec-c132-4af7-883f-fa8fc5c3a7dc', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'We received a DSAR from an end user of one of our customers — does the customer handle it or do we?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('34cabbd3-5205-4bda-9926-7667be199c60', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'Third-Party Privacy Review', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('704e2a9c-865c-403d-98e6-35db3b8db260', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'What''s our data retention policy?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e99c7ac4-79cc-411b-808c-fff45cd4ff05', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'A customer in France is invoking GDPR right to erasure for their end users', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('df577e45-e66b-40c4-9a0c-052a2bda9552', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'DPA privacy', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fc60f2d1-c681-445d-84fc-7f3173414bd9', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'A customer wants written notification whenever we add a new sub-processor', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0c4a91f5-9d67-427c-b1cd-8b87eebbb397', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'data subject access request', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3fa9a83f-970a-441b-b041-21e0018eb338', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'We''re evaluating a new tool that processes customer data — do I need a privacy review?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2ad1b580-772e-49b4-bbbe-c1c3ec29c447', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'DSAR', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1a6abcb4-ba1e-479c-918d-cfb1717bd085', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'Who do I contact about a customer''s data deletion request?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bacb2fa1-893e-49bb-8b2e-e5b262507b12', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'data processing agreement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('85a9faf7-c306-4d17-93f7-8f2c516837fe', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'We''re launching a new feature that uses AI to analyze login behavior — do we need a PIA?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9ed2a0e0-f784-4049-b5a9-25ab2781c038', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'data processing addendum', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('81b1acf2-799a-4a5e-8248-b229a99b5035', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'Hi team — a prospect wants to know the full list of our current sub-processors before they sign', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ab00a644-c58d-4267-8fb6-ae3acc0af7e4', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'sub-processor notifications', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0088256d-85f7-4c9e-b634-c9ca86930b4d', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'data deletion', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f3379f3e-6bf2-4845-9007-8e769320c4d6', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'Do we need a PIA for the new feature we''re launching?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9c1948b3-92a2-47a4-938c-3395466ec52b', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'A prospect wants to know about our GDPR compliance posture', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5ca5e72b-f9dd-4372-80d2-b85af55c174a', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'privacy impact assessment', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3edca109-f945-4747-99f1-f70356f6dd6d', 'db7a6814-5be7-4577-8d29-f7de9f552016', 'An enterprise customer had a breach on their end and wants our logs and forensic data', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('db8ba984-e76f-4b90-a777-7d9b93739d08', '3db3221b-b035-4a27-b54b-11f14effad75', 'How do I get approval for a co-branded marketing piece?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('66659285-f4d1-4b72-8528-b0fc7a7fbb75', '3db3221b-b035-4a27-b54b-11f14effad75', 'Who on the legal team reviews booth signage and swag designs for trade shows?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('081f990a-37f9-4ade-9f56-cbb7aab51f12', '3db3221b-b035-4a27-b54b-11f14effad75', 'Auth0 logo', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f1832a64-b5ac-43d0-a5cc-cf3ed59887ca', '3db3221b-b035-4a27-b54b-11f14effad75', 'co-branded', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fc64d637-7221-4000-bf1b-a1f780d27953', '3db3221b-b035-4a27-b54b-11f14effad75', 'Okta and Auth0 logo usage by external parties', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('95652d31-c687-4660-be63-7ba8ffd93b28', '3db3221b-b035-4a27-b54b-11f14effad75', 'third-party logo usage in our materials', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ae21e111-51d9-428e-a36b-cb64edb0cd8c', '3db3221b-b035-4a27-b54b-11f14effad75', 'trademark policy for the Okta name', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('61549caa-d660-4005-b392-11ad3ad44ef1', '3db3221b-b035-4a27-b54b-11f14effad75', 'patents related to our products', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bd158e9c-eecc-4dd0-94f7-a82b0a69090d', '3db3221b-b035-4a27-b54b-11f14effad75', 'open-source licensing and GPL compatibility', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bb9acab5-9c94-4ad6-b44d-8cc5c5e6800a', '3db3221b-b035-4a27-b54b-11f14effad75', 'marketing material legal review process', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7475c530-3801-4fd0-97c3-95954aa6954d', '3db3221b-b035-4a27-b54b-11f14effad75', 'co-branded content review', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5981a6e8-8e24-4077-be14-1ae494b46570', '3db3221b-b035-4a27-b54b-11f14effad75', 'AI-generated image policy', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3fdbb265-b637-4626-bb5c-5a3bf43e7673', '3db3221b-b035-4a27-b54b-11f14effad75', 'badge and certification mark usage', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7df7c64c-91e8-4f41-9bec-b4513c0cd90b', '3db3221b-b035-4a27-b54b-11f14effad75', 'sweepstakes and contest legal requirements', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b31e3edf-dfab-4e1c-81b8-7e0c18861b2a', '3db3221b-b035-4a27-b54b-11f14effad75', 'How do I get a co-branded marketing piece approved?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('587ec2f2-91a8-4e07-916a-43c22ca8eb46', '3db3221b-b035-4a27-b54b-11f14effad75', 'Do we have patents related to our adaptive MFA technology?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2cab07c1-8e1b-4679-80b3-d292af5f2a5b', '3db3221b-b035-4a27-b54b-11f14effad75', 'A startup wants to use ''Okta'' in their product name — is that allowed?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('87fbdaa7-24a5-4d42-942a-3ee095793d0b', '3db3221b-b035-4a27-b54b-11f14effad75', 'A technology partner wants to display the Okta Verified badge', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4cdd54e8-d5a5-4f89-a7fb-3d0cac5a1357', '3db3221b-b035-4a27-b54b-11f14effad75', 'Can I use a Midjourney-generated stock photo in a blog on okta.com?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9bc5a559-f60f-41ee-bb7e-03f7ec6c5405', '3db3221b-b035-4a27-b54b-11f14effad75', 'Who reviews slides and booth signage for Oktane and trade shows?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1d9867b4-8716-4a2c-b130-87d6d46761b0', '3db3221b-b035-4a27-b54b-11f14effad75', 'What''s the recommendation on using AI-generated images?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9ac67c7c-a146-4bee-b313-7218267e6ace', '3db3221b-b035-4a27-b54b-11f14effad75', 'Can a prospect use our Okta-certified developer badge?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bfc5b2c8-caa9-4c25-8157-2f2ebb45631c', '3db3221b-b035-4a27-b54b-11f14effad75', 'Our engineering team wants to contribute a library to an open-source project', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4a60f737-a7b8-47c8-9cd2-432ec877209b', '3db3221b-b035-4a27-b54b-11f14effad75', 'We want to run a social media contest with a prize — any legal requirements?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('be823cfe-12ab-4c35-b099-5dda53e716d1', '3db3221b-b035-4a27-b54b-11f14effad75', 'We''re getting ready for Oktane and want to use Google''s logo in our materials', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7e5af5f3-9aa4-4eba-85a4-29ca60c67b0f', '3db3221b-b035-4a27-b54b-11f14effad75', 'badge usage', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c2c76583-4612-4fb9-8e6a-76c1db297748', '3db3221b-b035-4a27-b54b-11f14effad75', 'Okta logo', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8cfb184f-0633-44e4-b134-f71385cb3adc', '3db3221b-b035-4a27-b54b-11f14effad75', 'open source', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('454603ea-a282-4625-9437-710bb21de1c9', '3db3221b-b035-4a27-b54b-11f14effad75', 'Can I use a stock photo generated by Midjourney in a blog post on okta.com?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('19c01d08-a87d-4892-989d-e0e66c5158d0', '3db3221b-b035-4a27-b54b-11f14effad75', 'One of our AEs is asking if a prospect can use our Okta-certified developer badge', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9c8aac55-78a6-4f4e-aa8f-0b8c4f4b27d5', '3db3221b-b035-4a27-b54b-11f14effad75', 'trademark', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('86b37848-9201-4055-89fd-49650e4da60d', '3db3221b-b035-4a27-b54b-11f14effad75', 'Powered by Okta', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4b04c177-1705-4625-803a-4bcfa958d8b3', '3db3221b-b035-4a27-b54b-11f14effad75', 'Can I use a customer''s logo in our case study?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('01a50e42-2496-40c0-b2c1-0ec01deabc02', '3db3221b-b035-4a27-b54b-11f14effad75', 'One of our customers wants to include the Auth0 logo in a printed brochure', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0baabf84-03ff-42e5-8cbf-777f76a94f48', '3db3221b-b035-4a27-b54b-11f14effad75', 'sweepstakes', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1e399fd8-4f2b-4802-b1d2-e8d287bb8513', '3db3221b-b035-4a27-b54b-11f14effad75', 'I want to use a third-party logo in my presentation at Oktane', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8e46c7e4-3579-49d6-8cf8-b838a16f397c', '3db3221b-b035-4a27-b54b-11f14effad75', 'Okta Verified badge', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c3e2f095-1a79-45aa-abda-2eeb1b89fe60', '3db3221b-b035-4a27-b54b-11f14effad75', 'A partner wants to use the Okta logo on their website — what are the rules?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1942222d-966e-48e9-b6a2-0d89760ed756', '3db3221b-b035-4a27-b54b-11f14effad75', 'contest rules', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('190a13b6-e7b8-4a35-b2da-3589d98d0868', '3db3221b-b035-4a27-b54b-11f14effad75', 'open-source licensing', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('58b044da-5265-4497-bf1d-9b6c11527ce1', '3db3221b-b035-4a27-b54b-11f14effad75', 'We''re putting together a co-branded webinar with Salesforce — do we need legal review?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d0d684e8-3e28-4318-aa89-64f91d72c943', '3db3221b-b035-4a27-b54b-11f14effad75', 'Hello — what is the Legal team''s recommendation on using AI-generated images?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d55f3692-f64a-4309-8388-6154e3ff73d6', '3db3221b-b035-4a27-b54b-11f14effad75', 'Hey team a customer wants permission to use the Auth0 logo on their integrations page', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('123de529-e956-4db4-a684-cf1890b527ae', '3db3221b-b035-4a27-b54b-11f14effad75', 'marketing review', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5527a35b-2ed0-48cf-b0b4-7bdf0a19e247', '3db3221b-b035-4a27-b54b-11f14effad75', 'A startup wants to use ''Okta'' in the name of their product — is that allowed?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('47ec6ac1-321f-4887-a06b-c07440152fab', '3db3221b-b035-4a27-b54b-11f14effad75', 'Hi team — has Okta filed any patents related to our adaptive MFA technology?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('18a301e5-cf44-48ca-92b4-4235ecc82438', '3db3221b-b035-4a27-b54b-11f14effad75', 'AI-generated images', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('be31f792-c668-4337-b5c5-33908c643e82', '3db3221b-b035-4a27-b54b-11f14effad75', 'trademark policy', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('32e1d63a-c722-4e58-8779-511b7e1b894d', '3db3221b-b035-4a27-b54b-11f14effad75', 'Who needs to review a slide for Oktane?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('680647cb-078d-4bfb-b4fd-140055db1b83', '3db3221b-b035-4a27-b54b-11f14effad75', 'third-party logo', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('48a4f8ba-e18c-43cd-9484-e9e13f7b6412', '3db3221b-b035-4a27-b54b-11f14effad75', 'Do we have any patents related to our identity platform?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e74c9460-4b4f-47ba-b8f6-7be6fd07a012', '3db3221b-b035-4a27-b54b-11f14effad75', 'event materials', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('729a201d-fcb3-4277-bd5b-0a6cc5a3fcf5', '3db3221b-b035-4a27-b54b-11f14effad75', 'A technology partner wants to display the Okta Verified badge on their website', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1ce521ac-8459-4bb3-b325-c5e69dc296d5', '3db3221b-b035-4a27-b54b-11f14effad75', 'What''s our trademark policy for the Okta name?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b8114a20-34c1-470f-b536-5f3ec29fe232', '3db3221b-b035-4a27-b54b-11f14effad75', 'Powered by Auth0', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4639f9ec-da48-4652-809e-afb26d20eef7', '3db3221b-b035-4a27-b54b-11f14effad75', 'Can I include a third-party logo in my customer presentation?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('936bffb0-b361-416e-840a-cca87c91b425', '3db3221b-b035-4a27-b54b-11f14effad75', 'We want to run a social media contest with a $500 prize — any legal requirements?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9e3df44b-6bf7-4d98-bb56-c0aa71fab0d8', '3db3221b-b035-4a27-b54b-11f14effad75', 'brand guidelines', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('51fe1b33-eb59-4bcf-aa22-ea696a26bf0e', '3db3221b-b035-4a27-b54b-11f14effad75', 'Oktane slides', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f93ae9b7-f1d1-4800-a303-8791ab72a3ac', '3db3221b-b035-4a27-b54b-11f14effad75', 'Where do I find the brand usage guidelines for partners?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('62d19f3d-e627-471e-b6c5-f16a1d647a42', '3db3221b-b035-4a27-b54b-11f14effad75', 'Hi team IHAC wants to put a ''Powered by Okta'' badge on their mobile app login page', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('9f058737-e7d7-403e-b365-af396ce84492', '3db3221b-b035-4a27-b54b-11f14effad75', 'I''m building a customer case study and want to include the customer''s logo', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fe1bbb9b-5e60-44d7-8181-8aa47b8bc902', '3db3221b-b035-4a27-b54b-11f14effad75', 'patent', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e42499d5-4b7d-49fb-a8c1-6836b019d132', '3db3221b-b035-4a27-b54b-11f14effad75', 'What''s the process for getting marketing materials approved by legal?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('eab2ce29-d24b-4c94-a071-f6d96049a7e6', '3db3221b-b035-4a27-b54b-11f14effad75', 'Hi team! IHAC asking if it''s okay to use a ''Powered by Auth0'' marker in their marketing', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b64ab8e5-ef1e-4253-9f84-8cdc55697fd8', '3db3221b-b035-4a27-b54b-11f14effad75', 'GPL', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c99e7def-9d42-4757-bf0d-4a32f4ce4748', '3db3221b-b035-4a27-b54b-11f14effad75', 'marketing approval', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1bed81c6-45a3-4cf8-82a7-b802c8bc9dc1', '3db3221b-b035-4a27-b54b-11f14effad75', 'Our engineering team wants to contribute a library to an open-source project on GitHub', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('629c9879-5a79-4ca9-abbd-151874fab4bb', '3db3221b-b035-4a27-b54b-11f14effad75', 'I want to use an open-source library with GPL license — is that OK?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('21ce1c5f-51f8-4aae-9691-6d8372640766', '3db3221b-b035-4a27-b54b-11f14effad75', 'logo usage', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c969ca3e-33ce-4d0a-be41-93551e231605', '3db3221b-b035-4a27-b54b-11f14effad75', 'open-source contribution', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7ae4b33d-cc1c-4c11-8774-3f5dbe671c6d', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'A federal agency is asking about our FedRAMP compliance', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('28885631-44a2-4a01-aa29-24f64d98370a', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'A state agency wants to know our FedRAMP authorization status', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b1859b6d-7a94-42fe-ab51-b4d91d9e9c58', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'A DoD prospect is asking about special contract clauses', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('11b52c5f-6770-4d26-84aa-67a2e9640862', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'How do I know if my customer meets the government-only cloud risk framework?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bd1721cc-abb7-4b77-bf9a-954be2b82eaa', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'Is the procurement process different for a Texas state agency?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3142220a-4f73-47e2-a576-cc87c5cd91aa', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'A Virginia state customer is asking about StateRAMP authorization', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b691f35c-6994-4847-a5dd-3cb7b0d9b409', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'A DoD contractor needs to know if we meet CMMC Level 2', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ce8ade21-1872-4f9d-a006-d750b7d5dda7', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'Impact Level', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('85bdc303-4d77-4776-b7b9-18bfc20ffb44', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'A government customer needs to know about our authorization to operate', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f406caa3-54d3-49b2-bfc4-ac355082f06c', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'What FedRAMP authorization level does Okta currently hold?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('10225d3e-a8a1-4cd3-98f2-bc4a4a1ba55c', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'My federal customer needs to know if our GovCloud meets IL5 requirements', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d150c8f3-9ea7-4f20-bee6-57f11ca9a407', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'FedRAMP authorization', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('5285620f-b8a6-4a40-ab4f-0ec8dc0ed9e9', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'What is CMMC?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0fe42ad8-a7f0-4c4e-9cff-23a8b5ecc4df', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'A state agency wants to know about our FedRAMP authorization status', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('50a30ee3-7b4b-42ed-82e9-50d1ac6e0c27', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'FedRAMP authorization status and level', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('67471fc9-1f9a-4791-b97c-b5d37b48dd5a', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'StateRAMP authorization for state agencies', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0ae98696-146c-4ac9-bfe8-396d5809f3d2', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'CMMC certification levels', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e1235eeb-736f-4fbe-a1c1-b366f44e98c4', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'Impact Level IL4 and IL5 requirements', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8ac6b1e1-f180-43ab-a65f-6c9b2450fb1d', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'government cloud and GovCloud deployments', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d3dae182-adb2-4b06-8e02-3fb151669737', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'public sector contracting and procurement process', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2b1ccedc-590e-4ae3-9166-a3d524188153', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'DoD contractor requirements', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f497436f-8be7-4356-8aa1-27b392fa17ed', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'How do I know if my customer meets the risk framework for government-only cloud environments?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('27c56b95-14d5-41f6-b5da-047b789c5e87', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'What IL level does Okta support for government deployments?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b39499e6-cda3-4bd5-903a-2c814d5fbada', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'state agency', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a623b6bc-f822-48e4-99f5-92631392cdd6', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'ATO', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('83c123a3-f06f-4154-8cc0-2ccf593abdeb', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'government procurement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('dfc3bbe7-5b54-4cb0-bf3c-ca5f285c13c1', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'Does FedRAMP cover the Advanced Server Access product?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('92eec435-b447-4e52-8183-4db20904edd0', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'DoD contractor', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('681ec31a-fe99-4b94-9b33-4a3f9193da1e', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'Does our government cloud meet IL4 standards?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1b5b7f97-482b-4701-8d19-ff439a7afc69', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'authorization to operate for government customers', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f3bc0c2c-8183-4b19-889b-358337582e4e', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'I have a state government customer in Virginia asking about StateRAMP authorization', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('391cb64a-b864-439b-bbf6-f74cc873ed0f', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'IHAC who is a federal agency asking about FedRAMP compliance', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ea681b1d-bccb-487e-9181-0f3a6b4c3840', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'CMMC', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7cbccdf9-35df-4d42-bf1c-97fc53ebcc10', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'StateRAMP', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e52bbc18-9ad8-4509-945b-0173e1006502', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'GovCloud', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6b09bd5c-3137-4f68-9b73-53610039a6fb', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'public sector', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c25b90ac-9a7f-4da0-9aad-1ef4da26880c', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'IL5', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('640a7ca2-e6a1-4c8c-9ed2-c7ee9d3cacb0', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'FedRAMP', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e62518a4-243b-4826-be92-2f13b4389f83', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'CMMC Level 2', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('97f9610c-0545-48c1-b5a8-edf9a7b49586', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'authorization to operate', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('aa75f631-83a3-43ce-846c-2f69d0800f0c', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'What''s our public sector contracting process?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('db3ef9db-fada-4707-946e-8dcd713d4e23', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'What are our CMMC certification requirements?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3ae3ee78-6277-4e7f-a478-a9076b047cc7', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'IL4', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('39853ea3-035c-4fda-9fad-e53c164b6bea', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'A DoD contractor is asking if we meet CMMC Level 2 requirements', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('232697cf-f4f9-4333-898b-aa2cc4fe358d', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'Hey team — I''m working with a Department of Defense prospect — any special contract clauses?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('46f948d3-ab4d-415e-8467-3cfbb55afc49', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'federal customer', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f2f9d0d8-dd84-4c17-8391-6fd11df7f3f2', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'I have a prospect that''s a state agency in Texas — different procurement process?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d4235f19-7fe1-4ee9-80a6-819516c8b4bd', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'government cloud', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d907399b-cff3-4eda-8d3e-b81f15186432', '91467d7e-d38f-46b3-a174-5265ad41c82b', 'A federal customer is asking if our environment meets IL4 requirements', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d988de32-27c8-4247-8f19-885e4588f4dc', '0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'How do I configure Okta integration with Salesforce?', 'utterance', 'rangoly.jain@okta.com', 'rangoly.jain@okta.com'),
    ('82aefc32-d11b-40fb-b2c5-ec0a3edf6b05', '0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'Why are my Salesforce users not syncing properly after I set up the Okta integration?', 'utterance', 'rangoly.jain@okta.com', 'rangoly.jain@okta.com'),
    ('831815cf-3dce-4fbf-858e-0f85dfb89570', '0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'I need help with configuring SCIM provisioning from Okta to my Salesforce org', 'utterance', 'rangoly.jain@okta.com', 'rangoly.jain@okta.com'),
    ('3d031b5c-410c-4972-848b-8adfd7d28cfa', '0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'What are the requirements for setting up Okta as an identity provider for Salesforce?', 'utterance', 'rangoly.jain@okta.com', 'rangoly.jain@okta.com'),
    ('cb27410e-3f07-43c2-8e13-9bbfe69a20cf', '0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'I''m getting an error when trying to authenticate to Salesforce via Okta, can you help?', 'utterance', 'rangoly.jain@okta.com', 'rangoly.jain@okta.com'),
    ('071f6f1b-8fc0-41e3-9c9d-5821feb60520', '0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'How do I map user attributes between Okta and Salesforce?', 'utterance', 'rangoly.jain@okta.com', 'rangoly.jain@okta.com'),
    ('8dacf45c-5e04-4cff-85e0-a51ca865c51d', '0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'Salesforce login through Okta isn''t working, what should I check?', 'utterance', 'rangoly.jain@okta.com', 'rangoly.jain@okta.com'),
    ('8895b024-0cb2-44a6-a50e-268a969fc760', '0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'What''s the process for enabling just-in-time provisioning with Okta and Salesforce?', 'utterance', 'rangoly.jain@okta.com', 'rangoly.jain@okta.com'),
    ('5fc36f40-0c91-4560-ad16-4ee646e36e50', '0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'I need to know how to provision users from Okta to Salesforce', 'utterance', 'rangoly.jain@okta.com', 'rangoly.jain@okta.com'),
    ('2921cbda-df85-45d2-a0f0-788eee252a41', '0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'Can you help me troubleshoot Okta SSO errors in Salesforce?', 'utterance', 'rangoly.jain@okta.com', 'rangoly.jain@okta.com'),
    ('a754cc94-ec5b-49b0-929e-9065ce265135', '0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'What are the steps to set up single sign-on for Salesforce using Okta?', 'utterance', 'rangoly.jain@okta.com', 'rangoly.jain@okta.com'),
    ('132be664-853d-437f-86b5-6f9a9f828ac8', '0159047e-1432-4c1b-a441-1eb5c06a8e8e', 'I''m having issues with SAML authentication between Okta and Salesforce', 'utterance', 'rangoly.jain@okta.com', 'rangoly.jain@okta.com'),
    ('a93a90e2-7cb3-46fe-93fc-cedca172feb4', '36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'Open Rohith Nexus Skill', 'utterance', 'rohith.sheri@okta.com', 'rohith.sheri@okta.com'),
    ('a644de32-c8cd-4e6d-8308-f494534522b9', '36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'Can you help me with Rohith Nexus?', 'utterance', 'rohith.sheri@okta.com', 'rohith.sheri@okta.com'),
    ('e3c5a4ae-6ea3-4e95-832f-180abc5b9625', '36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'I need to access the Nexus test for Rohit', 'utterance', 'rohith.sheri@okta.com', 'rohith.sheri@okta.com'),
    ('7a12bf45-bfd5-4440-a9ee-d9db3a77ba65', '36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'Show me information about Rohith Nexus', 'utterance', 'rohith.sheri@okta.com', 'rohith.sheri@okta.com'),
    ('8077a78b-3143-4b01-b999-028f56728cec', '36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'What can you tell me about the Rohit Nexus test?', 'utterance', 'rohith.sheri@okta.com', 'rohith.sheri@okta.com'),
    ('2ce046c9-4682-490e-95a8-aa8064cdc1b4', '36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'I''d like to use the Rohith Nexus application', 'utterance', 'rohith.sheri@okta.com', 'rohith.sheri@okta.com'),
    ('afc798b5-603e-4ea5-bce5-6c7ee4066054', '36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'Take me to Rohit''s Nexus test environment', 'utterance', 'rohith.sheri@okta.com', 'rohith.sheri@okta.com'),
    ('ca7bf88c-6bae-407a-b388-5ebeb749796f', '36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'Start Rohith Nexus for me', 'utterance', 'rohith.sheri@okta.com', 'rohith.sheri@okta.com'),
    ('79138c5b-fbab-4feb-8042-aeb983141085', '36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'Give me details on the Rohith Nexus system', 'utterance', 'rohith.sheri@okta.com', 'rohith.sheri@okta.com'),
    ('5db754ed-6f53-4c99-aaf7-def329b3baca', '36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'Launch the Rohit Nexus test please', 'utterance', 'rohith.sheri@okta.com', 'rohith.sheri@okta.com'),
    ('ce99a2d8-b6f0-4b62-af50-d0c6ea3982d2', '36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'Connect me to Rohith''s Nexus', 'utterance', 'rohith.sheri@okta.com', 'rohith.sheri@okta.com'),
    ('feb178d8-5ece-4c4d-b72e-8293bcad8e20', '36b72a34-c163-4f5f-8ac1-8c1127ac617b', 'I want to run the Nexus test that Rohit created', 'utterance', 'rohith.sheri@okta.com', 'rohith.sheri@okta.com'),
    ('936db5c3-5929-4ef1-bb91-618e04b52ff9', '535c554c-e4fd-47e0-b545-3104688f96f2', 'SECURITY TEST - utterance injected by unauthorized user', 'utterance', 'rohith.sheri@okta.com', 'system'),
    ('42a51fc7-c28f-418e-9707-37b56a50e3e2', '535c554c-e4fd-47e0-b545-3104688f96f2', 'Execute Rohith test please', 'utterance', 'rohith.sheri@okta.com', 'system'),
    ('f2d50bc8-330d-4ad9-9f60-c90dfd8a406e', '535c554c-e4fd-47e0-b545-3104688f96f2', 'Start a new Rohith test', 'utterance', 'rohith.sheri@okta.com', 'system'),
    ('12b25f35-dc5d-49c6-928f-d0b6ff08b2ea', '535c554c-e4fd-47e0-b545-3104688f96f2', 'Open Rohith test for me', 'utterance', 'rohith.sheri@okta.com', 'system'),
    ('b050bbcc-6824-46b2-bf01-7871dfc23512', '535c554c-e4fd-47e0-b545-3104688f96f2', 'Launch Rohith test', 'utterance', 'rohith.sheri@okta.com', 'system'),
    ('e6198490-0711-4b10-95c5-732cb23e08af', '535c554c-e4fd-47e0-b545-3104688f96f2', 'I want to perform a Rohith test now', 'utterance', 'rohith.sheri@okta.com', 'system'),
    ('f5cd3c9d-b759-46e0-aec6-a6cfb4963fc7', '535c554c-e4fd-47e0-b545-3104688f96f2', 'Could you start the test for Rohith?', 'utterance', 'rohith.sheri@okta.com', 'system'),
    ('cb6c3bcd-221f-4758-a848-ab246d89482f', '535c554c-e4fd-47e0-b545-3104688f96f2', 'Initiate Rohith test', 'utterance', 'rohith.sheri@okta.com', 'system'),
    ('ab30f263-0cf0-427f-8b7d-660fd53a7eed', '535c554c-e4fd-47e0-b545-3104688f96f2', 'Let''s begin the Rohith test', 'utterance', 'rohith.sheri@okta.com', 'system'),
    ('604a2efa-4ad9-4a34-be0b-85fa07428939', '535c554c-e4fd-47e0-b545-3104688f96f2', 'Can you help me with a Rohith test?', 'utterance', 'rohith.sheri@okta.com', 'system'),
    ('df65edc3-5178-4651-bcef-d8f35e6e126c', '535c554c-e4fd-47e0-b545-3104688f96f2', 'I need to do a Rohith test', 'utterance', 'rohith.sheri@okta.com', 'system'),
    ('4e8be158-60d4-4558-a475-d52e78955330', '535c554c-e4fd-47e0-b545-3104688f96f2', 'Run the Rohith test', 'utterance', 'rohith.sheri@okta.com', 'system'),
    ('04932557-7eb8-4b4f-99c6-e5576b53fa9e', '763facd8-db9e-440e-bfe1-807e7564618f', 'A prospect wants a mutual NDA before we share pricing', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d605095b-a7d5-4f40-93b0-bf1a4b8721a2', '763facd8-db9e-440e-bfe1-807e7564618f', 'A prospect wants us to sign a BAA before purchasing', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0884d4fd-cb0e-4795-88e3-7a630d7b5335', '763facd8-db9e-440e-bfe1-807e7564618f', 'A prospect is asking about a country-specific data processing addendum', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ff6ea8b3-a831-4a7e-a845-71dac5cef4a5', '763facd8-db9e-440e-bfe1-807e7564618f', 'Can we commit to storing customer data in the EU?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a5bd76b8-6729-451e-86c4-7e7bb4988f77', '763facd8-db9e-440e-bfe1-807e7564618f', 'Can we structure a multi-year deal with annual billing?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('060b9d3a-e57e-4915-ab87-6f2956cb38c4', '763facd8-db9e-440e-bfe1-807e7564618f', 'My customer is asking for our standard contract — where is it?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0c86a4f7-2411-4bab-8e4b-6d149102c019', '763facd8-db9e-440e-bfe1-807e7564618f', 'How do I expedite a customer NDA?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('58e09fb3-25b4-446e-b048-9d3015dafc01', '763facd8-db9e-440e-bfe1-807e7564618f', 'Where do I find the playbook for our standard MSA terms?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e8666471-023d-4cab-a39a-d308011f7279', '763facd8-db9e-440e-bfe1-807e7564618f', 'adding Auth0 to an existing Okta customer contract', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f622ec12-3666-458b-83d8-58d692c3ab91', '763facd8-db9e-440e-bfe1-807e7564618f', 'data residency commitments for customers', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8c584cc2-8c56-4d1b-9d7c-7f244ae2bc46', '763facd8-db9e-440e-bfe1-807e7564618f', 'SLA credit eligibility after an outage', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4dcb95db-de63-4639-8902-7a969c3ed4a1', '763facd8-db9e-440e-bfe1-807e7564618f', 'BAA template for healthcare customers', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('7cb45a1a-1148-4601-9737-959c26f71f2e', '763facd8-db9e-440e-bfe1-807e7564618f', 'direct customer order form process', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d0374d00-2649-4591-b9ce-d630a673f5ca', '763facd8-db9e-440e-bfe1-807e7564618f', 'DPA execution for a customer deal', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('76e5b7e8-3eb1-497a-a165-c60a989ad639', '763facd8-db9e-440e-bfe1-807e7564618f', 'standard MSA terms and contract templates', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('66d344bb-7042-4d62-813f-f1542de9263d', '763facd8-db9e-440e-bfe1-807e7564618f', 'customer NDA process and turnaround time', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bda00098-57fb-466d-a136-2dbd0db1bc97', '763facd8-db9e-440e-bfe1-807e7564618f', 'Can we accommodate a multi-year deal structure with annual billing?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('749d56e6-dbdf-4696-b16c-1e71e61a009c', '763facd8-db9e-440e-bfe1-807e7564618f', 'What''s the standard Okta position on SLA credit eligibility?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bcd26a59-0aae-464a-a5d9-12f2f2157a6f', '763facd8-db9e-440e-bfe1-807e7564618f', 'NDA turnaround time', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('f04fb8a9-bf87-4a9a-9853-7a4ded9d83e8', '763facd8-db9e-440e-bfe1-807e7564618f', 'One of my customers is asking whether we can commit to storing data in the EU', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3bd3553a-cb0a-4401-8b83-8e81f2471036', '763facd8-db9e-440e-bfe1-807e7564618f', 'A large enterprise prospect is asking about a country-specific data processing addendum', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('2cf52c10-3d83-45c7-93ad-852170de1822', '763facd8-db9e-440e-bfe1-807e7564618f', 'We had an outage last month — is this customer eligible for SLA credits?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bcd18ff4-8ca9-4cf0-9eb5-17cc3bf9f7b7', '763facd8-db9e-440e-bfe1-807e7564618f', 'IHAC who is a healthcare company — do we have a standard BAA template?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('69863b3c-9c95-4d03-b0ce-cba8c92ad440', '763facd8-db9e-440e-bfe1-807e7564618f', 'Hey team — I have a customer who wants to add Auth0 to their existing Okta contract', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('54542c26-0d75-4a54-ae6a-7eb3ac25a2fe', '763facd8-db9e-440e-bfe1-807e7564618f', 'Does Okta and Auth0 share a DPA or are they separate?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('1c0ca2f4-4932-4bfa-b832-259db50fcdf4', '763facd8-db9e-440e-bfe1-807e7564618f', 'A prospect is asking us to sign a BAA before they''ll move forward with the purchase', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('875465a4-3193-42a1-81fe-940d4ce61b27', '763facd8-db9e-440e-bfe1-807e7564618f', 'IHAC who needs a mutual NDA before we can share pricing', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('dbf025d5-360a-4cea-b475-aa570af85c0e', '763facd8-db9e-440e-bfe1-807e7564618f', 'What''s the process for a direct customer order form?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d4b73b5f-17ec-49da-8744-dba8feca9c4a', '763facd8-db9e-440e-bfe1-807e7564618f', 'My customer is asking for our standard contract — where do I find it?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('367eb17c-ac48-4353-bbad-307843615ebd', '763facd8-db9e-440e-bfe1-807e7564618f', 'What''s the standard NDA turnaround time?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('bf82ced3-67b7-4ebb-b3ab-3c3196652550', '763facd8-db9e-440e-bfe1-807e7564618f', 'How do I get a customer NDA expedited?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('756194f3-73b7-4d9f-8aa9-a015feab47f6', '763facd8-db9e-440e-bfe1-807e7564618f', 'How long does it take to get a DPA executed for a customer deal?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('83c556ed-2e8e-4b8c-8cb0-94954c27cce8', '763facd8-db9e-440e-bfe1-807e7564618f', 'IHAC asking about our standard MSA terms — where do I find the playbook?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ec6eb8c8-81a8-48b0-9396-2dbf781c6c4e', '763facd8-db9e-440e-bfe1-807e7564618f', 'What''s the process to get an NDA signed for a new customer?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('57ef5a16-9cf5-49ce-8d2b-913fd5576451', '763facd8-db9e-440e-bfe1-807e7564618f', 'customer agreement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('6376fd02-f20d-41ff-a712-c1b05eb6df39', '763facd8-db9e-440e-bfe1-807e7564618f', 'NDA process', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('d4a19ae2-8483-43b5-9921-eb1ff6c1ed55', '763facd8-db9e-440e-bfe1-807e7564618f', 'contract template', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('c227cfff-0402-4217-a0ae-fe206e5e8c48', '763facd8-db9e-440e-bfe1-807e7564618f', 'commercial contract', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('0433d891-f30a-4eb1-b0dc-6a6a745eaef0', '763facd8-db9e-440e-bfe1-807e7564618f', 'MSA terms', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('b49d20ef-f110-427e-9fc3-ac305a55b4c9', '763facd8-db9e-440e-bfe1-807e7564618f', 'standard MSA', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8310028f-f13f-4447-9ee8-afc7aef0c5dd', '763facd8-db9e-440e-bfe1-807e7564618f', 'direct customer deal', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('354856fb-c69c-406b-8c8b-bb7d7b3738fe', '763facd8-db9e-440e-bfe1-807e7564618f', 'IHAC', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3ffed077-3eb9-4a7c-a9fa-2f254827cdc2', '763facd8-db9e-440e-bfe1-807e7564618f', 'data residency', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('fde8540e-8191-475c-9afb-1e6cf76e269b', '763facd8-db9e-440e-bfe1-807e7564618f', 'SLA credits', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('8a7b5cd9-8f4a-4715-aa48-a2949121bce0', '763facd8-db9e-440e-bfe1-807e7564618f', 'Business Associate Agreement', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('062193c6-51fe-47d1-b6c4-ceee3f5678cb', '763facd8-db9e-440e-bfe1-807e7564618f', 'BAA template', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('3bd58d5a-1ee4-4852-83a1-2b44de99082f', '763facd8-db9e-440e-bfe1-807e7564618f', 'order form', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('a356ea72-e031-4431-ae69-f3c56db0c89a', '763facd8-db9e-440e-bfe1-807e7564618f', 'DPA execution', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e634f4b1-25b7-4ebe-9607-c47fcd699299', '763facd8-db9e-440e-bfe1-807e7564618f', 'customer DPA', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('17b71ba4-25be-4958-8860-7c54de8f2528', '763facd8-db9e-440e-bfe1-807e7564618f', 'customer NDA', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('145f7bb7-f496-468e-a64e-bfb28fe6c4dd', '98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'test agent', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('52aceb9f-a91d-4c90-99ca-246565cb4be9', '98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'I want to test the agent', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e5f05bee-8bae-4dd6-8d95-8d88f3e6f787', '98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'Can you run a test response?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('49d32377-a72c-4e77-a050-e7aae3557491', '98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'Let me check if this agent is working', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('96323e3b-a8b8-4ac1-89c4-14d216311d9f', '98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'Testing the system', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('65a986aa-c481-499f-8555-b5c0075e9e88', '98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'Do a test for me', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('ac6884e5-a75d-46ce-81cf-98b0dbeb0e80', '98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'I need to verify the agent is responding correctly', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('07e56dcd-a036-4b16-9575-5ead76e66b3d', '98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'Run a quick test', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('4c9e8d6e-5732-4b4e-a31a-39a5b0ca73ba', '98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'Check agent functionality', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('704904bf-32e9-4afa-ad89-f4b38b6f6a8a', '98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'Is the agent responding properly?', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('e0ff939e-4e0d-4e0a-95ad-df6c4c66ce20', '98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'Perform an agent test', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('425d58c4-c498-40c8-a69c-86f3637ed7e3', '98222fcc-5151-4cd4-a6a9-aeded66c9ba8', 'Show me a test response from the agent', 'utterance', 'sandeep.deolekar@okta.com', 'sandeep.deolekar@okta.com'),
    ('392ba373-24b1-4611-8a59-4918c4084442', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'I want to amend the total cost projected in the PO. Can someone help me with this?', 'utterance', 'system', 'system-fix'),
    ('5013c696-34cf-4328-9680-0fe8e5f60cbf', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'How do I find my preferred or onboarded vendor for a category?', 'utterance', 'system', 'system-fix'),
    ('275151ef-f3a0-4d36-a7a7-11cac8871ce0', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'What is the software purchasing process for a license under $100?', 'utterance', 'system', 'system-fix'),
    ('8bf165b9-42ad-416d-933b-32f9ae4cf87b', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'I bought a software license on my personal credit card and it auto-renewed. I don''t have a corporate card and it''s about $80. How do I get it renewed properly?', 'utterance', 'system', 'system-fix'),
    ('ec0de78e-632b-4ecf-acb9-39cee665a4d6', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'My PO is for $500 but the invoice is for $1300, so I need to adjust the PO. Should I submit a separate Scout ticket or be added to an existing one?', 'utterance', 'system', 'system-fix'),
    ('e8da4d9c-4db8-4b57-acf5-6db1d68b45f5', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'I''d like to onboard a vendor as a trusted vendor for future projects. Can I onboard them now without opening a PO?', 'utterance', 'system', 'system-fix'),
    ('2297ee3d-964d-433e-bcee-af96bee3523b', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'Could you tell me if there is a Scout ticket opened for AXA?', 'utterance', 'system', 'system-fix'),
    ('0ba68ffb-e34e-4acf-9325-e0bed459fac9', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'Who is the category manager for the SADA contract?', 'utterance', 'system', 'system-fix'),
    ('96893f7a-4495-45cd-a1eb-7d513c8248f7', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'Who is assigned to Scout ID #16745?', 'utterance', 'system', 'system-fix'),
    ('53c27479-9265-4510-aad3-5cb6e046edfd', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'Can you check if WhaSan Media co., LTD. has been onboarded as a vendor for Korea, and what currency we onboarded them with?', 'utterance', 'system', 'system-fix'),
    ('7931af03-10a0-4270-aed2-2acf86d08e6e', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'I''m registering my exec for a certification course over $2500 with no contract or signatory and need to pay by credit card. What is the process?', 'utterance', 'system', 'system-fix'),
    ('994b0b49-ec52-411b-8077-0cedcb61e13b', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'What is the process for confirming termination of a software license contract? Do we reach out to a category manager or does the business contact the vendor directly?', 'utterance', 'system', 'system-fix'),
    ('ff58cb81-e356-46cc-9dec-12e6885bf387', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'How do I transfer all my open POs in Coupa related to Dublin to my new site manager?', 'utterance', 'system', 'system-fix'),
    ('a94e318b-eadc-492e-b697-f5838be0d81b', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'Is a Scout ticket ever required for WFH expenses?', 'utterance', 'system', 'system-fix'),
    ('918de046-1b63-4dcd-82b6-417a466217f0', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'Is it possible to get an update on this Scout project link: https://us.workdayspend.com/planner/projects/3871831/details', 'utterance', 'system', 'system-fix'),
    ('0747aca4-8618-4b0f-b37e-9022a36547ab', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'I need the contract with ALMADEN for swag renewed. How can I do that?', 'utterance', 'system', 'system-fix'),
    ('86a3516d-3e64-485a-a453-e904859d9899', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'Who is my procurement business partner for the Marketing department?', 'utterance', 'system', 'system-fix'),
    ('25bb629c-07fe-4cfb-b4de-6e53d6497da0', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'How do I hire a consultant?', 'utterance', 'system', 'system-fix'),
    ('55c9d88c-d240-4b6f-80f5-1631de04dbb4', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'How do I request a contract renewal?', 'utterance', 'system', 'system-fix'),
    ('f43c5814-9154-440c-8cd4-3a9fb9b70458', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'Do I need a PO for a one-time purchase under $5,000?', 'utterance', 'system', 'system-fix'),
    ('b26d8db7-973b-46b4-b8d8-40d8331d97ae', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'What is the travel and expense policy for international trips?', 'utterance', 'system', 'system-fix'),
    ('4413b813-fc53-4fbe-b14c-9fc54036d600', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'Can I pay a vendor using a corporate credit card?', 'utterance', 'system', 'system-fix'),
    ('14b3fed8-c1b3-4052-9988-f87ca5103358', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'How do I add a new vendor to the system?', 'utterance', 'system', 'system-fix'),
    ('cfcb67f0-d473-400b-8205-9cbe74bddad3', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'How do I create a purchase requisition?', 'utterance', 'system', 'system-fix'),
    ('e668661f-2649-4b83-8318-eaa64b5d5a56', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'What is the PO policy?', 'utterance', 'system', 'system-fix'),
    ('e1389412-73a1-4c6b-b011-98549584cb9f', '8b90f5b9-5aa3-4c24-aa73-8b90b694d829', 'What is the status of my Scout project 16733?', 'utterance', 'system', 'system-fix'),
    ('aabfb146-ed6a-4fc5-850e-57b58789fd38', '7c1a457d-53f2-4b49-8163-be10316f668b', 'I need to run a test query on the RAG system', 'utterance', 'aviral.shukla@okta.com', 'aviral.shukla@okta.com'),
    ('2dac9308-ab87-4c56-9c1c-e12e0392b255', '7c1a457d-53f2-4b49-8163-be10316f668b', 'I''d like to validate that retrieval augmented generation is working with a test', 'utterance', 'aviral.shukla@okta.com', 'aviral.shukla@okta.com'),
    ('be01b4e7-ba58-4ca6-ba82-c73e8af1ec2c', '7c1a457d-53f2-4b49-8163-be10316f668b', 'Can you check if the RAG UDP is responding properly by testing a query?', 'utterance', 'aviral.shukla@okta.com', 'aviral.shukla@okta.com'),
    ('fd41c340-aa54-44ac-a634-8431e6d9b40e', '7c1a457d-53f2-4b49-8163-be10316f668b', 'Try running this through the RAG system as a test', 'utterance', 'aviral.shukla@okta.com', 'aviral.shukla@okta.com'),
    ('34bf5b51-ca8d-4311-bf79-980e6882af4a', '7c1a457d-53f2-4b49-8163-be10316f668b', 'Need to validate the RAG UDP connection with a query', 'utterance', 'aviral.shukla@okta.com', 'aviral.shukla@okta.com'),
    ('f603991f-575c-4849-96de-b6e7577624b8', '7c1a457d-53f2-4b49-8163-be10316f668b', 'Test RAG retrieval with a sample question', 'utterance', 'aviral.shukla@okta.com', 'aviral.shukla@okta.com'),
    ('533ee04f-8c27-4960-856b-a96177275aa9', '7c1a457d-53f2-4b49-8163-be10316f668b', 'Could you execute a test query against the RAG database?', 'utterance', 'aviral.shukla@okta.com', 'aviral.shukla@okta.com'),
    ('9696dbe8-75bd-463c-9dfe-8593787c4bc7', '7c1a457d-53f2-4b49-8163-be10316f668b', 'I want to verify the RAG system is functioning correctly', 'utterance', 'aviral.shukla@okta.com', 'aviral.shukla@okta.com'),
    ('87987a3a-42ba-485b-99e1-f9c10026901e', '7c1a457d-53f2-4b49-8163-be10316f668b', 'Run a test on the RAG UDP setup', 'utterance', 'aviral.shukla@okta.com', 'aviral.shukla@okta.com'),
    ('6eee3a42-04da-4527-9a7e-30d2e0f6070f', '7c1a457d-53f2-4b49-8163-be10316f668b', 'Let''s do a RAG test query to see if it''s working', 'utterance', 'aviral.shukla@okta.com', 'aviral.shukla@okta.com'),
    ('90384e65-7dc6-451a-b6b7-cdb433510c5f', '7c1a457d-53f2-4b49-8163-be10316f668b', 'Test the retrieval augmented generation with this question', 'utterance', 'aviral.shukla@okta.com', 'aviral.shukla@okta.com'),
    ('27b0128f-407b-4a46-8d87-591cd8406b7f', '7c1a457d-53f2-4b49-8163-be10316f668b', 'Can you test a RAG query for me?', 'utterance', 'aviral.shukla@okta.com', 'aviral.shukla@okta.com'),
    ('cbac5758-d3ea-4ab8-8df5-3b7dc6244851', '2ea4fd8d-e18c-480d-b7c4-54e1dc56c9d1', 'I need to update my emergency contact information', 'utterance', 'system', 'system'),
    ('078f776b-b9ab-4209-9211-476d9cdec3ef', '2ea4fd8d-e18c-480d-b7c4-54e1dc56c9d1', 'How do I update my home address in Workday?', 'utterance', 'system', 'system'),
    ('0a9400ef-4520-4d1d-bb8c-444e5d2b626d', '2ea4fd8d-e18c-480d-b7c4-54e1dc56c9d1', 'I need proof of employment for my landlord', 'utterance', 'system', 'system'),
    ('340ba21f-fb7c-45b1-ac49-b14a3b39c99a', '2ea4fd8d-e18c-480d-b7c4-54e1dc56c9d1', 'Change my display name in Workday', 'utterance', 'system', 'system'),
    ('4751fc3b-d3d9-4267-b0b6-a8cadf443037', '2ea4fd8d-e18c-480d-b7c4-54e1dc56c9d1', 'Where do I find the option to change my cost center?', 'utterance', 'system', 'system'),
    ('6103f40e-6df0-4cf5-9e62-337a64d16252', '2ea4fd8d-e18c-480d-b7c4-54e1dc56c9d1', 'Can you update my preferred name?', 'utterance', 'system', 'system'),
    ('66128305-118e-4d58-901c-2b3070b84543', '2ea4fd8d-e18c-480d-b7c4-54e1dc56c9d1', 'How do I generate a letter verifying my employment?', 'utterance', 'system', 'system'),
    ('76af9f9d-c4e4-4ba8-bb3c-cbab58029bcf', '2ea4fd8d-e18c-480d-b7c4-54e1dc56c9d1', 'Can you create an employment verification document for me?', 'utterance', 'system', 'system'),
    ('02fcc8ba-4c79-419d-a2bf-bf2b18918948', '2ea4fd8d-e18c-480d-b7c4-54e1dc56c9d1', 'I need an employment verification letter', 'utterance', 'system', 'system'),
    ('aaed7331-26fa-4159-a06e-925516c2c6ed', '2ea4fd8d-e18c-480d-b7c4-54e1dc56c9d1', 'I want to change my preferred name to Alex', 'utterance', 'system', 'system')
ON CONFLICT (utterance_id) DO UPDATE SET
    utterance_text = EXCLUDED.utterance_text,
    utterance_type = EXCLUDED.utterance_type,
    last_updated_by = EXCLUDED.last_updated_by;
"""


LOCAL_SAMPLE_RAG_SEED_SQL = """
INSERT INTO connector_configs (
    id, source_type, name, secrets_map, pii_default_policy, status,
    consecutive_failures, ui_config, version, created_by, updated_by
)
VALUES
    (
        '10000000-0000-4000-8000-000000000080',
        'confluence',
        'Local Confluence Connector',
        '{}'::jsonb,
        'redact',
        'active',
        0,
        '{"identity_fields":["spaceKey"],"fields":[{"key":"spaceKey","label":"Space key","type":"text"}]}'::jsonb,
        1,
        'local-dev',
        'local-dev'
    ),
    (
        '10000000-0000-4000-8000-000000000081',
        'gdrive',
        'Local Google Drive Connector',
        '{}'::jsonb,
        'redact',
        'active',
        0,
        '{"identity_fields":["folderId"],"fields":[{"key":"folderId","label":"Folder ID","type":"text"}]}'::jsonb,
        1,
        'local-dev',
        'local-dev'
    )
ON CONFLICT (id) DO UPDATE SET status = EXCLUDED.status;

UPDATE data_source_configs
SET
    created_by = :rbac_owner_email,
    updated_by = :rbac_owner_email,
    owners = ARRAY[:local_udp_data_source_95_owners]::text[]
WHERE id IN (
    '10000000-0000-4000-8000-000000000095'::uuid
);

INSERT INTO data_source_configs (
    id, connector_id, connector_type, name, description, scope,
    connector_values, exclusion_filters, pii_handling, chunking_strategy,
    classification, use_case, tags, owners, status, identity_hash,
    created_by, updated_by
)
VALUES
    (
        '10000000-0000-4000-8000-000000000090',
        '10000000-0000-4000-8000-000000000080',
        'confluence',
        'Local Confluence Product Space',
        'Sample UDP data source for local development.',
        '{"spaceKey":"LOCAL"}'::jsonb,
        '{"spaceKey":"LOCAL"}'::jsonb,
        ARRAY[]::text[],
        'allow',
        'smart',
        'INTERNAL',
        'Local Studio testing',
        ARRAY['local','sample'],
        ARRAY['local-dev@example.com'],
        'active',
        'local-confluence-product-space',
        'local-dev@example.com',
        'local-dev@example.com'
    ),
    (
        '10000000-0000-4000-8000-000000000091',
        '10000000-0000-4000-8000-000000000081',
        'gdrive',
        'Local Drive FAQ Folder',
        'Sample Drive data source for local development.',
        '{"folderId":"local-folder"}'::jsonb,
        '{"folderId":"local-folder"}'::jsonb,
        ARRAY[]::text[],
        'redact',
        'smart',
        'INTERNAL',
        'Local Studio testing',
        ARRAY['local','sample'],
        ARRAY['local-dev@example.com'],
        'approved',
        'local-drive-faq-folder',
        'local-dev@example.com',
        'local-dev@example.com'
    ),
    (
        '10000000-0000-4000-8000-000000000092',
        '10000000-0000-4000-8000-000000000080',
        'confluence',
        'Local Confluence HR Space',
        'Additional Confluence data source for local development.',
        '{"spaceKey":"HR"}'::jsonb,
        '{"spaceKey":"HR"}'::jsonb,
        ARRAY[]::text[],
        'allow',
        'smart',
        'INTERNAL',
        'Local Studio testing',
        ARRAY['local','hr'],
        ARRAY['local-dev@example.com'],
        'active',
        'local-confluence-hr-space',
        'local-dev@example.com',
        'local-dev@example.com'
    ),
    (
        '10000000-0000-4000-8000-000000000093',
        '10000000-0000-4000-8000-000000000081',
        'gdrive',
        'Local Drive Engineering Folder',
        'Additional Drive data source for local development.',
        '{"folderId":"local-eng-folder"}'::jsonb,
        '{"folderId":"local-eng-folder"}'::jsonb,
        ARRAY[]::text[],
        'redact',
        'smart',
        'INTERNAL',
        'Local Studio testing',
        ARRAY['local','engineering'],
        ARRAY['local-dev@example.com'],
        'approved',
        'local-drive-engineering-folder',
        'local-dev@example.com',
        'local-dev@example.com'
    ),
    (
        '10000000-0000-4000-8000-000000000094',
        '10000000-0000-4000-8000-000000000081',
        'gdrive',
        'Local Drive Finance Folder',
        'Additional finance-focused Drive data source for local development.',
        '{"folderId":"local-finance-folder"}'::jsonb,
        '{"folderId":"local-finance-folder"}'::jsonb,
        ARRAY[]::text[],
        'redact',
        'smart',
        'INTERNAL',
        'Local Studio testing',
        ARRAY['local','finance'],
        ARRAY['local-dev@example.com'],
        'draft',
        'local-drive-finance-folder',
        'local-dev@example.com',
        'local-dev@example.com'
    ),
    (
        '10000000-0000-4000-8000-000000000095',
        '10000000-0000-4000-8000-000000000080',
        'confluence',
        'Local Confluence Legal Space',
        'Additional draft Confluence data source for local RBAC testing.',
        '{"spaceKey":"LEGAL"}'::jsonb,
        '{"spaceKey":"LEGAL"}'::jsonb,
        ARRAY[]::text[],
        'allow',
        'smart',
        'INTERNAL',
        'Local Studio RBAC testing',
        ARRAY['local','legal'],
        ARRAY['local-dev@example.com'],
        'draft',
        'local-confluence-legal-space',
        'local-dev@example.com',
        'local-dev@example.com'
    )
ON CONFLICT (id) DO UPDATE SET status = EXCLUDED.status;

INSERT INTO data_collection_configs (
    id, name, description, version, internal_id, parent_id, status,
    config, data_source_ids, tags, owners, created_by, updated_by
)
VALUES
    (
        '10000000-0000-4000-8000-0000000000a0',
        'Local UDP Knowledge Collection',
        'Sample UDP collection for local development.',
        1,
        '10000000-0000-4000-8000-0000000000a1',
        NULL,
        'active',
        '{"retrieval":"hybrid","environment":"local"}'::jsonb,
        ARRAY[
            '10000000-0000-4000-8000-000000000090'::uuid,
            '10000000-0000-4000-8000-000000000091'::uuid,
            '10000000-0000-4000-8000-000000000092'::uuid
        ],
        ARRAY['local','sample'],
        ARRAY['local-dev@example.com'],
        'local-dev@example.com',
        'local-dev@example.com'
    ),
    (
        '10000000-0000-4000-8000-0000000000a2',
        'Local UDP Policy Collection',
        'Policy-focused UDP collection for local development.',
        1,
        '10000000-0000-4000-8000-0000000000a3',
        NULL,
        'active',
        '{"retrieval":"semantic","environment":"local"}'::jsonb,
        ARRAY[
            '10000000-0000-4000-8000-000000000090'::uuid,
            '10000000-0000-4000-8000-000000000093'::uuid
        ],
        ARRAY['local','policy'],
        ARRAY['local-dev@example.com'],
        'local-dev@example.com',
        'local-dev@example.com'
    ),
    (
        '10000000-0000-4000-8000-0000000000a4',
        'Local UDP FAQ Collection',
        'FAQ-focused UDP collection for local development.',
        1,
        '10000000-0000-4000-8000-0000000000a5',
        NULL,
        'active',
        '{"retrieval":"keyword","environment":"local"}'::jsonb,
        ARRAY[
            '10000000-0000-4000-8000-000000000091'::uuid,
            '10000000-0000-4000-8000-000000000094'::uuid
        ],
        ARRAY['local','faq'],
        ARRAY['local-dev@example.com'],
        'local-dev@example.com',
        'local-dev@example.com'
    )
ON CONFLICT (id) DO UPDATE SET status = EXCLUDED.status;

UPDATE data_collection_configs
SET
    created_by = :rbac_owner_email,
    updated_by = :rbac_owner_email,
    owners = ARRAY[:local_udp_collection_a4_owners]::text[]
WHERE id IN (
    '10000000-0000-4000-8000-0000000000a4'::uuid,
    '10000000-0000-4000-8000-0000000000a0'::uuid
);
"""


async def execute_sql_statements(conn, sql: str) -> None:
    statements: list[str] = []
    current: list[str] = []
    in_single_quote = False
    i = 0

    while i < len(sql):
        char = sql[i]
        current.append(char)

        if char == "'":
            if in_single_quote and i + 1 < len(sql) and sql[i + 1] == "'":
                current.append(sql[i + 1])
                i += 1
            else:
                in_single_quote = not in_single_quote
        elif char == ";" and not in_single_quote:
            statements.append("".join(current[:-1]))
            current = []

        i += 1

    if current:
        statements.append("".join(current))

    for statement in statements:
        statement = statement.strip()
        if statement:
            await conn.execute(text(statement))


async def seed_local_digital_coworker_logos(conn) -> None:
    asset_roots = [Path("/migrations/migrations/assets/digital_coworker_logos")]
    if len(API_ROOT.parents) > 2:
        asset_roots.append(API_ROOT.parents[2] / "db/migrations/assets/digital_coworker_logos")
    asset_root = next((path for path in asset_roots if path.is_dir()), None)
    if asset_root is None:
        raise RuntimeError("Digital Coworker logo assets are missing")

    update = text(
        """
        UPDATE skill_category
        SET display_name = :display_name,
            slug = :slug,
            status = :status,
            logo_svg = :logo_svg,
            subtitle = :subtitle,
            capabilities = CAST(:capabilities AS JSONB),
            last_updated_by = 'local-dev',
            updated_at = CURRENT_TIMESTAMP
        WHERE category_name = :category_name
          AND deleted_at IS NULL
        """
    )
    for category_name, logo_file in LOCAL_DIGITAL_COWORKER_LOGOS.items():
        display_name, slug, status, subtitle, capabilities = LOCAL_DIGITAL_COWORKER_METADATA[
            category_name
        ]
        result = await conn.execute(
            update,
            {
                "category_name": category_name,
                "display_name": display_name,
                "slug": slug,
                "status": status,
                "logo_svg": (asset_root / logo_file).read_text(encoding="utf-8"),
                "subtitle": subtitle,
                "capabilities": json.dumps(capabilities),
            },
        )
        if result.rowcount != 1:
            raise RuntimeError(f"Unable to seed logo for Digital Coworker '{category_name}'")


async def seed_local_rbac_owner(conn) -> None:
    """Grant the configured local developer ownership of local skills."""
    tables_exist = await conn.scalar(
        text(
            "SELECT to_regclass('public.studio_user') IS NOT NULL "
            "AND to_regclass('public.studio_role_assignment') IS NOT NULL"
        )
    )
    if not tables_exist:
        print("Local RBAC tables not found; skipping local owner seed")
        return

    user_id = await conn.scalar(
        text(
            "INSERT INTO studio_user (user_id, email, status) "
            "VALUES (:user_id, :email, 'active') "
            "ON CONFLICT (email) DO UPDATE SET status = 'active' "
            "RETURNING user_id"
        ),
        {"user_id": uuid.uuid4(), "email": LOCAL_RBAC_OWNER_EMAIL},
    )
    super_admin_user_id = await conn.scalar(
        text("SELECT user_id FROM studio_user WHERE email = :email"),
        {"email": LOCAL_RBAC_SUPER_ADMIN_EMAIL},
    )
    if ENABLE_LOCAL_RBAC_SUPER_ADMIN and super_admin_user_id is not None:
        await conn.execute(
            text(
                "INSERT INTO studio_role_assignment "
                "(user_id, role, entity_type, entity_id, granted_by) "
                "VALUES (:user_id, 'super_admin'::studio_role, NULL, NULL, :user_id) "
                "ON CONFLICT DO NOTHING"
            ),
            {"user_id": super_admin_user_id},
        )
        print(f"Seeded local RBAC super admin {LOCAL_RBAC_SUPER_ADMIN_EMAIL}")
    elif super_admin_user_id is not None:
        await conn.execute(
            text(
                "DELETE FROM studio_role_assignment "
                "WHERE user_id = :user_id AND role = 'super_admin'::studio_role"
            ),
            {"user_id": super_admin_user_id},
        )
        print(f"Removed local RBAC super admin {LOCAL_RBAC_SUPER_ADMIN_EMAIL}")

    await conn.execute(
        text(
            "UPDATE skill "
            "SET created_by = :email, last_updated_by = :email "
            "WHERE skill_id = ANY(CAST(:skill_ids AS uuid[]))"
        ),
        {"email": LOCAL_RBAC_OWNER_EMAIL, "skill_ids": list(LOCAL_RBAC_OWNER_SKILL_IDS)},
    )
    print(f"Seeded creator metadata {LOCAL_RBAC_OWNER_EMAIL} for configured local RBAC skills")

    for skill_id in LOCAL_RBAC_OWNER_SKILL_IDS:
        await conn.execute(
            text(
                "INSERT INTO studio_role_assignment "
                "(user_id, role, entity_type, entity_id, granted_by) "
                "SELECT :user_id, 'owner'::studio_role, 'skill'::studio_entity_type, "
                ":entity_id, :user_id "
                "WHERE EXISTS (SELECT 1 FROM skill WHERE skill_id = :entity_id) "
                "AND NOT EXISTS ("
                "  SELECT 1 FROM studio_role_assignment "
                "  WHERE user_id = :user_id AND role = 'owner'::studio_role "
                "    AND entity_type = 'skill'::studio_entity_type "
                "    AND entity_id = :entity_id AND revoked_at IS NULL"
                ")"
            ),
            {"user_id": user_id, "entity_id": skill_id},
        )
        print(f"Seeded local RBAC owner {LOCAL_RBAC_OWNER_EMAIL} for skill {skill_id}")

    # Seed additional explicit owners for selected skills (used by edit-form
    # ownership population tests).
    for skill_id, owner_emails in LOCAL_SKILL_OWNER_SEEDS.items():
        for owner_email in owner_emails:
            normalized_email = owner_email.strip().lower()
            if not normalized_email:
                continue

            extra_user_id = await conn.scalar(
                text(
                    "INSERT INTO studio_user (user_id, email, status) "
                    "VALUES (:user_id, :email, 'active') "
                    "ON CONFLICT (email) DO UPDATE SET status = 'active' "
                    "RETURNING user_id"
                ),
                {"user_id": uuid.uuid4(), "email": normalized_email},
            )

            await conn.execute(
                text(
                    "INSERT INTO studio_role_assignment "
                    "(user_id, role, entity_type, entity_id, granted_by) "
                    "SELECT :user_id, 'owner'::studio_role, 'skill'::studio_entity_type, "
                    ":entity_id, :granted_by "
                    "WHERE EXISTS (SELECT 1 FROM skill WHERE skill_id = :entity_id) "
                    "AND NOT EXISTS ("
                    "  SELECT 1 FROM studio_role_assignment "
                    "  WHERE user_id = :user_id AND role = 'owner'::studio_role "
                    "    AND entity_type = 'skill'::studio_entity_type "
                    "    AND entity_id = :entity_id AND revoked_at IS NULL"
                    ")"
                ),
                {
                    "user_id": extra_user_id,
                    "entity_id": skill_id,
                    "granted_by": user_id,
                },
            )
            print(f"Seeded local RBAC owner {normalized_email} for skill {skill_id}")

    # Keep both reviewer-removal states available in the local UI. The configured
    # owner created the first grant and may remove it. A different builder created
    # the second grant, so only that builder or a Super Admin may remove it.
    reviewer_seeds = (
        (LOCAL_RBAC_REMOVABLE_REVIEWER_EMAIL, LOCAL_RBAC_OWNER_EMAIL),
        (
            LOCAL_RBAC_PROTECTED_REVIEWER_EMAIL,
            LOCAL_RBAC_PROTECTED_REVIEWER_GRANTOR_EMAIL,
        ),
    )
    for reviewer_email, grantor_email in reviewer_seeds:
        if not reviewer_email or not grantor_email:
            continue

        reviewer_user_id = await conn.scalar(
            text(
                "INSERT INTO studio_user (user_id, email, status) "
                "VALUES (:user_id, :email, 'active') "
                "ON CONFLICT (email) DO UPDATE SET status = 'active' "
                "RETURNING user_id"
            ),
            {"user_id": uuid.uuid4(), "email": reviewer_email},
        )
        grantor_user_id = await conn.scalar(
            text(
                "INSERT INTO studio_user (user_id, email, status) "
                "VALUES (:user_id, :email, 'active') "
                "ON CONFLICT (email) DO UPDATE SET status = 'active' "
                "RETURNING user_id"
            ),
            {"user_id": uuid.uuid4(), "email": grantor_email},
        )
        await conn.execute(
            text(
                "INSERT INTO studio_role_assignment "
                "(user_id, role, entity_type, entity_id, granted_by) "
                "VALUES (:user_id, 'reviewer'::studio_role, NULL, NULL, :granted_by) "
                "ON CONFLICT (user_id, role) "
                "WHERE revoked_at IS NULL AND entity_type IS NULL "
                "DO UPDATE SET granted_by = EXCLUDED.granted_by"
            ),
            {
                "user_id": reviewer_user_id,
                "granted_by": grantor_user_id,
            },
        )
        print(
            f"Seeded local reviewer {reviewer_email} granted by {grantor_email}"
        )

    allowed_udp_collection_ids = {
        str(entity_id) for entity_id in LOCAL_RBAC_OWNER_UDP_COLLECTION_IDS
    }
    existing_udp_collection_ids = (
        await conn.scalars(
            text(
                "SELECT entity_id::text FROM studio_role_assignment "
                "WHERE user_id = :user_id "
                "AND role = 'owner'::studio_role "
                "AND entity_type = 'udp_data_collection'::studio_entity_type "
                "AND revoked_at IS NULL"
            ),
            {"user_id": user_id},
        )
    ).all()
    for existing_entity_id in existing_udp_collection_ids:
        if existing_entity_id in allowed_udp_collection_ids:
            continue
        await conn.execute(
            text(
                "UPDATE studio_role_assignment "
                "SET revoked_at = now(), revoked_by = :user_id "
                "WHERE user_id = :user_id "
                "AND role = 'owner'::studio_role "
                "AND entity_type = 'udp_data_collection'::studio_entity_type "
                "AND entity_id = :entity_id "
                "AND revoked_at IS NULL"
            ),
            {"user_id": user_id, "entity_id": existing_entity_id},
        )
        print(
            f"Revoked local RBAC owner {LOCAL_RBAC_OWNER_EMAIL} "
            f"for UDP collection {existing_entity_id}"
        )

    for collection_id in LOCAL_RBAC_OWNER_UDP_COLLECTION_IDS:
        await conn.execute(
            text(
                "INSERT INTO studio_role_assignment "
                "(user_id, role, entity_type, entity_id, granted_by) "
                "SELECT :user_id, 'owner'::studio_role, 'udp_data_collection'::studio_entity_type, "
                ":entity_id, :user_id "
                "WHERE EXISTS (SELECT 1 FROM data_collection_configs WHERE id = :entity_id) "
                "AND NOT EXISTS ("
                "  SELECT 1 FROM studio_role_assignment "
                "  WHERE user_id = :user_id AND role = 'owner'::studio_role "
                "    AND entity_type = 'udp_data_collection'::studio_entity_type "
                "    AND entity_id = :entity_id AND revoked_at IS NULL"
                ")"
            ),
            {"user_id": user_id, "entity_id": collection_id},
        )
        print(
            f"Seeded local RBAC owner {LOCAL_RBAC_OWNER_EMAIL} for UDP collection {collection_id}"
        )

    for owner_email in LOCAL_UDP_COLLECTION_A4_OWNER_EMAILS:
        normalized_email = owner_email.strip().lower()
        if not normalized_email:
            continue

        extra_user_id = await conn.scalar(
            text(
                "INSERT INTO studio_user (user_id, email, status) "
                "VALUES (:user_id, :email, 'active') "
                "ON CONFLICT (email) DO UPDATE SET status = 'active' "
                "RETURNING user_id"
            ),
            {"user_id": uuid.uuid4(), "email": normalized_email},
        )

        await conn.execute(
            text(
                "INSERT INTO studio_role_assignment "
                "(user_id, role, entity_type, entity_id, granted_by) "
                "SELECT :user_id, 'owner'::studio_role, 'udp_data_collection'::studio_entity_type, "
                ":entity_id, :granted_by "
                "WHERE EXISTS (SELECT 1 FROM data_collection_configs WHERE id = :entity_id) "
                "AND NOT EXISTS ("
                "  SELECT 1 FROM studio_role_assignment "
                "  WHERE user_id = :user_id AND role = 'owner'::studio_role "
                "    AND entity_type = 'udp_data_collection'::studio_entity_type "
                "    AND entity_id = :entity_id AND revoked_at IS NULL"
                ")"
            ),
            {
                "user_id": extra_user_id,
                "entity_id": "10000000-0000-4000-8000-0000000000a4",
                "granted_by": user_id,
            },
        )
        print(
            f"Seeded local RBAC owner {normalized_email} "
            "for UDP collection 10000000-0000-4000-8000-0000000000a4"
        )

    allowed_udp_data_source_ids = {
        str(entity_id) for entity_id in LOCAL_RBAC_OWNER_UDP_DATA_SOURCE_IDS
    }
    existing_udp_data_source_ids = (
        await conn.scalars(
            text(
                "SELECT entity_id::text FROM studio_role_assignment "
                "WHERE user_id = :user_id "
                "AND role = 'owner'::studio_role "
                "AND entity_type = 'udp_data_source'::studio_entity_type "
                "AND revoked_at IS NULL"
            ),
            {"user_id": user_id},
        )
    ).all()
    for existing_entity_id in existing_udp_data_source_ids:
        if existing_entity_id in allowed_udp_data_source_ids:
            continue
        await conn.execute(
            text(
                "UPDATE studio_role_assignment "
                "SET revoked_at = now(), revoked_by = :user_id "
                "WHERE user_id = :user_id "
                "AND role = 'owner'::studio_role "
                "AND entity_type = 'udp_data_source'::studio_entity_type "
                "AND entity_id = :entity_id "
                "AND revoked_at IS NULL"
            ),
            {"user_id": user_id, "entity_id": existing_entity_id},
        )
        print(
            f"Revoked local RBAC owner {LOCAL_RBAC_OWNER_EMAIL} "
            f"for UDP data source {existing_entity_id}"
        )

    for data_source_id in LOCAL_RBAC_OWNER_UDP_DATA_SOURCE_IDS:
        await conn.execute(
            text(
                "INSERT INTO studio_role_assignment "
                "(user_id, role, entity_type, entity_id, granted_by) "
                "SELECT :user_id, 'owner'::studio_role, 'udp_data_source'::studio_entity_type, "
                ":entity_id, :user_id "
                "WHERE EXISTS (SELECT 1 FROM data_source_configs WHERE id = :entity_id) "
                "AND NOT EXISTS ("
                "  SELECT 1 FROM studio_role_assignment "
                "  WHERE user_id = :user_id AND role = 'owner'::studio_role "
                "    AND entity_type = 'udp_data_source'::studio_entity_type "
                "    AND entity_id = :entity_id AND revoked_at IS NULL"
                ")"
            ),
            {"user_id": user_id, "entity_id": data_source_id},
        )
        print(
            f"Seeded local RBAC owner {LOCAL_RBAC_OWNER_EMAIL} for UDP data source {data_source_id}"
        )

    for owner_email in LOCAL_UDP_DATA_SOURCE_95_OWNER_EMAILS:
        normalized_email = owner_email.strip().lower()
        if not normalized_email:
            continue

        extra_user_id = await conn.scalar(
            text(
                "INSERT INTO studio_user (user_id, email, status) "
                "VALUES (:user_id, :email, 'active') "
                "ON CONFLICT (email) DO UPDATE SET status = 'active' "
                "RETURNING user_id"
            ),
            {"user_id": uuid.uuid4(), "email": normalized_email},
        )

        await conn.execute(
            text(
                "INSERT INTO studio_role_assignment "
                "(user_id, role, entity_type, entity_id, granted_by) "
                "SELECT :user_id, 'owner'::studio_role, 'udp_data_source'::studio_entity_type, "
                ":entity_id, :granted_by "
                "WHERE EXISTS (SELECT 1 FROM data_source_configs WHERE id = :entity_id) "
                "AND NOT EXISTS ("
                "  SELECT 1 FROM studio_role_assignment "
                "  WHERE user_id = :user_id AND role = 'owner'::studio_role "
                "    AND entity_type = 'udp_data_source'::studio_entity_type "
                "    AND entity_id = :entity_id AND revoked_at IS NULL"
                ")"
            ),
            {
                "user_id": extra_user_id,
                "entity_id": "10000000-0000-4000-8000-000000000095",
                "granted_by": user_id,
            },
        )
        print(
            f"Seeded local RBAC owner {normalized_email} "
            "for UDP data source 10000000-0000-4000-8000-000000000095"
        )


async def backfill_local_skill_embeddings(conn) -> None:
    """Populate pgvector embeddings for local seed data so collision checks work."""
    from fastembed import TextEmbedding

    model_name = os.getenv("EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2")
    model = TextEmbedding(model_name)

    await conn.execute(text("ALTER TABLE skill ADD COLUMN IF NOT EXISTS embedding vector(384)"))
    await conn.execute(
        text("ALTER TABLE skill_utterance ADD COLUMN IF NOT EXISTS embedding vector(384)")
    )

    utterance_rows = (
        await conn.execute(
            text(
                "SELECT utterance_id, utterance_text "
                "FROM skill_utterance "
                "WHERE embedding IS NULL "
                "AND utterance_type = 'utterance' "
                "ORDER BY created_at, utterance_id"
            )
        )
    ).all()
    if utterance_rows:
        vectors = list(model.embed([row.utterance_text for row in utterance_rows]))
        for row, vector in zip(utterance_rows, vectors):
            vector_str = "[" + ",".join(str(value) for value in vector.tolist()) + "]"
            await conn.execute(
                text(
                    "UPDATE skill_utterance "
                    "SET embedding = CAST(:embedding AS vector) "
                    "WHERE utterance_id = :utterance_id"
                ),
                {"embedding": vector_str, "utterance_id": row.utterance_id},
            )
        print(f"Backfilled {len(utterance_rows)} local skill utterance embeddings")

    skill_rows = (
        await conn.execute(
            text(
                "SELECT skill_id, skill_name, skill_description "
                "FROM skill "
                "WHERE deleted_at IS NULL "
                "ORDER BY created_at, skill_id"
            )
        )
    ).all()
    for skill in skill_rows:
        utterances = (
            await conn.scalars(
                text(
                    "SELECT utterance_text "
                    "FROM skill_utterance "
                    "WHERE skill_id = :skill_id "
                    "AND utterance_type = 'utterance' "
                    "ORDER BY created_at, utterance_id"
                ),
                {"skill_id": skill.skill_id},
            )
        ).all()
        parts = [f"{skill.skill_name}: {skill.skill_description or ''}"]
        if utterances:
            parts.append(" | ".join(utterances))
        vector = next(model.embed([" ".join(parts)])).tolist()
        vector_str = "[" + ",".join(str(value) for value in vector) + "]"
        await conn.execute(
            text(
                "UPDATE skill SET embedding = CAST(:embedding AS vector) WHERE skill_id = :skill_id"
            ),
            {"embedding": vector_str, "skill_id": skill.skill_id},
        )
    print(f"Backfilled {len(skill_rows)} local skill embeddings")


async def init_studio_db() -> None:
    local_rag_seed_sql = LOCAL_SAMPLE_RAG_SEED_SQL.replace(
        ":rbac_owner_email", f"'{LOCAL_RBAC_OWNER_EMAIL}'"
    )
    local_rag_seed_sql = local_rag_seed_sql.replace(
        ":local_udp_data_source_95_owners",
        ", ".join(f"'{email}'" for email in LOCAL_UDP_DATA_SOURCE_95_OWNER_EMAILS),
    )
    local_rag_seed_sql = local_rag_seed_sql.replace(
        ":local_udp_collection_a4_owners",
        ", ".join(f"'{email}'" for email in LOCAL_UDP_COLLECTION_A4_OWNER_EMAILS),
    )

    # Existing local volumes may predate newer RBAC roles. PostgreSQL requires a
    # newly added enum value to commit before that value can be used by an INSERT.
    async with engine.begin() as conn:
        role_type_exists = await conn.scalar(
            text("SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'studio_role')")
        )
        if role_type_exists:
            for role in ("any_user", "skill_sme", "reviewer"):
                await conn.execute(
                    text(f"ALTER TYPE studio_role ADD VALUE IF NOT EXISTS '{role}'")
                )

    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.execute(
            text("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'processing_status') THEN
                    CREATE TYPE processing_status AS ENUM ('ready', 'error', 'in progress');
                END IF;
            END $$;
        """)
        )
        await conn.execute(
            text("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'llm_config_type') THEN
                    CREATE TYPE llm_config_type AS ENUM ('question', 'answer');
                END IF;
            END $$;
        """)
        )
        await conn.execute(
            text("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'utterance_type_enum') THEN
                    CREATE TYPE utterance_type_enum AS ENUM ('utterance', 'topic');
                END IF;
            END $$;
        """)
        )
        await conn.execute(
            text("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'studio_role') THEN
                    CREATE TYPE studio_role AS ENUM (
                        'owner',
                        'super_admin',
                        'any_user',
                        'skill_sme',
                        'reviewer'
                    );
                END IF;
            END $$;
        """)
        )
        await conn.execute(
            text("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'studio_entity_type') THEN
                    CREATE TYPE studio_entity_type AS ENUM (
                        'skill',
                        'tool',
                        'document_collection',
                        'udp_data_collection',
                        'udp_data_source'
                    );
                END IF;
            END $$;
        """)
        )
        await conn.execute(
            text("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'studio_feedback_category_enum') THEN
                    CREATE TYPE studio_feedback_category_enum AS ENUM (
                        'inaccurate',
                        'missing_content',
                        'slow_or_buggy',
                        'misrouted'
                    );
                END IF;
            END $$;
        """)
        )

        # Existing local volumes may still have the legacy documentcollectiondetails table
        # (BTGAI-3439 removed its model). Its rows hold a non-cascading FK to
        # documentcollections that would make collection deletes fail; CASCADE also drops
        # the kendradatasources.doc_detail_id constraint while keeping the column.
        await conn.execute(text("DROP TABLE IF EXISTS documentcollectiondetails CASCADE"))

        # The ORM model for skill_utterance has a quoted enum default that is
        # valid against the migrated DB but fails when SQLAlchemy generates DDL
        # directly. Create the other tables from models, then create this local
        # table explicitly with the correct default.
        tables = [table for table in Base.metadata.sorted_tables if table.name != "skill_utterance"]
        await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=tables))
        await execute_sql_statements(conn, LOCAL_DIGITAL_COWORKER_SCHEMA_SQL)
        await conn.execute(text("ALTER TABLE skill ALTER COLUMN deleted_at DROP NOT NULL"))
        await conn.execute(text(SKILL_UTTERANCE_SQL))
        await execute_sql_statements(conn, LOCAL_SAMPLE_STUDIO_SEED_SQL)
        await execute_sql_statements(conn, DEV_EXPERT_AGENTS_SEED_SQL)
        await seed_local_digital_coworker_logos(conn)
        await execute_sql_statements(conn, LOCAL_MCP_TOOLS_SEED_SQL)
        await execute_sql_statements(conn, LOCAL_EXPENSE_COLLECTION_SEED_SQL)
        await execute_sql_statements(conn, LOCAL_UTTERANCE_COLLISION_SEED_SQL)
        await backfill_local_skill_embeddings(conn)
        await seed_local_rbac_owner(conn)
        print("Seeded dev expert agents for local Studio")


async def init_rag_db() -> None:
    from rag.database import rag_engine
    from rag.models import Base as RagBase

    local_rag_seed_sql = LOCAL_SAMPLE_RAG_SEED_SQL.replace(
        ":rbac_owner_email", f"'{LOCAL_RBAC_OWNER_EMAIL}'"
    )
    local_rag_seed_sql = local_rag_seed_sql.replace(
        ":local_udp_data_source_95_owners",
        ", ".join(f"'{email}'" for email in LOCAL_UDP_DATA_SOURCE_95_OWNER_EMAILS),
    )
    local_rag_seed_sql = local_rag_seed_sql.replace(
        ":local_udp_collection_a4_owners",
        ", ".join(f"'{email}'" for email in LOCAL_UDP_COLLECTION_A4_OWNER_EMAILS),
    )

    if rag_engine is None:
        print("RAG DB init skipped: rag_engine is not configured")
        return

    async with rag_engine.begin() as conn:
        await conn.run_sync(RagBase.metadata.create_all)
        await conn.execute(
            text("ALTER TABLE data_source_configs ADD COLUMN IF NOT EXISTS status_note JSONB")
        )
        await conn.execute(
            text("ALTER TABLE data_collection_configs ADD COLUMN IF NOT EXISTS status_note JSONB")
        )
        await execute_sql_statements(conn, local_rag_seed_sql)


def migrate_local_db() -> None:
    """Apply repository migrations using the local API container's connection."""
    from rag.database import rag_engine

    if (
        os.getenv("USE_LOCAL_DB") != "1"
        or os.getenv("USE_RAG_LOCAL_DB") != "1"
        or engine.url.host not in {"db", "localhost", "127.0.0.1"}
        or engine.url.database != "agent_studio_local"
    ):
        raise RuntimeError("Refusing to migrate a non-local or legacy database")
    if rag_engine is None or (
        rag_engine.url.host,
        rag_engine.url.port,
        rag_engine.url.database,
    ) != (engine.url.host, engine.url.port, engine.url.database):
        raise RuntimeError("Local Studio and RAG must use the same database")

    migration_dir = Path("/migrations")
    if not (migration_dir / "alembic.ini").is_file():
        raise RuntimeError("Missing migration files. Run npm run backend-local from Studio.")

    env = os.environ.copy()
    env["DATABASE_URL"] = engine.url.set(drivername="postgresql+psycopg").render_as_string(
        hide_password=False
    )

    print("Applying database migrations...", flush=True)
    subprocess.run(
        [sys.executable, "-m", "alembic", "--name", "agent", "upgrade", "head"],
        cwd=migration_dir,
        env=env,
        check=True,
    )


async def main() -> None:
    migrate_local_db()
    # Studio's local RBAC seed grants ownership of UDP collections, so the RAG
    # tables and sample collections must exist before Studio ownership is seeded.
    await init_rag_db()
    await init_studio_db()
    print("Local Studio DB initialized")


if __name__ == "__main__":
    asyncio.run(main())

"""Add administrator-managed Digital Coworker metadata.

Revision ID: 202610210000
Revises: 202610200000
Create Date: 2026-10-21
"""

import json
from pathlib import Path

from alembic import op
from sqlalchemy import text

revision = "202610210000"
down_revision = "202610200000"
branch_labels = None
depends_on = None

_ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "digital_coworker_logos"
_COWORKERS = (
    (
        "General Info",
        "General Info",
        "general-info",
        None,
        0,
        "Roadmap and product information",
        (
            "Answers questions about the Dex roadmap",
            "Shares product roadmap information",
            "Provides feature availability guidance",
            "Directs users to relevant roadmap resources",
        ),
    ),
    (
        "People",
        "Poppy",
        "poppy",
        "poppy-people-ops.svg",
        1,
        "Department: People Ops",
        (
            "Answer HR questions",
            "Update profile and benefits",
            "Create or track HR tickets",
            "Guide policies and processes",
        ),
    ),
    (
        "IT Support",
        "Kota",
        "kota",
        "kota.svg",
        2,
        "Department: IT Support",
        (
            "Troubleshoot issues",
            "Reset access and devices",
            "Create and track IT tickets",
            "Guide software and security help",
        ),
    ),
    (
        "Finance",
        "Journey",
        "journey",
        "frac.svg",
        3,
        "Department: Travel & Expenses",
        (
            "Book travel",
            "Manage expenses",
            "Check policies",
            "Create and track expense reports",
            "Suggest options and approvals",
        ),
    ),
    (
        "Legal",
        "Amicus",
        "amicus",
        "legal.svg",
        4,
        "Department: Legal Support",
        (
            "Answers policy, process, and compliance questions",
            "Drafts and reviews documents",
            "Creates and tracks legal requests",
            "Guides approvals and next steps",
        ),
    ),
)


def _seed_coworker_branding() -> None:
    connection = op.get_bind()
    update = text(
        """
        UPDATE skill_category
        SET display_name = :display_name,
            slug = :slug,
            logo_svg = :logo_svg,
            subtitle = :subtitle,
            capabilities = CAST(:capabilities AS JSONB),
            status = CASE
                WHEN category_name = 'Legal' THEN 'pending'
                ELSE 'active'
            END,
            display_order = :display_order,
            last_updated_by = 'system',
            updated_at = CURRENT_TIMESTAMP
        WHERE category_name = :category_name
          AND deleted_at IS NULL
        """
    )
    for (
        category_name,
        display_name,
        slug,
        logo_file,
        display_order,
        subtitle,
        capabilities,
    ) in _COWORKERS:
        logo_svg = (
            (_ASSET_DIR / logo_file).read_text(encoding="utf-8")
            if logo_file is not None
            else None
        )
        result = connection.execute(
            update,
            {
                "category_name": category_name,
                "display_name": display_name,
                "slug": slug,
                "logo_svg": logo_svg,
                "subtitle": subtitle,
                "capabilities": json.dumps(capabilities),
                "display_order": display_order,
            },
        )
        if result.rowcount == 0:
            print(
                f"Digital Coworker category '{category_name}' was not present; "
                "branding skipped."
            )


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE skill_category
            ADD COLUMN IF NOT EXISTS display_name VARCHAR(100),
            ADD COLUMN IF NOT EXISTS slug VARCHAR(100),
            ADD COLUMN IF NOT EXISTS subtitle VARCHAR(200),
            ADD COLUMN IF NOT EXISTS logo_svg TEXT,
            ADD COLUMN IF NOT EXISTS capabilities JSONB NOT NULL DEFAULT '[]'::jsonb,
            ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'active',
            ADD COLUMN IF NOT EXISTS display_order INTEGER
        """
    )
    _seed_coworker_branding()
    op.execute(
        """
        WITH normalized AS (
            SELECT
                category_id,
                COALESCE(
                    NULLIF(
                        trim(BOTH '-' FROM regexp_replace(
                            lower(category_name), '[^a-z0-9]+', '-', 'g'
                        )),
                        ''
                    ),
                    'coworker-' || left(category_id::text, 8)
                ) AS base_slug
            FROM skill_category
        ),
        ranked AS (
            SELECT
                category_id,
                base_slug,
                row_number() OVER (
                    PARTITION BY base_slug ORDER BY category_id
                ) AS duplicate_number
            FROM normalized
        )
        UPDATE skill_category AS category
        SET
            display_name = COALESCE(category.display_name, category.category_name),
            slug = COALESCE(
                category.slug,
                CASE
                    WHEN ranked.duplicate_number = 1 THEN ranked.base_slug
                    ELSE ranked.base_slug || '-' || left(category.category_id::text, 8)
                END
            )
        FROM ranked
        WHERE ranked.category_id = category.category_id
        """
    )
    op.execute(
        """
        ALTER TABLE skill_category
            ALTER COLUMN display_name SET NOT NULL,
            ALTER COLUMN slug SET NOT NULL
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'skill_category_slug_key'
                  AND conrelid = 'skill_category'::regclass
            ) THEN
                IF to_regclass('public.skill_category_slug_key') IS NOT NULL THEN
                    ALTER TABLE skill_category
                        ADD CONSTRAINT skill_category_slug_key
                        UNIQUE USING INDEX skill_category_slug_key;
                ELSE
                    ALTER TABLE skill_category
                        ADD CONSTRAINT skill_category_slug_key UNIQUE (slug);
                END IF;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'skill_category_status_check'
                  AND conrelid = 'skill_category'::regclass
            ) THEN
                ALTER TABLE skill_category
                    ADD CONSTRAINT skill_category_status_check
                    CHECK (status IN ('active', 'pending', 'inactive'));
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'skill_category_capabilities_array_check'
                  AND conrelid = 'skill_category'::regclass
            ) THEN
                ALTER TABLE skill_category
                    ADD CONSTRAINT skill_category_capabilities_array_check
                    CHECK (jsonb_typeof(capabilities) = 'array');
            END IF;
        END $$
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS ux_skill_category_active_display_name
            ON skill_category (lower(display_name))
            WHERE deleted_at IS NULL;

        CREATE INDEX IF NOT EXISTS ix_skill_category_status_display_order
            ON skill_category (status, display_order, display_name)
            WHERE deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_skill_category_status_display_order")
    op.execute("DROP INDEX IF EXISTS ux_skill_category_active_display_name")
    op.execute(
        """
        ALTER TABLE skill_category
            DROP CONSTRAINT IF EXISTS skill_category_capabilities_array_check,
            DROP CONSTRAINT IF EXISTS skill_category_status_check,
            DROP CONSTRAINT IF EXISTS skill_category_slug_key,
            DROP COLUMN IF EXISTS status,
            DROP COLUMN IF EXISTS display_order,
            DROP COLUMN IF EXISTS capabilities,
            DROP COLUMN IF EXISTS logo_svg,
            DROP COLUMN IF EXISTS subtitle,
            DROP COLUMN IF EXISTS slug,
            DROP COLUMN IF EXISTS display_name
        """
    )

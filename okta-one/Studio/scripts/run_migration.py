"""
Quick migration script to add new tool management columns.
Run from the apps/api directory with the venv activated:
    python run_migration.py
"""

import asyncio
from sqlalchemy import text
from database import engine

MIGRATION_SQL = [
    # Recreate auth_method check constraint on agent_tools to include okta_workload and okta_agent_delegated.
    # NOT VALID skips a full table scan (no lock); VALIDATE runs a cheaper share lock.
    "ALTER TABLE agent_tools DROP CONSTRAINT IF EXISTS agent_tools_auth_method_check",
    "ALTER TABLE agent_tools ADD CONSTRAINT agent_tools_auth_method_check "
    "CHECK (auth_method IN ('none', 'm2m_auth0', 'okta_bearer', 'okta_workload', 'okta_agent_delegated', 'api_key')) "
    "NOT VALID",
    "ALTER TABLE agent_tools VALIDATE CONSTRAINT agent_tools_auth_method_check",
    "ALTER TABLE skill ADD COLUMN IF NOT EXISTS collection_source VARCHAR(20)",
    "ALTER TABLE skill DROP CONSTRAINT IF EXISTS skill_collection_source_check",
    "UPDATE skill SET collection_source = 'UDP' WHERE collection_source = 'Udp'",
    "ALTER TABLE skill ADD CONSTRAINT skill_collection_source_check "
    "CHECK (collection_source IS NULL OR collection_source IN ('Kendra', 'UDP')) NOT VALID",
    "ALTER TABLE skill VALIDATE CONSTRAINT skill_collection_source_check",
    # eval_type discriminator (hitl_2turn | routing_quality | full_quality)
    # plus per-judge job-level aggregates for the 3 new eval judges
    # (relevance, specificity, format_compliance).
    "ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS eval_type TEXT NOT NULL DEFAULT 'routing_quality'",
    "ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS avg_relevance DOUBLE PRECISION",
    "ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS avg_specificity DOUBLE PRECISION",
    "ALTER TABLE eval_jobs ADD COLUMN IF NOT EXISTS avg_format_compliance DOUBLE PRECISION",
]


async def run():
    async with engine.begin() as conn:
        for stmt in MIGRATION_SQL:
            print(f"  → {stmt[:60]}...")
            await conn.execute(text(stmt))
    print("✅ Migration complete")


if __name__ == "__main__":
    asyncio.run(run())

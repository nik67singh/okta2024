"""A database that is behind the deployed code must not take the tools or skills screens down.

BTGAI-3671 added agent_tools.tool_description / input_schema. UAT ran the new image against a
database that did not have them yet, and every query selecting Tool failed with
UndefinedColumnError, including GET /api/skills. optional_columns defers the missing columns
so those queries succeed and the fields read as empty until the migration lands.

Runs against the real local Postgres (the one docker-compose provides) so the information_schema
probe and the deferred SELECT are exercised for real, in a scratch schema.
"""
import os
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.asyncio.engine import create_async_engine as _real_create_async_engine

import optional_columns
from database import Tool
from optional_columns import columns_available, loaded_value

pytestmark = pytest.mark.asyncio

_URL = os.getenv("OPTIONAL_COLUMNS_TEST_DB_URL")
if not _URL:
    pytest.skip("OPTIONAL_COLUMNS_TEST_DB_URL not set", allow_module_level=True)

_SCHEMA = f"optcols_{uuid.uuid4().hex[:8]}"
_BASE_COLS = """
    tool_id uuid primary key, tool_server_name text, tool_name text, tool_server_url text,
    aws_secret_name text, status text, auth_method text, deleted_at timestamptz,
    last_modified_date timestamptz, last_modified_user text
"""


@pytest_asyncio.fixture
async def session():
    # conftest.py patches sqlalchemy.ext.asyncio.create_async_engine with a MagicMock for the
    # whole suite; this module needs a real connection, so it binds the unpatched function.
    engine = _real_create_async_engine(
        _URL, connect_args={"server_settings": {"search_path": _SCHEMA}}
    )
    async with engine.begin() as conn:
        await conn.execute(text(f"CREATE SCHEMA {_SCHEMA}"))
        await conn.execute(text(f"CREATE TABLE {_SCHEMA}.agent_tools ({_BASE_COLS})"))
        await conn.execute(
            text(
                f"INSERT INTO {_SCHEMA}.agent_tools (tool_id, tool_server_name, tool_name, status) "
                "VALUES (gen_random_uuid(), 'kendra', 'search', 'active')"
            )
        )
    optional_columns._state.clear()
    async with AsyncSession(engine) as s:
        yield s
    async with engine.begin() as conn:
        await conn.execute(text(f"DROP SCHEMA {_SCHEMA} CASCADE"))
    await engine.dispose()
    optional_columns._state.clear()


async def test_select_succeeds_when_the_columns_are_missing(session):
    tool = (await session.execute(select(Tool))).scalars().one()

    assert tool.tool_server_name == "kendra"
    assert loaded_value(tool, "tool_description") is None
    assert loaded_value(tool, "input_schema") is None
    assert await columns_available(session, Tool, Tool.tool_description, Tool.input_schema) is False


async def test_joined_select_succeeds_when_the_columns_are_missing(session):
    # The skills list selects Tool alongside another entity's columns.
    rows = (
        await session.execute(select(text("1 AS one"), Tool).select_from(Tool))
    ).all()

    assert len(rows) == 1


async def test_values_load_once_the_migration_is_applied(session, monkeypatch):
    first = (await session.execute(select(Tool))).scalars().one()
    assert loaded_value(first, "tool_description") is None

    await session.execute(
        text(
            f"ALTER TABLE {_SCHEMA}.agent_tools "
            "ADD COLUMN tool_description text, ADD COLUMN input_schema jsonb"
        )
    )
    await session.execute(
        text(f"UPDATE {_SCHEMA}.agent_tools SET tool_description = 'Search', input_schema = '{{\"type\": \"object\"}}'")
    )
    await session.commit()
    session.expunge_all()
    # The negative answer is only cached for RECHECK_SECONDS; skip the wait.
    monkeypatch.setattr(optional_columns, "RECHECK_SECONDS", 0.0)

    tool = (await session.execute(select(Tool))).scalars().one()

    assert loaded_value(tool, "tool_description") == "Search"
    assert loaded_value(tool, "input_schema") == {"type": "object"}
    assert await columns_available(session, Tool, Tool.tool_description, Tool.input_schema) is True


async def test_a_failed_probe_fails_open(session, monkeypatch):
    class _Boom:
        def execute(self, *a, **k):
            raise RuntimeError("probe failed")

    assert optional_columns.columns_present(_Boom(), "agent_tools", ["tool_description"], "x") is True


async def test_tool_routes_build_responses_from_a_row_with_deferred_columns(session):
    """get_all_tools / the create and update responses must not touch the deferred attributes."""
    tool = (await session.execute(select(Tool))).scalars().one()
    from schemas import ToolListResponse

    response = ToolListResponse(
        id=str(tool.tool_id),
        name=tool.tool_server_name,
        mcpServerName=tool.tool_server_name,
        toolNames=[tool.tool_name],
        description=loaded_value(tool, "tool_description"),
        inputSchema=loaded_value(tool, "input_schema"),
        mcpUrl=tool.tool_server_url,
        status=tool.status or "active",
        authMethod=tool.auth_method or "none",
        toolCount=1,
        lastModifiedDate=None,
        lastModifiedUser=None,
    )

    assert response.description is None
    assert response.inputSchema is None


# ── The real tool routes against the old schema ──────────────────────────────

def _principal():
    from middleware.rbac import Principal

    return Principal(user_id=uuid.uuid4(), email="admin@okta.com", is_super_admin=True, groups=[])


@pytest.fixture
def _no_ssrf(monkeypatch):
    import ssrf_guard

    monkeypatch.setattr(ssrf_guard, "assert_safe_url_or_400", lambda *a, **k: None)


async def test_create_tool_persists_on_the_old_schema(session, _no_ssrf):
    import tools
    from schemas import CreateToolRequest

    body = CreateToolRequest(
        mcpUrl="https://mcp.example.com/mcp",
        mcpServerName="jira",
        toolNames=["create_issue", "search_issues"],
        toolDetails=[{"name": "create_issue", "description": "Create", "inputSchema": {"type": "object"}}],
    )

    response = await tools.create_tool(body, principal=_principal(), db=session)

    assert response.mcpServerName == "jira"
    assert response.description is None
    assert response.inputSchema is None
    count = (
        await session.execute(text(f"SELECT count(*) FROM {_SCHEMA}.agent_tools WHERE tool_server_name = 'jira'"))
    ).scalar_one()
    assert count == 2


async def test_update_tool_persists_on_the_old_schema(session, _no_ssrf):
    import tools
    from schemas import UpdateToolRequest

    tool_id = (await session.execute(text(f"SELECT tool_id FROM {_SCHEMA}.agent_tools"))).scalar_one()
    body = UpdateToolRequest(
        mcpServerName="kendra-renamed",
        toolDetails=[{"name": "search", "description": "Search", "inputSchema": {"type": "object"}}],
    )

    response = await tools.update_tool(str(tool_id), body, principal=_principal(), db=session)

    assert response.mcpServerName == "kendra-renamed"
    assert response.description is None


async def test_get_all_tools_lists_on_the_old_schema(session):
    import tools

    listed = await tools.get_all_tools(db=session)

    assert [t.mcpServerName for t in listed] == ["kendra"]
    assert listed[0].description is None


async def test_create_tool_stores_the_schema_once_migrated(session, _no_ssrf, monkeypatch):
    import tools
    from schemas import CreateToolRequest

    await session.execute(
        text(f"ALTER TABLE {_SCHEMA}.agent_tools ADD COLUMN tool_description text, ADD COLUMN input_schema jsonb")
    )
    await session.commit()
    monkeypatch.setattr(optional_columns, "RECHECK_SECONDS", 0.0)
    body = CreateToolRequest(
        mcpUrl="https://mcp.example.com/mcp",
        mcpServerName="jira",
        toolNames=["create_issue"],
        toolDetails=[{"name": "create_issue", "description": "Create", "inputSchema": {"type": "object"}}],
    )

    response = await tools.create_tool(body, principal=_principal(), db=session)

    assert response.description == "Create"
    assert response.inputSchema == {"type": "object"}


async def test_a_scalar_column_select_is_left_alone_when_columns_are_missing(session):
    # select(Model.a, Model.b) loads no entity, so defer() cannot apply and must not be added
    # (SQLAlchemy raises ArgumentError for it). GET /api/eval/datasets runs queries like this.
    rows = (await session.execute(select(Tool.tool_name, Tool.status))).all()

    assert rows == [("search", "active")]


async def test_an_eval_job_insert_and_listing_work_before_the_queue_migration(session):
    """eval_jobs without the BTGAI-3366 columns: the in-process launcher's insert and the dataset
    listing's column-only queries both work."""
    from sqlalchemy import insert

    from database import EvalJob

    await session.execute(
        text(
            "CREATE TABLE eval_jobs (eval_id uuid primary key, status text, skill_ids jsonb, "
            "skill_names jsonb, dataset_id text, total int, completed int, correct int, "
            "accuracy_pct float, eval_type text, avg_correctness float, avg_hallucination float, "
            "avg_relevance float, avg_specificity float, avg_format_compliance float, results jsonb, "
            "experiment_id text, error text, created_at timestamptz default now(), "
            "updated_at timestamptz default now(), created_by text, name text, rerun_of uuid, "
            "description text)"
        )
    )
    eval_id = uuid.uuid4()
    await session.execute(
        insert(EvalJob).values(
            eval_id=eval_id, status="running", skill_ids=[], skill_names=[], dataset_id="ds",
            eval_type="routing_quality", total=0, completed=0, correct=0, accuracy_pct=0.0,
            results=[], experiment_id=None, error=None, created_by="a@x", rerun_of=None,
            description=None,
        )
    )
    await session.commit()

    listed = (
        await session.execute(select(EvalJob.eval_id, EvalJob.dataset_id, EvalJob.status))
    ).all()
    assert listed == [(eval_id, "ds", "running")]
    job = (await session.execute(select(EvalJob))).scalars().one()
    assert loaded_value(job, "answers_prefix") is None

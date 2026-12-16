from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID

import pytest

import dashboard


@pytest.mark.asyncio
async def test_overview_returns_all_sections_and_keeps_section_failures_isolated():
    principal = SimpleNamespace(email="builder@okta.com", is_super_admin=False)
    ok = dashboard.StatusSummary(total=1, statuses={"Active": 1})
    db = AsyncMock()
    rag_db = AsyncMock()

    with (
        patch.object(dashboard, "_skills", AsyncMock(return_value=ok)),
        patch.object(dashboard, "_data_sources", AsyncMock(side_effect=RuntimeError("down"))),
        patch.object(dashboard, "_experiments", AsyncMock(return_value=ok)),
        patch.object(dashboard, "_tools", AsyncMock(return_value=ok)),
    ):
        result = await dashboard.get_dashboard_overview(
            section=None, principal=principal, db=db, rag_db=rag_db
        )

    assert result.coworkerSkills == ok
    assert result.experiments == ok
    assert result.tools == ok
    assert result.dataSources.error == "Unable to load this status."
    db.rollback.assert_awaited_once()
    rag_db.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_overview_can_retry_only_one_section():
    principal = SimpleNamespace(email="builder@okta.com", is_super_admin=False)
    summary = dashboard.StatusSummary(total=2, statuses={"Passed": 1, "Failed": 1})

    with (
        patch.object(dashboard, "_skills", AsyncMock()) as skills,
        patch.object(dashboard, "_data_sources", AsyncMock()) as data_sources,
        patch.object(dashboard, "_experiments", AsyncMock(return_value=summary)) as experiments,
        patch.object(dashboard, "_tools", AsyncMock()) as tools,
    ):
        result = await dashboard.get_dashboard_overview(
            section="experiments", principal=principal, db=AsyncMock(), rag_db=AsyncMock()
        )

    assert result.experiments == summary
    assert result.coworkerSkills is None
    skills.assert_not_awaited()
    data_sources.assert_not_awaited()
    tools.assert_not_awaited()
    experiments.assert_awaited_once()


def test_owned_skills_require_an_owner_grant_even_for_super_admins():
    principal = SimpleNamespace(
        assumed_role=None,
        is_super_admin=True,
        user_id="00000000-0000-0000-0000-000000000001",
    )

    query = dashboard._owned_skills_query(dashboard.select(dashboard.Skill), principal)
    compiled = query.compile()

    assert "JOIN studio_role_assignment" in str(compiled)
    assert "studio_role_assignment.user_id" in str(compiled)
    assert principal.user_id not in str(compiled)
    assert compiled.params["dashboard_owner_user_id"] == principal.user_id


def test_owned_skills_remain_scoped_while_assuming_a_role():
    principal = SimpleNamespace(
        assumed_role="owner",
        user_id="00000000-0000-0000-0000-000000000001",
    )

    query = dashboard._owned_skills_query(dashboard.select(dashboard.Skill), principal)
    compiled = query.compile()

    assert "JOIN studio_role_assignment" in str(compiled)
    assert compiled.params["dashboard_owner_user_id"] == principal.user_id


@pytest.mark.asyncio
async def test_default_overview_loads_only_the_four_status_sections():
    principal = SimpleNamespace(email="builder@okta.com", is_super_admin=False)
    summary = dashboard.StatusSummary()

    with (
        patch.object(dashboard, "_skills", AsyncMock(return_value=summary)),
        patch.object(dashboard, "_data_sources", AsyncMock(return_value=summary)),
        patch.object(dashboard, "_experiments", AsyncMock(return_value=summary)),
        patch.object(dashboard, "_tools", AsyncMock(return_value=summary)),
    ):
        await dashboard.get_dashboard_overview(
            section=None, principal=principal, db=AsyncMock(), rag_db=AsyncMock()
        )



@pytest.mark.asyncio
async def test_owned_data_sources_use_live_rbac_grants():
    principal = SimpleNamespace(
        assumed_role=None,
        user_id="00000000-0000-0000-0000-000000000001",
    )
    db = AsyncMock()
    db.execute.return_value = SimpleNamespace(
        all=lambda: [(UUID("00000000-0000-0000-0000-000000000010"),)]
    )

    result = await dashboard._owned_data_source_ids(db, principal)
    query = db.execute.await_args.args[0]

    assert result == [UUID("00000000-0000-0000-0000-000000000010")]
    assert "studio_role_assignment" in str(query)
    assert "revoked_at IS NULL" in str(query)
    assert query.compile().params["dashboard_data_source_user_id"] == principal.user_id


@pytest.mark.asyncio
async def test_owned_data_sources_remain_scoped_while_assuming_a_role():
    principal = SimpleNamespace(
        assumed_role="owner",
        user_id="00000000-0000-0000-0000-000000000001",
    )
    db = AsyncMock()
    db.execute.return_value = SimpleNamespace(all=lambda: [])

    assert await dashboard._owned_data_source_ids(db, principal) == []
    query = db.execute.await_args.args[0]
    assert query.compile().params["dashboard_data_source_user_id"] == principal.user_id


@pytest.mark.asyncio
async def test_data_source_summary_matches_listing_lifecycle_statuses():
    rag_db = AsyncMock()
    rag_db.execute.return_value = SimpleNamespace(
        all=lambda: [
            ("active", 2),
            ("ready", 1),
            ("approved", 3),
            ("pending_review", 4),
            ("draft", 5),
            ("rejected", 6),
            ("inactive", 7),
        ]
    )
    principal = SimpleNamespace()

    with patch.object(dashboard, "_owned_data_source_ids", AsyncMock(return_value=[])):
        result = await dashboard._data_sources(rag_db, AsyncMock(), principal)

    assert result.total == 21
    assert result.statuses == {
        "Active": 3,
        "Pending": 7,
        "Draft": 5,
        "Failed": 6,
    }


@pytest.mark.asyncio
async def test_skill_summary_buckets_each_skill_status_in_lifecycle_order():
    db = AsyncMock()
    db.execute.return_value = SimpleNamespace(
        all=lambda: [
            ("draft", 1),
            ("staging", 2),
            ("pending", 3),
            ("active", 4),
            ("failed", 5),
            ("deactivated", 6),
        ]
    )
    principal = SimpleNamespace(
        assumed_role="super_admin",
        user_id="00000000-0000-0000-0000-000000000001",
    )

    result = await dashboard._skills(db, principal)

    assert result.total == 21
    assert list(result.statuses.items()) == [
        ("Draft", 1),
        ("Staging", 2),
        ("Pending", 3),
        ("Active", 4),
        ("Failed", 5),
        ("Deactivated", 6),
    ]


@pytest.mark.asyncio
async def test_tool_summary_buckets_each_tool_status():
    db = AsyncMock()
    db.execute.return_value = SimpleNamespace(
        all=lambda: [("active", 4), ("pending", 2), ("disabled", 1)]
    )

    result = await dashboard._tools(db)

    assert result.total == 7
    assert list(result.statuses.items()) == [("Active", 4), ("Pending", 2), ("Disabled", 1)]


@pytest.mark.asyncio
async def test_experiment_summary_uses_latest_scored_dataset_outcomes():
    db = AsyncMock()
    db.execute.return_value = SimpleNamespace(all=lambda: [("Passed", 2), ("Failed", 1)])
    principal = SimpleNamespace(email="builder@okta.com")

    result = await dashboard._experiments(db, principal)
    query = db.execute.await_args.args[0]
    compiled = query.compile()

    assert result.total == 3
    assert result.statuses == {"Passed": 2, "Failed": 1}
    assert "row_number() OVER" in str(compiled)
    assert "eval_jobs.created_by" in str(compiled)
    assert "anon_1.created_by" not in str(compiled)
    assert compiled.params["dashboard_experiment_creator"] == principal.email


def test_status_mapping_totals_only_dashboard_states():
    result = dashboard._summary(
        ["active", "draft", "unknown"],
        {"active": "Active", "draft": "Draft"},
        ["Active", "Draft"],
    )

    assert result.total == 2
    assert result.statuses == {"Active": 1, "Draft": 1}


def test_grouped_status_counts_are_mapped_without_loading_individual_rows():
    result = dashboard._summary_from_counts(
        {"active": 25, "approved": 3, "unknown": 9},
        {"active": "Active", "approved": "Active"},
        ["Active", "Draft"],
    )

    assert result.total == 28
    assert result.statuses == {"Active": 28, "Draft": 0}

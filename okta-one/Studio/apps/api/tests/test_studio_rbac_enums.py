"""StudioRbacResource / StudioRbacAction.

Copies of the Postgres enums the same-named migration
(db/migrations/versions/202609210000_ddl_studio_rbac_policy.py) declares. Unlike
StudioEntityType (tests/test_studio_enums.py), which is explicitly an UNVERIFIED copy with
no runtime check, these two ARE checked against the live database — once per process, at
app startup, by verify_rbac_enums_match_db() (see main.py's `_verify_rbac_enums` startup
hook). This file tests that check's logic directly, against a fake pg_enum/pg_type result
set, rather than a real Postgres connection.

No environment enum: studio_rbac_policy has no `environment` column — each deploy tier
runs its own Aurora cluster, so a row is already scoped to whichever tier's database it
lives in (see the DDL migration's docstring).

filter_by_owner has no enum mirror — it is a plain boolean column (there is exactly one
row-level filter behavior today, Feedback's owned-skills scoping), so nothing to pin here.

What else is checked: that require_policy's call sites actually pass a member of these
enums, not a plain str that happens to compare equal today but gives no protection against
a typo tomorrow.
"""
import inspect

import pytest

from enums import StudioRbacAction, StudioRbacResource


def test_a_member_renders_as_the_bare_label():
    """Same __str__ rationale as StudioEntityType — see its test for why this matters."""
    assert f"{StudioRbacResource.Skill}" == "skill"
    assert f"{StudioRbacAction.Edit}" == "edit"


def test_require_policy_and_get_policy_are_typed_against_the_enum_mirrors():
    """A str-typed resource/action parameter would let a call site pass any typo through to
    the database and rely on the Postgres CHECK/ENUM to catch it at request time instead of
    at review/import time. Pinning the annotation is what makes that impossible."""
    from middleware.rbac import get_policy, require_policy

    require_policy_params = inspect.signature(require_policy).parameters
    assert require_policy_params["resource"].annotation is StudioRbacResource
    assert require_policy_params["action"].annotation is StudioRbacAction

    get_policy_params = inspect.signature(get_policy).parameters
    assert get_policy_params["resource"].annotation is StudioRbacResource
    assert get_policy_params["action"].annotation is StudioRbacAction


def test_route_wiring_modules_import_cleanly_with_typed_require_policy_calls():
    """require_policy/get_policy now reject a plain str at the type level (see the previous
    test) — this just confirms the modules that call them with enum members still import
    and bind their module-level guard instances without error."""
    import eval_routes
    import skills.routes as skill_routes

    assert skill_routes._skill_create_policy is not None
    assert skill_routes._skill_edit_policy is not None
    assert eval_routes._eval_run_policy is not None
    assert eval_routes._dataset_upload_policy is not None


# ── verify_rbac_enums_match_db ────────────────────────────────────────────────


class _FakePgEnumResult:
    """Stands in for the AsyncSession.execute() result of the pg_enum/pg_type query.

    Real asyncpg rows are tuple-like; verify_rbac_enums_match_db only ever reads row[0],
    so a plain list of one-tuples is enough.
    """

    def __init__(self, labels):
        self._labels = labels

    def __iter__(self):
        return iter((label,) for label in self._labels)


class _FakeDb:
    """Dispatches pg_enum/pg_type lookups by the bound :type_name, ignoring call order —
    same rationale as the SQL-text-dispatching fakes elsewhere in this test suite: a fake
    that only replays queued results in order would hide a bug where the wrong type_name is
    bound for a given iteration.
    """

    def __init__(self, labels_by_type: dict):
        self._labels_by_type = labels_by_type

    async def execute(self, stmt, params=None):
        type_name = (params or {}).get("type_name")
        return _FakePgEnumResult(self._labels_by_type.get(type_name, []))


def _matching_labels_by_type():
    return {
        "studio_rbac_resource": [m.value for m in StudioRbacResource],
        "studio_rbac_action": [m.value for m in StudioRbacAction],
    }


@pytest.mark.asyncio
async def test_passes_silently_when_db_and_python_agree():
    from middleware.rbac import verify_rbac_enums_match_db

    await verify_rbac_enums_match_db(_FakeDb(_matching_labels_by_type()))


@pytest.mark.asyncio
async def test_raises_when_a_label_is_missing_from_the_db_type():
    """A label enums.py has that the migration never added — e.g. a reviewer typo'd a new
    StudioRbacResource member without a matching ALTER TYPE ... ADD VALUE."""
    from middleware.rbac import RbacEnumDrift, verify_rbac_enums_match_db

    labels = _matching_labels_by_type()
    labels["studio_rbac_resource"] = [
        v for v in labels["studio_rbac_resource"] if v != "feedback"
    ]

    with pytest.raises(RbacEnumDrift, match="studio_rbac_resource"):
        await verify_rbac_enums_match_db(_FakeDb(labels))


@pytest.mark.asyncio
async def test_raises_when_the_db_type_has_a_label_python_does_not():
    """The reverse drift — a migration added a label enums.py was never updated for."""
    from middleware.rbac import RbacEnumDrift, verify_rbac_enums_match_db

    labels = _matching_labels_by_type()
    labels["studio_rbac_action"] = labels["studio_rbac_action"] + ["archive"]

    with pytest.raises(RbacEnumDrift, match="studio_rbac_action"):
        await verify_rbac_enums_match_db(_FakeDb(labels))


@pytest.mark.asyncio
async def test_reports_every_mismatched_type_in_one_error():
    """A single deploy could plausibly drift more than one type at once (e.g. a migration
    that got half-applied) — the error should name all of them, not just the first."""
    from middleware.rbac import RbacEnumDrift, verify_rbac_enums_match_db

    labels = _matching_labels_by_type()
    labels["studio_rbac_resource"] = []
    labels["studio_rbac_action"] = []

    with pytest.raises(RbacEnumDrift) as exc_info:
        await verify_rbac_enums_match_db(_FakeDb(labels))

    assert "studio_rbac_resource" in str(exc_info.value)
    assert "studio_rbac_action" in str(exc_info.value)


def test_resource_enum_matches_the_migrations_that_define_the_db_type():
    """The startup drift check only runs against a live database, so a member added here
    without its migration (or the reverse) would first fail at deploy. Read the labels the
    migrations create straight from their source instead.

    Skipped where the monorepo's db/ isn't present — Studio's CI image (cicd/Dockerfile)
    copies only Studio/apps/api, so this runs in a full checkout, not in that stage."""
    import re
    from pathlib import Path

    versions = Path(__file__).resolve().parents[4] / "db" / "migrations" / "versions"
    if not versions.is_dir():
        pytest.skip(f"migrations not available at {versions}")

    def quoted(text: str) -> set:
        return set(re.findall(r"['\"]([a-z_]+)['\"]", text))

    created = re.search(
        r"CREATE TYPE studio_rbac_resource AS ENUM \(([^)]*)\)",
        (versions / "202609210000_ddl_studio_rbac_policy.py").read_text(),
    ).group(1)
    added = [
        re.search(r"_RESOURCES = \(([^)]*)\)", (versions / name).read_text()).group(1)
        for name in (
            "202610190000_ddl_studio_rbac_resource_add_page_reads.py",
            "202610210002_ddl_studio_rbac_resource_add_coworkers.py",
        )
    ]

    labels = quoted(created).union(*(quoted(group) for group in added))
    assert labels == {m.value for m in StudioRbacResource}

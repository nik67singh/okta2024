"""Teams, their permission sets and the default permissions live in the database."""

import pytest

from tdi_portal import db, roles
from tdi_portal.roles import Permission, Role


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    engine = create_engine(f"sqlite:///{tmp_path}/t.db")
    db.Base.metadata.create_all(engine)
    monkeypatch.setattr(db, "engine", engine)
    roles.reload()
    yield
    roles.reload()


def test_first_load_seeds_builtin_teams_and_defaults():
    assert {t.key for t in roles.all_teams()} >= {"okta_one", "udp", "devprod"}
    assert roles.team_for_project("okta_one_udp").key == "udp"
    assert roles.team_for_project("infra").key == "devprod"
    assert roles.default_permissions() == {Permission.VIEW_REPORTS}


def test_admin_changes_are_read_from_the_database():
    roles.team_for_project("okta_one")  # seed
    db.save_team("qa", "QA", ["okta_one"], ["trigger_job"], by="a@okta.com")
    roles.reload()
    assert roles.team_for_project("okta_one").key == "qa"  # a project has one owner
    assert Permission.TRIGGER_JOB in roles.effective_permissions(Role.USER, [], ["qa"])
    assert Permission.TRIGGER_JOB not in roles.effective_permissions(Role.USER, [], [])


def test_deleting_a_team_removes_memberships_and_falls_back():
    roles.all_teams()
    db.set_grants("u@okta.com", ["udp"], [], granted_by="a@okta.com")
    db.delete_team("udp")
    roles.reload()
    assert db.get_grants("u@okta.com") == ([], [])
    assert roles.team_for_project("okta_one_udp").key == "devprod"


def test_reload_from_another_thread_mid_check_is_safe(monkeypatch):
    roles.all_teams()  # cached
    real = roles.time.monotonic

    def clock():
        roles.reload()  # the Access tab clears the cache between the check and the read
        return real()
    monkeypatch.setattr(roles.time, "monotonic", clock)
    assert roles._config().teams


def test_admin_has_everything():
    assert roles.effective_permissions(Role.ADMIN, [], []) == frozenset(Permission)


def test_all_teams_and_all_permissions_without_admin():
    roles.all_teams()
    db.save_team("qa", "QA", ["okta_one"], ["onboard_test"], by="a@okta.com")
    roles.reload()
    perms = roles.effective_permissions(Role.USER, ["*"], ["*"])
    assert perms >= {Permission.TRIGGER_JOB, Permission.ONBOARD_TEST, Permission.VIEW_REPORTS}
    assert Permission.MANAGE_ACCESS not in perms  # still not an Admin
    assert roles.in_team(["*"], "anything") and not roles.in_team(["qa"], "udp")
    assert roles.team_label("*") == "All teams"


def test_admin_created_permission_is_checked_by_key():
    roles.all_teams()
    db.save_permission("run_nightly", "Run nightly", by="a@okta.com")
    db.save_team("qa", "QA", [], ["run_nightly"], by="a@okta.com")
    roles.reload()
    assert roles.permission_label("run_nightly") == "Run nightly"
    assert "run_nightly" in roles.effective_permissions(Role.USER, [], ["qa"])
    assert "run_nightly" in roles.effective_permissions(Role.USER, ["run_nightly"], [])
    assert "run_nightly" not in roles.effective_permissions(Role.USER, [], [])
    assert "run_nightly" in roles.effective_permissions(Role.USER, ["*"], [])
    assert "run_nightly" in roles.effective_permissions(Role.ADMIN, [], [])
    db.save_permission("run_nightly", "Nightly runs", by="a@okta.com")  # rename: same key
    roles.reload()
    assert roles.permission_label("run_nightly") == "Nightly runs"


def test_deleting_a_permission_removes_it_everywhere_but_not_builtins():
    roles.all_teams()
    db.save_permission("x", "X", by="a")
    db.save_team("qa", "QA", [], ["x"], by="a")
    db.set_grants("u@okta.com", [], ["x"], granted_by="a")
    assert db.delete_permission("x") and not db.delete_permission("trigger_job")
    roles.reload()
    assert db.get_grants("u@okta.com") == ([], [])
    assert roles.team_by_key("qa").permissions == frozenset()
    assert "trigger_job" in dict(roles.assignable_permissions())

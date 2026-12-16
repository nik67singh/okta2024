"""Access tab handlers: one save/add/delete at a time, and no misleading toast
when a second click is handled after the first one finished. The database
calls are replaced, so no real database is touched."""

import asyncio

import pytest

from tdi_portal import db
from tdi_portal.pages.access import AccessState


class Admin:
    is_admin = True
    email = "admin@okta.com"


def run(handler, state, *args):
    """Run a handler (async generator) and return everything it yielded."""
    async def collect():
        return [out async for out in AccessState.event_handlers[handler].fn(state, *args)]
    return asyncio.run(collect())


class Locked:
    """Stand in for the background handler's state lock outside a server."""

    def __init__(self, state):
        object.__setattr__(self, "_state", state)

    def __getattr__(self, attr):
        return getattr(self._state, attr)

    def __setattr__(self, attr, value):
        setattr(self._state, attr, value)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


@pytest.fixture
def state(monkeypatch):
    calls = []
    monkeypatch.setattr(db, "list_users", lambda: [])
    monkeypatch.setattr(db, "set_grants", lambda *a, **k: calls.append(("set_grants", a)))
    monkeypatch.setattr(db, "add_user", lambda email: calls.append(("add_user", email)))
    monkeypatch.setattr(db, "delete_user", lambda email: calls.append(("delete_user", email)))
    monkeypatch.setattr(db, "get_grants", lambda email: ([], []))

    async def get_state(self, cls):
        return Admin()
    monkeypatch.setattr(AccessState, "get_state", get_state)
    return AccessState(_reflex_internal_init=True), calls


def test_save_shows_busy_then_clears_it(state):
    state, calls = state
    state.editing = "dev@okta.com"
    out = run("save", state)
    assert out[0] is None  # the bare yield that sends the spinner first
    assert [c[0] for c in calls] == ["set_grants"]
    assert state.busy is False and state.editing == "" and "Access updated" in str(out[-1])


def test_second_save_after_the_first_is_silent(state):
    state, calls = state
    state.editing = "dev@okta.com"
    run("save", state)
    # The queued second click: nothing left to save, and no "Admins only" toast.
    assert run("save", state) == [] and len(calls) == 1


def test_second_delete_after_the_first_is_silent(state):
    state, calls = state
    state.deleting = "dev@okta.com"
    first = run("confirm_delete", state)
    assert "Removed dev@okta.com" in str(first[-1]) and state.deleting == "" and state.busy is False
    assert run("confirm_delete", state) == [] and [c[0] for c in calls] == ["delete_user"]


def test_second_add_after_the_first_is_silent(state):
    state, calls = state
    state.new_email = "New@Okta.com "
    first = run("add_user", state)
    assert ("add_user", "new@okta.com") in calls and state.new_email == "" and state.busy is False
    assert first[-1] is not None  # goes straight into the edit checklist
    # A double submit: the field is empty now, so no "Enter a valid email address".
    assert run("add_user", state) == []


def test_busy_blocks_every_action(state):
    state, calls = state
    state.busy, state.editing, state.deleting, state.new_email = True, "a@okta.com", "b@okta.com", "c@okta.com"
    assert run("save", state) == run("confirm_delete", state) == run("add_user", state) == []
    assert calls == []


def test_invalid_email_still_explains_why(state):
    state, calls = state
    state.new_email = "not an email"
    out = run("add_user", state)
    assert "valid email" in str(out[-1]) and calls == []


@pytest.mark.parametrize("handler, field", [
    ("add_user", "new_email"),
    ("save", "editing"),
    ("confirm_delete", "deleting"),
])
@pytest.mark.parametrize("read_fails", [False, True], ids=["old-success", "old-failure"])
def test_old_load_cannot_overwrite_mutation_refresh(state, monkeypatch, handler, field, read_fails):
    state, calls = state
    row = {"email": "dev@okta.com", "role": "User", "last_login": "Never",
           "teams": "—", "permissions": "—"}
    before = [] if handler == "add_user" else [row]
    if handler == "confirm_delete":
        after = []
    elif handler == "save":
        after = [{**row, "teams": "Okta One", "permissions": "Trigger jobs"}]
    else:
        after = [row]
    setattr(state, field, row["email"])
    monkeypatch.setattr("tdi_portal.pages.access._read_access", lambda: {"users": after if calls else before})

    async def exercise():
        loop = asyncio.get_running_loop()
        started = asyncio.Event()
        pending = loop.create_future()
        snapshot = {}

        def delayed_read(executor, read):
            snapshot.update(read())
            started.set()
            return pending

        monkeypatch.setattr(loop, "run_in_executor", delayed_read)
        loading = asyncio.create_task(AccessState.event_handlers["load"].fn(Locked(state)))
        await asyncio.wait_for(started.wait(), timeout=5)
        # Complete the real mutation handler while the old read is still pending.
        _ = [out async for out in AccessState.event_handlers[handler].fn(state)]
        assert calls and state.users == after and state.loaded is True
        if read_fails:
            pending.set_exception(RuntimeError("stale database failure"))
        else:
            pending.set_result(snapshot)
        await loading
        assert state.users == after and state.loaded is True and state.load_error == ""

    asyncio.run(exercise())


@pytest.mark.parametrize("rows", [[], [
    {"email": "dev@okta.com", "role": "User", "last_login": "Never", "teams": "—", "permissions": "—"},
]], ids=["empty", "populated"])
def test_failed_load_can_retry_to_success(state, monkeypatch, rows):
    state, _ = state

    async def exercise():
        loop = asyncio.get_running_loop()
        started = asyncio.Event()
        pending = loop.create_future()

        def delayed_read(executor, read):
            started.set()
            return pending

        monkeypatch.setattr(loop, "run_in_executor", delayed_read)
        loading = asyncio.create_task(AccessState.event_handlers["load"].fn(Locked(state)))
        await asyncio.wait_for(started.wait(), timeout=5)
        pending.set_exception(RuntimeError("database password=secret host=private"))
        await loading
        assert state.loaded is False and state.users == []
        assert state.load_error and "secret" not in state.load_error and "private" not in state.load_error

        started.clear()
        pending = loop.create_future()
        retrying = asyncio.create_task(AccessState.event_handlers["load"].fn(Locked(state)))
        await asyncio.wait_for(started.wait(), timeout=5)
        # Retry switches the error to progress before the database returns.
        assert state.loaded is False and state.load_error == ""
        pending.set_result({"users": rows})
        await retrying
        assert state.users == rows and state.loaded is True and state.load_error == ""

    asyncio.run(exercise())


@pytest.mark.parametrize("handler, field", [
    ("add_user", "new_email"),
    ("save", "editing"),
    ("confirm_delete", "deleting"),
])
def test_successful_mutation_refresh_clears_load_error(state, handler, field):
    state, calls = state
    state.load_error = "Unable to load access settings. Please try again."
    setattr(state, field, "dev@okta.com")
    run(handler, state)
    assert calls and state.users == [] and state.loaded is True and state.load_error == ""


def test_failed_mutation_refresh_preserves_load_error(state, monkeypatch):
    state, _ = state
    state.load_error = "Unable to load access settings. Please try again."

    def fail_read():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr("tdi_portal.pages.access._read_access", fail_read)
    with pytest.raises(RuntimeError, match="database unavailable"):
        state._refresh()
    assert state.loaded is False and state.load_error == "Unable to load access settings. Please try again."


@pytest.mark.parametrize("read_fails", [False, True], ids=["old-success", "old-failure"])
def test_newer_load_wins_over_an_overlapping_retry(state, monkeypatch, read_fails):
    state, _ = state
    row = {"email": "dev@okta.com", "role": "User", "last_login": "Never", "teams": "—", "permissions": "—"}
    state.users, state.loaded = [row], True

    async def exercise():
        loop = asyncio.get_running_loop()
        started = asyncio.Event()
        pending = [loop.create_future(), loop.create_future()]
        reads = []

        def delayed_read(executor, read):
            future = pending[len(reads)]
            reads.append(read)
            started.set()
            return future

        monkeypatch.setattr(loop, "run_in_executor", delayed_read)
        older = asyncio.create_task(AccessState.event_handlers["load"].fn(Locked(state)))
        await asyncio.wait_for(started.wait(), timeout=5)
        assert state.loaded is False  # previously successful rows are not current while reloading
        started.clear()
        newer = asyncio.create_task(AccessState.event_handlers["load"].fn(Locked(state)))
        await asyncio.wait_for(started.wait(), timeout=5)
        pending[1].set_result({"users": [row]})
        await newer
        assert state.users == [row] and state.loaded is True and state.load_error == ""
        if read_fails:
            pending[0].set_exception(RuntimeError("obsolete database failure"))
        else:
            pending[0].set_result({"users": []})
        await older
        assert state.users == [row] and state.loaded is True and state.load_error == ""

    asyncio.run(exercise())


# ---- teams and permissions: one save/delete at a time, and progress shown ----

@pytest.fixture
def config_state(state, monkeypatch):
    """The user fixture, plus team/permission writes recorded and roles kept out of the database."""
    from tdi_portal import roles

    s, calls = state
    monkeypatch.setattr(db, "save_team", lambda *a, **k: calls.append(("save_team", a)))
    monkeypatch.setattr(db, "delete_team", lambda key: calls.append(("delete_team", key)))
    monkeypatch.setattr(db, "save_permission", lambda *a, **k: calls.append(("save_permission", a)))
    monkeypatch.setattr(db, "delete_permission", lambda key: calls.append(("delete_permission", key)) or True)
    monkeypatch.setattr(roles, "assignable_permissions", lambda: [("view_reports", "View reports")])
    monkeypatch.setattr(roles, "team_by_key", lambda key: None)
    monkeypatch.setattr("tdi_portal.pages.access._read_access", lambda: {"users": []})
    return s, calls


def _open(state, handler):
    """Put the state where each handler's dialog is open with something to save or delete."""
    if handler == "save_team":
        state.team_open, state.team_name = True, "QA"
    elif handler == "save_permission":
        state.perm_open, state.perm_label = True, "Run nightly"
    elif handler == "confirm_delete_team":
        state.deleting_team = "qa"
    else:
        state.deleting_perm = "run_nightly"


def _closed(state, handler):
    return {"save_team": not state.team_open, "save_permission": not state.perm_open,
            "confirm_delete_team": state.deleting_team == "",
            "confirm_delete_permission": state.deleting_perm == ""}[handler]


CONFIG_HANDLERS = [("save_team", "save_team"), ("save_permission", "save_permission"),
                   ("confirm_delete_team", "delete_team"), ("confirm_delete_permission", "delete_permission")]


@pytest.mark.parametrize("handler, write", CONFIG_HANDLERS)
def test_config_change_shows_busy_then_clears_it(config_state, handler, write):
    state, calls = config_state
    _open(state, handler)
    out = run(handler, state)
    assert out[0] is None  # the bare yield that sends the spinner first
    assert [c[0] for c in calls] == [write]
    assert state.busy is False and _closed(state, handler)


@pytest.mark.parametrize("handler, write", CONFIG_HANDLERS)
def test_second_config_click_after_the_first_is_silent(config_state, handler, write):
    state, calls = config_state
    _open(state, handler)
    run(handler, state)
    # The queued second click: nothing left to do, and no "Admins only" toast.
    assert run(handler, state) == [] and len(calls) == 1


@pytest.mark.parametrize("handler, write", CONFIG_HANDLERS)
def test_busy_blocks_config_changes(config_state, handler, write):
    state, calls = config_state
    _open(state, handler)
    state.busy = True
    assert run(handler, state) == [] and calls == []


@pytest.mark.parametrize("handler, write", CONFIG_HANDLERS)
def test_failed_config_write_still_clears_busy(config_state, monkeypatch, handler, write):
    state, _ = config_state

    def down(*a, **k):
        raise RuntimeError("database unavailable")
    monkeypatch.setattr(db, write, down)
    _open(state, handler)
    with pytest.raises(RuntimeError, match="database unavailable"):
        run(handler, state)
    assert state.busy is False


@pytest.mark.parametrize("handler", ["new_team", "new_permission"])
def test_new_team_or_permission_waits_for_the_lists(config_state, handler):
    state, _ = config_state
    state.loaded = False
    out = AccessState.event_handlers[handler].fn(state)
    asyncio.run(out) if asyncio.iscoroutine(out) else None
    assert state.team_open is False and state.perm_open is False


@pytest.mark.parametrize("handler, field", [
    ("add_user", "new_email"),
    ("save", "editing"),
    ("confirm_delete", "deleting"),
])
def test_failed_mutation_refresh_during_a_load_shows_retry(state, monkeypatch, handler, field):
    """A mutation that succeeds while a load is pending, but whose own refresh fails,
    must not leave the tables on a skeleton with no way out."""
    state, calls = state
    setattr(state, field, "dev@okta.com")
    reads = []

    def read():
        reads.append(1)
        if calls:  # the refresh after the write
            raise RuntimeError("database unavailable")
        return {"users": []}
    monkeypatch.setattr("tdi_portal.pages.access._read_access", read)

    async def exercise():
        loop = asyncio.get_running_loop()
        started, pending = asyncio.Event(), loop.create_future()

        def delayed_read(executor, fn):
            started.set()
            return pending
        monkeypatch.setattr(loop, "run_in_executor", delayed_read)
        loading = asyncio.create_task(AccessState.event_handlers["load"].fn(Locked(state)))
        await asyncio.wait_for(started.wait(), timeout=5)
        with pytest.raises(RuntimeError, match="database unavailable"):
            _ = [out async for out in AccessState.event_handlers[handler].fn(state)]
        pending.set_result({"users": []})
        await loading
        assert calls and state.loaded is False and state.load_error != ""

    asyncio.run(exercise())


def test_team_sizes_count_by_key_with_the_all_teams_grant():
    """'All teams' is a member of every team, and a label with a comma isn't split."""
    from tdi_portal.pages.access import AccessState
    st = AccessState(_reflex_internal_init=True)
    st.teams = [{"key": "okta_one", "label": "Okta One"}, {"key": "qa", "label": "Platform, QA"}]
    st.users = [
        {"email": "a@okta.com", "role": "User", "teams": "All teams", "team_keys": "*"},
        {"email": "b@okta.com", "role": "User", "teams": "Platform, QA", "team_keys": "qa"},
        {"email": "c@okta.com", "role": "User", "teams": "—", "team_keys": ""},
        {"email": "d@okta.com", "role": "User", "teams": "Okta One, Platform, QA", "team_keys": "okta_one,qa"},
    ]
    sizes = {t["label"]: t["count"] for t in AccessState.computed_vars["team_sizes"].fget(st)}
    assert sizes == {"Okta One": "2", "Platform, QA": "3"}

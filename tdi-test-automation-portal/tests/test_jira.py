"""Create JIRA: the Jira client, the database link, and the Dashboard handler."""

import io
import json
import urllib.error

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import Delete

from tdi_portal import db, jira
from tdi_portal.pages.dashboard import ReportsState
from tests.test_dashboard_coverage_and_analysis import FakeUser, as_user, report, run, state, triage_db  # noqa: F401


@pytest.fixture(autouse=True)
def jira_env(monkeypatch):
    monkeypatch.setenv("TDI_JIRA_SECRET_ARN", "arn:aws:secretsmanager:us-west-2:1:secret:jira-x")
    monkeypatch.setenv("TDI_JIRA_PROJECT_KEY", "DPE")
    monkeypatch.setattr(jira, "_credentials", {"Jira_Username": "svc@example.com", "Jira_APIToken": "tok"})


def test_not_configured_without_secret_or_project(monkeypatch):
    assert jira.is_configured()
    monkeypatch.delenv("TDI_JIRA_SECRET_ARN")
    assert not jira.is_configured()


def test_adf_has_one_paragraph_per_nonblank_line():
    doc = jira._adf("a\n\nb")
    assert doc["type"] == "doc" and [p["content"][0]["text"] for p in doc["content"]] == ["a", "b"]


class FakeResponse:
    def __init__(self, body):
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.body


def test_create_bug_posts_a_bug_to_the_project_and_returns_the_key(monkeypatch):
    sent = {}

    def urlopen(req, timeout):
        sent["url"], sent["body"], sent["auth"] = req.full_url, json.loads(req.data), req.get_header("Authorization")
        return FakeResponse({"key": "DPE-42"})

    monkeypatch.setattr(jira.urllib.request, "urlopen", urlopen)
    key = jira.create_bug("line one\nline two " + "x" * 300, "body", ["l"])
    assert key == "DPE-42"
    assert sent["url"].endswith("/rest/api/3/issue")
    fields = sent["body"]["fields"]
    assert fields["project"] == {"key": "DPE"} and fields["issuetype"] == {"name": "Bug"} and fields["labels"] == ["l"]
    assert "\n" not in fields["summary"] and len(fields["summary"]) == 255
    assert sent["auth"].startswith("Basic ")


def test_jira_error_never_includes_the_credentials(monkeypatch):
    def urlopen(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "x", {}, __import__("io").BytesIO(b'{"errorMessages":["bad"]}'))

    monkeypatch.setattr(jira.urllib.request, "urlopen", urlopen)
    with pytest.raises(jira.JiraError) as e:
        jira.create_bug("s", "d")
    assert "401" in str(e.value) and "tok" not in str(e.value) and "svc@example.com" not in str(e.value)


def test_claim_link_and_release_follow_one_conditional_update_each():
    args = ("p_link", "uat", "t", "case_1")
    assert not db.claim_jira(*args)  # not triaged
    db.set_triage(*args, "flaky", "a@example.com")
    assert not db.claim_jira(*args)  # wrong kind
    db.set_triage(*args, "product_bug", "a@example.com")
    assert db.claim_jira(*args)
    assert not db.claim_jira(*args)  # a second claimer loses
    assert not db.link_jira("p_link", "uat", "t", "other", "DPE-0")  # nothing claimed there
    assert db.link_jira(*args, "DPE-1")
    assert not db.link_jira(*args, "DPE-2")  # a key is never overwritten
    assert not db.claim_jira(*args)  # already has a ticket
    assert db.get_triage()[args]["jira_key"] == "DPE-1"
    db.set_triage(*args, "", "a@example.com")


def test_release_gives_the_case_back_only_while_claimed():
    args = ("p_rel", "uat", "t", "case_1")
    db.set_triage(*args, "product_bug", "a@example.com")
    assert db.claim_jira(*args)
    db.release_jira(*args)
    assert db.claim_jira(*args)  # claimable again
    db.link_jira(*args, "DPE-5")
    db.release_jira(*args)  # a real key is not released
    assert db.get_triage()[args]["jira_key"] == "DPE-5"
    db.set_triage(*args, "", "a@example.com")


def test_absolute_link_uses_the_portal_origin(monkeypatch):
    from tdi_portal.pages.dashboard import _absolute
    monkeypatch.setenv("REFLEX_API_URL", "https://tdi-devprod-portal.atko.ai/")
    assert _absolute("/reports/ci/a b") == "https://tdi-devprod-portal.atko.ai/reports/ci/a b"
    assert _absolute("https://x/y") == "https://x/y"
    monkeypatch.delenv("REFLEX_API_URL")
    assert _absolute("/reports/ci/a") == "/reports/ci/a"


@pytest.fixture
def bug_state(state, triage_db, monkeypatch):  # noqa: F811
    state.days_filter = "7"
    state._all_reports = [report(run="r2", failed_tests=["test_x"]), report(run="r1", days_ago=1, failed_tests=["test_x"])]
    as_user(state, monkeypatch, FakeUser())
    run("load_triage", state)
    run("set_triage", state, "okta_one/uat/ui_test/test_x", "product_bug")
    run("load_triage", state)  # set_triage hands this to the framework as a follow-up event
    return state


def test_create_jira_files_a_ticket_and_links_it(bug_state, monkeypatch):
    filed, linked = [], []
    monkeypatch.setattr(jira, "create_bug", lambda summary, desc, labels=None: filed.append((summary, desc)) or "DPE-7")
    monkeypatch.setattr(db, "claim_jira", lambda *a: True)
    monkeypatch.setattr(db, "link_jira", lambda *a: linked.append(a) or True)
    (item,) = bug_state.frequent_failures
    run("create_jira", bug_state, item["id"])
    assert linked == [("okta_one", "uat", "ui_test", "test_x", "DPE-7")]
    assert "test_x" in filed[0][0] and "Report:" in filed[0][1]
    assert bug_state.jira_pending == ""


def test_create_jira_ignores_a_case_that_is_not_a_product_bug(bug_state, monkeypatch):
    run("set_triage", bug_state, "okta_one/uat/ui_test/test_x", "flaky")
    run("load_triage", bug_state)
    monkeypatch.setattr(jira, "create_bug", lambda *a, **k: pytest.fail("must not file a ticket"))
    (item,) = bug_state.frequent_failures
    run("create_jira", bug_state, item["id"])


def test_create_jira_refuses_another_teams_user(bug_state, monkeypatch):
    as_user(bug_state, monkeypatch, FakeUser(teams=[]))
    monkeypatch.setattr(jira, "create_bug", lambda *a, **k: pytest.fail("must not file a ticket"))
    (item,) = bug_state.frequent_failures
    run("create_jira", bug_state, item["id"])


def test_create_jira_releases_the_claim_when_jira_fails(bug_state, monkeypatch):
    released = []

    def boom(*a, **k):
        raise jira.JiraError(403, "no", not_created=True)  # Jira said no: nothing was made

    monkeypatch.setattr(jira, "create_bug", boom)
    monkeypatch.setattr(db, "claim_jira", lambda *a: True)
    monkeypatch.setattr(db, "release_jira", lambda *a: released.append(a))
    monkeypatch.setattr(db, "link_jira", lambda *a: pytest.fail("must not link"))
    (item,) = bug_state.frequent_failures
    run("create_jira", bug_state, item["id"])
    assert released == [("okta_one", "uat", "ui_test", "test_x")] and bug_state.jira_pending == ""


def test_create_jira_does_not_call_jira_when_someone_else_holds_the_claim(bug_state, monkeypatch):
    monkeypatch.setattr(db, "claim_jira", lambda *a: False)
    monkeypatch.setattr(jira, "create_bug", lambda *a, **k: pytest.fail("must not file a duplicate"))
    (item,) = bug_state.frequent_failures
    run("create_jira", bug_state, item["id"])
    assert bug_state.jira_pending == ""


def test_a_claimed_case_shows_busy_not_a_ticket(bug_state, monkeypatch):
    from tdi_portal import db as _db
    key = ("okta_one", "uat", "ui_test", "test_x")
    bug_state._triage["/".join(key)]["jira_key"] = _db.JIRA_CLAIM
    (item,) = bug_state.frequent_failures
    assert item["jira_key"] == "" and item["jira_busy"] is True


def test_create_jira_also_works_from_a_run_row(bug_state, monkeypatch):
    linked = []
    monkeypatch.setattr(jira, "create_bug", lambda *a, **k: "DPE-8")
    monkeypatch.setattr(db, "claim_jira", lambda *a: True)
    monkeypatch.setattr(db, "link_jira", lambda *a: linked.append(a) or True)
    case_id = bug_state.failures[0]["cases"][0]["id"]
    assert case_id.startswith("runcase:")
    run("create_jira", bug_state, case_id)
    assert linked == [("okta_one", "uat", "ui_test", "test_x", "DPE-8")]


def test_create_jira_refuses_a_second_click_while_one_is_in_flight(bug_state, monkeypatch):
    monkeypatch.setattr(jira, "create_bug", lambda *a, **k: pytest.fail("must not file a second ticket"))
    (item,) = bug_state.frequent_failures
    bug_state.jira_pending = item["id"]
    run("create_jira", bug_state, item["id"])


def test_create_jira_names_the_ticket_when_linking_it_fails(bug_state, monkeypatch):
    monkeypatch.setattr(jira, "create_bug", lambda *a, **k: "DPE-9")
    monkeypatch.setattr(db, "claim_jira", lambda *a: True)

    def boom(*a):
        raise RuntimeError("db down")

    monkeypatch.setattr(db, "link_jira", boom)
    (item,) = bug_state.frequent_failures
    result = run("create_jira", bug_state, item["id"])
    assert "DPE-9" in str(result) and "couldn't be linked" in str(result)
    assert ReportsState.load_triage in result  # the page re-reads the case, which still holds the claim
    assert bug_state.jira_pending == ""


# ---- Safety: never release a claim unless Jira certainly made no ticket ----


def http_error(code):
    return urllib.error.HTTPError("https://jira.example/x", code, "x", {}, io.BytesIO(b'{"errorMessages":["no"]}'))


class BrokenRead(FakeResponse):
    def __init__(self):
        super().__init__({})

    def read(self):
        raise OSError("connection dropped while reading")


def fake_urlopen(monkeypatch, outcome):
    """Replace the network call: raise outcome if it is an exception, else return it.
    Returns the list of requests sent, so a test can count the calls to Jira."""
    sent = []

    def urlopen(req, timeout):
        sent.append(req)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(jira.urllib.request, "urlopen", urlopen)
    return sent


# Jira may already have made the ticket: the request could have been accepted
# before the timeout, the server error or the unreadable reply. (Factories, so
# each test gets a fresh exception / response object.)
MAYBE_CREATED = [
    pytest.param(lambda: TimeoutError("timed out"), id="timeout"),
    pytest.param(lambda: urllib.error.URLError("connection reset"), id="url-error"),
    pytest.param(lambda: http_error(408), id="http-408"),
    pytest.param(lambda: http_error(500), id="http-500"),
    pytest.param(BrokenRead, id="read-fails"),
    pytest.param(lambda: FakeResponse(b"<html>not json</html>"), id="reply-not-json"),
    pytest.param(lambda: FakeResponse(b""), id="empty-reply"),
    pytest.param(lambda: FakeResponse({}), id="reply-without-key"),
    pytest.param(lambda: FakeResponse({"key": ""}), id="empty-key"),
    pytest.param(lambda: FakeResponse({"key": 42}), id="non-string-key"),
    pytest.param(lambda: FakeResponse({"key": db.JIRA_CLAIM}), id="claim-marker-as-key"),
]


@pytest.mark.parametrize("status", [400, 401, 403, 422])
def test_a_known_rejection_is_marked_not_created(monkeypatch, status):
    sent = fake_urlopen(monkeypatch, http_error(status))
    with pytest.raises(jira.JiraError) as e:
        jira.create_bug("s", "d")
    assert e.value.status == status and e.value.not_created is True and len(sent) == 1


@pytest.mark.parametrize("status", [408, 500, 502, 503])
def test_an_uncertain_http_error_is_not_marked_not_created(monkeypatch, status):
    fake_urlopen(monkeypatch, http_error(status))
    with pytest.raises(jira.JiraError) as e:
        jira.create_bug("s", "d")
    assert e.value.status == status and e.value.not_created is False


@pytest.mark.parametrize("status, not_created", [(403, True), (500, False)])
def test_an_unreadable_http_error_keeps_its_creation_classification(monkeypatch, status, not_created):
    error = http_error(status)
    monkeypatch.setattr(error, "read", BrokenRead().read)
    fake_urlopen(monkeypatch, error)
    with pytest.raises(jira.JiraError) as e:
        jira.create_bug("s", "d")
    assert e.value.status == status and e.value.not_created is not_created


@pytest.mark.parametrize("outcome", MAYBE_CREATED)
def test_an_unclear_outcome_is_never_marked_not_created(monkeypatch, outcome):
    fake_urlopen(monkeypatch, outcome())
    with pytest.raises(Exception) as e:
        jira.create_bug("s", "d")
    assert getattr(e.value, "not_created", False) is False


def _missing_secret(monkeypatch):
    def boom():
        raise RuntimeError("secret not found")

    monkeypatch.setattr(jira, "_load_credentials", boom)


def _incomplete_secret(monkeypatch):
    monkeypatch.setattr(jira, "_credentials", {"Jira_Username": "svc@example.com"})  # no token


def _missing_project(monkeypatch):
    monkeypatch.delenv("TDI_JIRA_PROJECT_KEY")


@pytest.mark.parametrize("break_it", [_missing_secret, _incomplete_secret, _missing_project],
                         ids=["secret-unreadable", "secret-incomplete", "project-missing"])
def test_a_failure_before_the_request_is_sent_is_marked_not_created(monkeypatch, break_it):
    break_it(monkeypatch)
    sent = fake_urlopen(monkeypatch, FakeResponse({"key": "DPE-1"}))
    with pytest.raises(jira.JiraError) as e:
        jira.create_bug("s", "d")
    assert e.value.status is None and e.value.not_created is True and sent == []


# ---- Safety: clearing a triage while a ticket is being made ----


def _wipe(args):
    """Remove the row directly, whatever it holds (set_triage will not clear a claim)."""
    with Session(db.engine) as s, s.begin():
        s.execute(delete(db.Triage).where(db.Triage.project == args[0], db.Triage.env == args[1],
                                          db.Triage.test == args[2], db.Triage.case_name == args[3]))


@pytest.fixture
def bug_case():
    """A real product-bug row in the throwaway test database."""
    args = ("p_safe", "uat", "t", "case_1")
    _wipe(args)
    assert db.set_triage(*args, "product_bug", "a@example.com") is True
    yield args
    _wipe(args)


def test_clearing_refuses_a_claimed_case_and_clears_an_unclaimed_one(bug_case):
    assert db.claim_jira(*bug_case)
    assert db.set_triage(*bug_case, "", "a@example.com") is False
    assert db.get_triage()[bug_case]["jira_key"] == db.JIRA_CLAIM  # still there, still claimed
    db.release_jira(*bug_case)
    assert db.set_triage(*bug_case, "", "a@example.com") is True
    assert bug_case not in db.get_triage()
    assert db.set_triage(*bug_case, "", "a@example.com") is False  # nothing left to clear


def test_changing_the_kind_keeps_the_claim_and_the_ticket(bug_case):
    assert db.claim_jira(*bug_case)
    assert db.set_triage(*bug_case, "flaky", "b@example.com") is True
    assert db.get_triage()[bug_case]["jira_key"] == db.JIRA_CLAIM
    assert db.link_jira(*bug_case, "DPE-3")
    assert db.set_triage(*bug_case, "test_fix", "b@example.com") is True
    assert db.get_triage()[bug_case]["jira_key"] == "DPE-3"
    assert db.set_triage(*bug_case, "", "b@example.com") is True  # a linked ticket does not block clearing


def test_a_clear_that_wins_means_the_claim_fails(bug_case):
    assert db.set_triage(*bug_case, "", "a@example.com") is True
    assert not db.claim_jira(*bug_case)


def test_a_claim_made_just_before_the_delete_keeps_the_case(bug_case, monkeypatch):
    """The other order: the claim lands between "clear clicked" and the DELETE.
    No threads or sleeps: the claim is made from inside the DELETE's execute()."""
    claimed = []

    class ClaimsBeforeDelete(Session):
        def execute(self, statement, *args, **kwargs):
            if isinstance(statement, Delete) and not claimed:
                claimed.append(db.claim_jira(*bug_case))
            return super().execute(statement, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(db, "Session", ClaimsBeforeDelete)
        assert db.set_triage(*bug_case, "", "a@example.com") is False
    assert claimed == [True]
    assert db.get_triage()[bug_case]["jira_key"] == db.JIRA_CLAIM


REAL_CASE = ("okta_one", "uat", "ui_test", "test_x")


@pytest.fixture
def real_bug_state(state, monkeypatch):  # noqa: F811
    """Like bug_state, but on the real (throwaway) database, so claims are real."""
    args = REAL_CASE
    _wipe(args)
    state.days_filter = "7"
    state._all_reports = [report(run="r2", failed_tests=["test_x"]), report(run="r1", days_ago=1, failed_tests=["test_x"])]
    as_user(state, monkeypatch, FakeUser())
    db.set_triage(*args, "product_bug", "dev@okta.com")
    run("load_triage", state)
    yield state
    _wipe(args)


def _toast_text(result):
    return str(result).lower()


def test_dashboard_reloads_and_warns_when_a_clear_is_refused(real_bug_state):
    assert db.claim_jira(*REAL_CASE)  # someone is making the ticket
    result = run("set_triage", real_bug_state, "/".join(REAL_CASE), "product_bug")  # the current kind = clear
    assert ReportsState.load_triage in result and "wasn't cleared" in _toast_text(result)
    assert db.get_triage()[REAL_CASE]["jira_key"] == db.JIRA_CLAIM


def test_the_busy_button_no_longer_tells_people_to_clear_the_triage():
    import inspect
    from tdi_portal.pages import dashboard
    assert "clear the triage and set it again" not in inspect.getsource(dashboard)


# ---- Safety: what the Create JIRA handler does after a failure ----


@pytest.mark.parametrize("outcome", MAYBE_CREATED)
def test_create_jira_keeps_the_claim_when_the_outcome_is_unclear(real_bug_state, monkeypatch, outcome):
    sent = fake_urlopen(monkeypatch, outcome())
    (item,) = real_bug_state.frequent_failures
    result = run("create_jira", real_bug_state, item["id"])
    assert "may" in _toast_text(result)  # a ticket may exist: check Jira before retrying
    assert real_bug_state.jira_pending == ""
    assert db.get_triage()[REAL_CASE]["jira_key"] == db.JIRA_CLAIM
    run("create_jira", real_bug_state, item["id"])  # a second click from this stale page
    assert len(sent) == 1  # refused by the claim: Jira was not called again


@pytest.mark.parametrize("break_it", [lambda m: fake_urlopen(m, http_error(403)), _missing_secret],
                         ids=["jira-rejected", "before-request-sent"])
def test_create_jira_releases_the_claim_only_when_nothing_was_made(real_bug_state, monkeypatch, break_it):
    break_it(monkeypatch)
    (item,) = real_bug_state.frequent_failures
    result = run("create_jira", real_bug_state, item["id"])
    assert ReportsState.load_triage in result
    assert real_bug_state.jira_pending == ""
    assert db.get_triage()[REAL_CASE]["jira_key"] == ""  # claimable again


def test_create_jira_reports_both_errors_when_the_release_fails(real_bug_state, monkeypatch):
    def rejected(*a, **k):
        raise jira.JiraError(403, "no permission", not_created=True)

    def release_fails(*a):
        raise RuntimeError("db down")

    monkeypatch.setattr(jira, "create_bug", rejected)
    monkeypatch.setattr(db, "release_jira", release_fails)
    (item,) = real_bug_state.frequent_failures
    result = run("create_jira", real_bug_state, item["id"])
    assert "no permission" in str(result) and "db down" in str(result)
    assert real_bug_state.jira_pending == ""  # the guard is cleared whatever failed
    assert db.get_triage()[REAL_CASE]["jira_key"] == db.JIRA_CLAIM

    other = (*REAL_CASE[:3], "test_y")
    try:
        db.set_triage(*other, "product_bug", "dev@okta.com")
        real_bug_state._all_reports = [report(run="r3", failed_tests=["test_y"]),
                                      report(run="r2", days_ago=1, failed_tests=["test_y"])]
        run("load_triage", real_bug_state)
        monkeypatch.setattr(jira, "create_bug", lambda *a, **k: "DPE-12")
        (item,) = real_bug_state.frequent_failures
        run("create_jira", real_bug_state, item["id"])
        assert db.get_triage()[other]["jira_key"] == "DPE-12"  # unrelated cases still work
        assert real_bug_state.jira_pending == ""
    finally:
        _wipe(other)


def test_create_jira_still_names_the_ticket_when_linking_fails_on_the_real_db(real_bug_state, monkeypatch):
    fake_urlopen(monkeypatch, FakeResponse({"key": "DPE-11"}))

    def boom(*a):
        raise RuntimeError("db down")

    monkeypatch.setattr(db, "link_jira", boom)
    (item,) = real_bug_state.frequent_failures
    result = run("create_jira", real_bug_state, item["id"])
    assert "DPE-11" in str(result) and ReportsState.load_triage in result
    assert real_bug_state.jira_pending == ""
    assert db.get_triage()[REAL_CASE]["jira_key"] == db.JIRA_CLAIM  # the claim stays: the ticket exists

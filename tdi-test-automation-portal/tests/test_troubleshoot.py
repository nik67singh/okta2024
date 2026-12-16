"""AI troubleshooting on the Onboarding tab (tdi_portal/troubleshoot.py). No
real model calls: Bedrock is replaced by a fake that records the request."""

import io
import json

import pytest

from tdi_portal import onboarding_content as c
from tdi_portal import troubleshoot as t

GOOD = {"summary": "Run ocm auth artifactory, then pip install.", "category": "local", "confidence": "high",
        "likely_causes": ["JFrog auth expired", "handler not initialised"],
        "steps": ["Run ocm auth artifactory.", "Run pip install."],
        "commands": ['eval "$(ocm handler init)"\npip install -r requirements.txt'],
        "escalate": False, "escalate_reason": ""}


class FakeBedrock:
    def __init__(self, body):
        self.body, self.calls = body, []

    def invoke_model(self, modelId, body):
        self.calls.append({"model": modelId, **json.loads(body)})
        return {"body": io.BytesIO(json.dumps(self.body).encode())}


@pytest.fixture
def bedrock(monkeypatch):
    t._cache.clear()
    fake = FakeBedrock({"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(GOOD)}]})
    monkeypatch.setattr(t.boto3, "client", lambda *a, **kw: fake)
    return fake


def test_the_prompt_carries_our_project_knowledge():
    system, user = t.build_prompts("okta_one", "uat", "pip install fails", "ERROR: No matching distribution")
    for fact in (c.AWS_PROFILE, c.AWS_ACCOUNT, c.REPORT_BUCKET, c.REPO, c.ECR_NAMESPACE, c.SUPPORT_CHANNEL["name"],
                 *(c.secret_name(b["secret"], "uat") for b in c.BOTS), *(q for q, _ in c.FAQ)):
        assert fact in system, fact
    assert "Never ask for or repeat passwords, tokens or session cookies" in system
    assert "Project: okta_one" in user and "Environment: uat" in user and "No matching distribution" in user


def test_long_pastes_keep_their_end():
    _, user = t.build_prompts("okta_one", "dev", "q" * 5000, "x" * 20000 + "THE ERROR")
    assert user.count("q") <= t.MAX_QUESTION and user.endswith("THE ERROR") and "x" * (t.MAX_DETAILS + 1) not in user


def test_ask_returns_the_structured_answer_and_caches_it(bedrock):
    a = t.ask("okta_one", "uat", "pip install fails", "trace")
    assert a["summary"] == GOOD["summary"] and a["commands"] == GOOD["commands"]     # commands keep their newlines
    call = bedrock.calls[0]
    assert call["model"] == t.MODEL_ID and call["output_config"]["format"]["schema"] is not None
    assert "temperature" not in call
    assert t.ask("okta_one", "uat", "pip install fails", "trace") == a and len(bedrock.calls) == 1
    t.ask("okta_one_studio", "uat", "pip install fails", "trace")                    # another project: another call
    assert len(bedrock.calls) == 2


@pytest.mark.parametrize("body, says", [
    ({"stop_reason": "refusal", "content": []}, "declined"),
    ({"stop_reason": "max_tokens", "content": []}, "cut off"),
    ({"stop_reason": "end_turn", "content": []}, "empty"),
    ({"stop_reason": "end_turn", "content": [{"type": "text", "text": "not json"}]}, "expected format"),
])
def test_unusable_answers_raise(monkeypatch, body, says):
    t._cache.clear()
    monkeypatch.setattr(t.boto3, "client", lambda *a, **kw: FakeBedrock(body))
    with pytest.raises(ValueError, match=says):
        t.ask("okta_one", "uat", "a real question")


def test_the_cache_is_bounded(bedrock, monkeypatch):
    monkeypatch.setattr(t, "MAX_CACHE", 3)
    for i in range(5):
        t.ask("okta_one", "uat", f"question number {i}")
    assert len(t._cache) == 3


# ---- the Onboarding card ----

class _Stand(dict):
    __getattr__ = dict.get

    def __setattr__(self, k, v):
        self[k] = v

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def _user(email="u@okta.com", admin=False, teams=("okta_one",)):
    from types import SimpleNamespace
    return SimpleNamespace(_email=email, is_admin=admin, _team_keys=list(teams), refresh_grants=lambda: None)


def _run_ask(form, email="u@okta.com", admin=False, teams=("okta_one",), **state):
    import asyncio
    from tdi_portal.pages.onboarding import TroubleshootState
    st = _Stand(**{"project": "okta_one", "env": "uat", "question": "", "details": "", "asking": False, "error": "",
                   "answer": {}, "_last_ask": 0.0, "used_today": 0, "limit_today": 0, **state})
    user = _user(email, admin, teams)

    async def get_state(cls):
        return user
    st["get_state"] = get_state
    st["_limit_for"] = TroubleshootState._limit_for
    asyncio.run(TroubleshootState.event_handlers["ask"].fn(st, form))
    return st


@pytest.fixture(autouse=True)
def _fresh_questions():
    from sqlalchemy import delete
    from sqlalchemy.orm import Session
    from tdi_portal import db
    with Session(db.engine) as s, s.begin():
        s.execute(delete(db.AiQuestion))
    yield


def test_the_card_asks_and_shows_the_answer(bedrock):
    st = _run_ask({"question": "pip install fails on my laptop", "details": "trace"})
    assert st.asking is False and st.error == "" and st.answer["summary"] == GOOD["summary"]
    assert "Project: okta_one" in bedrock.calls[0]["messages"][0]["content"]


@pytest.mark.parametrize("form, email, state, says", [
    ({"question": "pip install fails on my laptop"}, "", {}, "Sign in"),
    ({"question": "help"}, "u@okta.com", {}, "few words"),
    ({"question": "pip install fails on my laptop"}, "u@okta.com", {"_last_ask": 10**12}, "few seconds"),
])
def test_the_card_refuses_before_calling_the_model(bedrock, form, email, state, says, monkeypatch):
    import time
    if state:
        monkeypatch.setattr(time, "monotonic", lambda: 10**12 + 1)
    st = _run_ask(form, email=email, **state)
    assert says in st.error and bedrock.calls == []


def test_a_model_failure_shows_a_message_not_a_crash(monkeypatch):
    t._cache.clear()

    def boom(*a, **kw):
        raise RuntimeError("throttled")
    monkeypatch.setattr(t.boto3, "client", boom)
    st = _run_ask({"question": "pip install fails on my laptop"})
    assert st.asking is False and "Couldn't get an answer" in st.error and c.SUPPORT_CHANNEL["name"] in st.error


def test_the_card_still_lists_the_common_problems():
    from tdi_portal.pages.onboarding import faq
    text = str(faq().render())
    assert "Troubleshoot with AI" in text and "Common problems" in text
    import re
    for group, items in c.FAQ_GROUPS:
        assert group in text, group
        for q, _ in items:  # rendered text escapes quotes and dashes: match the longest plain word
            word = max(re.findall(r"[A-Za-z]{4,}", q), key=len)
            assert word in text, q


def test_common_problems_cover_every_area_and_use_real_names():
    assert len(c.FAQ) >= 12 and len(c.FAQ_GROUPS) == 4
    assert c.FAQ == [qa for _, items in c.FAQ_GROUPS for qa in items]
    text = " ".join(a for _, a in c.FAQ)
    for fact in (c.AWS_PROFILE, c.AWS_ACCOUNT, "ocm auth artifactory", "playwright install chromium",
                 "run_test_docker.sh", "PLAYWRIGHT_HEADLESS=0"):
        assert fact in text, fact
    # No project-specific advice: every fix holds for every bot.
    for b in c.BOT_IDS:
        assert f"bot_tests/{b}/" not in text


# ---- daily limits: 10 no team yet, 20 in a team, 50 Admin ----

@pytest.mark.parametrize("admin, teams, limit", [(False, (), 10), (False, ("okta_one",), 20), (True, (), 50)])
def test_the_limit_follows_who_is_asking(admin, teams, limit):
    from tdi_portal.pages.onboarding import TroubleshootState
    assert TroubleshootState._limit_for(_user(admin=admin, teams=teams)) == limit
    assert TroubleshootState._limit_for(_user(email="")) == 0          # no verified identity: none


@pytest.mark.parametrize("admin, teams, limit", [(False, (), 10), (False, ("okta_one",), 20), (True, (), 50)])
def test_each_tier_stops_at_its_limit(bedrock, monkeypatch, admin, teams, limit):
    import time
    clock = [10**9]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    for i in range(limit):
        clock[0] += 10   # past the few-seconds spacing
        st = _run_ask({"question": f"pip install fails, attempt {i}"}, admin=admin, teams=teams)
        assert st.error == "" and st.used_today == i + 1, (i, st.error)
    clock[0] += 10
    st = _run_ask({"question": "pip install fails, one more"}, admin=admin, teams=teams)
    assert f"today's {limit} AI questions" in st.error and len(bedrock.calls) == limit
    if not admin and not teams:
        assert "Joining a team raises it to 20" in st.error


def test_a_failed_call_gives_the_question_back(monkeypatch):
    from tdi_portal import db
    t._cache.clear()

    def boom(*a, **kw):
        raise RuntimeError("throttled")
    monkeypatch.setattr(t.boto3, "client", boom)
    st = _run_ask({"question": "pip install fails on my laptop"})
    assert "Couldn't get an answer" in st.error and db.ai_questions_today("u@okta.com") == 0 and st.used_today == 0


def test_the_count_is_per_person_and_per_day(bedrock, monkeypatch):
    from datetime import timedelta
    from sqlalchemy import update
    from sqlalchemy.orm import Session
    from tdi_portal import db
    for who in ("a@okta.com", "b@okta.com"):
        db.reserve_ai_question(who, 20)
    assert db.ai_questions_today("a@okta.com") == 1 and db.ai_questions_today("A@okta.com") == 1
    with Session(db.engine) as s, s.begin():                      # yesterday's question doesn't count
        s.execute(update(db.AiQuestion).where(db.AiQuestion.email == "a@okta.com")
                  .values(asked_at=db._day_start() - timedelta(minutes=1)))
    assert db.ai_questions_today("a@okta.com") == 0 and db.ai_questions_today("b@okta.com") == 1


def test_concurrent_tabs_cant_go_over_the_limit():
    import threading
    from tdi_portal import db
    ok, refused, lock = [], [], threading.Lock()
    barrier = threading.Barrier(15)

    def ask():
        barrier.wait()
        try:
            db.reserve_ai_question("tabs@okta.com", 10)
            with lock:
                ok.append(1)
        except db.AiLimitReached:
            with lock:
                refused.append(1)
    ts = [threading.Thread(target=ask) for _ in range(15)]
    [x.start() for x in ts]
    [x.join() for x in ts]
    assert len(ok) == 10 and len(refused) == 5


def test_the_card_shows_whats_left(monkeypatch):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages.onboarding import TroubleshootState
    for _ in range(18):
        db.reserve_ai_question("u@okta.com", 20)
    st = _Stand(used_today=0, limit_today=0)
    user = _user()

    async def get_state(cls):
        return user
    st["get_state"] = get_state
    st["_limit_for"] = TroubleshootState._limit_for
    asyncio.run(TroubleshootState.event_handlers["load_allowance"].fn(st))
    assert (st.used_today, st.limit_today) == (18, 20)
    assert TroubleshootState.left_today.fget(st) == 2
    assert TroubleshootState.allowance_note.fget(st) == "2 of 20 questions left today"


# ---- PR #37 review ----

def test_the_busy_flag_is_cleared_even_when_the_ask_is_cancelled(monkeypatch):
    import asyncio
    t._cache.clear()

    def cancelled(*a, **kw):
        raise asyncio.CancelledError()
    monkeypatch.setattr(t, "ask", cancelled)
    with pytest.raises(asyncio.CancelledError):
        _run_ask({"question": "pip install fails on my laptop"})
    # _run_ask raised before returning the stand-in, so check through a second ask:
    monkeypatch.setattr(t, "ask", lambda *a, **kw: GOOD)
    st = _run_ask({"question": "pip install fails on my laptop"}, asking=False)
    assert st.asking is False and st.answer["summary"] == GOOD["summary"]


def test_the_busy_flag_is_cleared_when_giving_the_question_back_fails(monkeypatch):
    from tdi_portal import db
    t._cache.clear()

    def boom(*a, **kw):
        raise RuntimeError("throttled")

    def db_down(*a, **kw):
        raise RuntimeError("database is down")
    monkeypatch.setattr(t.boto3, "client", boom)
    monkeypatch.setattr(db, "release_ai_question", db_down)
    st = _run_ask({"question": "pip install fails on my laptop"})
    assert st.asking is False and "Couldn't get an answer" in st.error
    # Not given back in the database, so the badge keeps counting it.
    assert st.used_today == 1 == db.ai_questions_today("u@okta.com")


def test_clear_remounts_the_pasted_log_and_ask_isnt_disabled_by_a_stale_count():
    from tdi_portal.pages.onboarding import TroubleshootState, faq
    st = _Stand(question="q", details="old log", error="", answer={"summary": "x"}, form_rev=0)
    TroubleshootState.event_handlers["clear"].fn(st)
    assert st.details == "" and st.form_rev == 1
    tree = str(faq().render())
    assert "details-" in tree and "form_rev" in tree
    ask = next(n for n in _walk(faq().render()) if n.get("name") == "RadixThemesButton" and "Ask AI" in str(n))
    assert not any(p.startswith("disabled") for p in ask.get("props", []))


def _walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)

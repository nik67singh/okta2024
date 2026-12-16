"""Tests for the helper code the AI failure analysis sends besides the failing
test itself: functions in its traceback and the fixtures it takes.

S3 is replaced with a dict of uploaded files, so no AWS access is needed.
"""

import pytest

from tdi_portal import failure_analysis, s3_reports

RUN = "okta_one/uat/ui_test/r1/test_code/"
TEST_PATH = "bot_tests/okta_one/ui_tests/test_chat.py"

TEST_FILE = '''\
import pytest


@pytest.fixture
def chat_text():
    return "hello"


def logged_in_page():
    """Not a fixture: a plain function that happens to share a name."""


def test_send(logged_in_page, chat_text, page):
    ChatPage(logged_in_page).send(chat_text)
'''
UI_CONFTEST = '''\
import pytest


@pytest.fixture
def logged_in_page(page):
    page.goto("/login")
    return page
'''
PARENT_CONFTEST = '''\
import pytest


@pytest.fixture
def logged_in_page():
    return "the parent's version"
'''
CHAT_PAGE = '''\
class OldChatPage:
    def send(self, text):
        return "old"


class ChatPage:
    def __init__(self, page):
        self.page = page

    def send(self, text):
        self.page.fill("#msg", text)
        self.page.click("#send")
'''
# --tb=short, outermost frame first, as the suites print it.
TRACEBACK = f"""\
{TEST_PATH}:15: in test_send
    ChatPage(logged_in_page).send(chat_text)
bot_tests/okta_one/ui_tests/pages/chat_page.py:12: in send
    self.page.click("#send")
.venv/lib/python3.12/site-packages/playwright/sync_api/_generated.py:15512: in click
    self._sync(...)
/opt/hostedtoolcache/Python/3.12/x64/lib/python3.12/site-packages/tdi_ai_testing/utils/retry.py:40: in wrapper
    return fn(*a)
bot_tests/okta_one/self_healing/smart_locator.py:88: in find
    raise TimeoutError("#send not found")
E   TimeoutError: #send not found
"""


@pytest.fixture
def uploaded(monkeypatch):
    """The run's test_code/ upload, read through a fake S3, with reads recorded."""
    files = {
        RUN + TEST_PATH: TEST_FILE,
        RUN + "bot_tests/okta_one/ui_tests/conftest.py": UI_CONFTEST,
        RUN + "bot_tests/okta_one/conftest.py": PARENT_CONFTEST,
        RUN + "bot_tests/okta_one/ui_tests/pages/chat_page.py": CHAT_PAGE,
    }
    reads = []
    monkeypatch.setattr(s3_reports, "read_text", lambda key, max_bytes, tail=False: reads.append(key) or files[key])
    return sorted(files), reads


def run_helpers(code_files, texts=(TRACEBACK,)):
    sources = {}
    code, missing = failure_analysis._code(code_files, ["test_send"], list(texts), sources)
    assert missing == []
    return failure_analysis._helpers(code_files, code, list(texts), sources)


def test_traceback_functions_come_first_then_the_nearest_fixtures(uploaded):
    helpers, _ = run_helpers(uploaded[0])
    assert [label for label, _ in helpers] == [
        "bot_tests/okta_one/ui_tests/pages/chat_page.py::send",
        "bot_tests/okta_one/ui_tests/conftest.py::logged_in_page",
        f"{TEST_PATH}::chat_text",
    ]
    # The traceback's line picks ChatPage.send, not OldChatPage.send.
    assert 'self.page.click("#send")' in helpers[0][1] and "old" not in helpers[0][1]
    # The nearest conftest's fixture, not the parent's, and not the plain function in the test file.
    assert 'page.goto("/login")' in helpers[1][1]
    assert helpers[2][1].startswith("@pytest.fixture")


def test_code_that_was_not_uploaded_is_a_gap_and_libraries_are_left_out(uploaded):
    _, gaps = run_helpers(uploaded[0])
    assert gaps == [
        "Test code: not uploaded for smart_locator.py::find",
        "Framework code (tdi_ai_testing): not included (wrapper)",
    ]
    assert not any("click" in g or "playwright" in g for g in gaps)


def test_each_file_is_read_once(uploaded):
    code_files, reads = uploaded
    run_helpers(code_files)
    assert len(reads) == len(set(reads))


def test_helpers_are_capped(uploaded, monkeypatch):
    monkeypatch.setattr(failure_analysis, "MAX_HELPERS", 1)
    helpers, _ = run_helpers(uploaded[0])
    assert [label for label, _ in helpers] == ["bot_tests/okta_one/ui_tests/pages/chat_page.py::send"]


def test_without_a_traceback_the_fixtures_are_still_sent(uploaded):
    helpers, gaps = run_helpers(uploaded[0], texts=(f"{TEST_PATH}::test_send FAILED",))
    assert [label.rsplit("::", 1)[1] for label, _ in helpers] == ["logged_in_page", "chat_text"] and gaps == []


def test_a_frame_in_the_test_file_itself_is_not_sent_twice(uploaded):
    texts = (TRACEBACK.replace("bot_tests/okta_one/ui_tests/pages/chat_page.py:12: in send",
                               f"{TEST_PATH}:5: in chat_text"),)
    helpers, _ = run_helpers(uploaded[0], texts)
    assert [label for label, _ in helpers].count(f"{TEST_PATH}::chat_text") == 1


def test_two_same_named_methods_in_the_traceback_are_both_sent(uploaded, monkeypatch):
    # ChatPage.send (line 12) calls OldChatPage.send (line 3): both ran, both are sent.
    texts = (TRACEBACK.replace(
        "bot_tests/okta_one/ui_tests/pages/chat_page.py:12: in send\n",
        "bot_tests/okta_one/ui_tests/pages/chat_page.py:12: in send\n    super().send(text)\n"
        "bot_tests/okta_one/ui_tests/pages/chat_page.py:3: in send\n"),)
    helpers, _ = run_helpers(uploaded[0], texts)
    labels = [label for label, _ in helpers]
    assert labels[:2] == ["bot_tests/okta_one/ui_tests/pages/chat_page.py::send",
                          "bot_tests/okta_one/ui_tests/pages/chat_page.py::send (line 10)"]
    assert '"old"' in helpers[0][1] and "click" in helpers[1][1]


def test_the_same_methods_frames_are_sent_once(uploaded):
    texts = (TRACEBACK, TRACEBACK)  # e.g. the report and the CI log
    helpers, _ = run_helpers(uploaded[0], texts)
    assert [label for label, _ in helpers].count("bot_tests/okta_one/ui_tests/pages/chat_page.py::send") == 1


def test_a_fixture_two_tests_take_stops_at_its_nearest_definition(uploaded, monkeypatch):
    code_files, _ = uploaded
    second_test = TEST_FILE + "\n\ndef test_other(logged_in_page):\n    pass\n"
    monkeypatch.setattr(s3_reports, "read_text", lambda key, max_bytes, tail=False: (
        second_test if key.endswith("test_chat.py") else {
            RUN + "bot_tests/okta_one/ui_tests/conftest.py": UI_CONFTEST,
            RUN + "bot_tests/okta_one/conftest.py": PARENT_CONFTEST,
            RUN + "bot_tests/okta_one/ui_tests/pages/chat_page.py": CHAT_PAGE}[key]))
    sources = {}
    code, _ = failure_analysis._code(code_files, ["test_send", "test_other"], [], sources)
    helpers, _ = failure_analysis._helpers(code_files, code, [], sources)
    labels = [label for label, _ in helpers]
    # The parent conftest's overridden logged_in_page is never sent.
    assert "bot_tests/okta_one/conftest.py::logged_in_page" not in labels
    assert labels.count("bot_tests/okta_one/ui_tests/conftest.py::logged_in_page") == 1


def test_files_not_uploaded_are_gaps_even_when_the_helper_budget_is_spent(uploaded, monkeypatch):
    monkeypatch.setattr(failure_analysis, "MAX_HELPERS", 1)
    # The unuploaded frame is the outermost here, reached after the budget is spent.
    texts = ("bot_tests/okta_one/self_healing/smart_locator.py:88: in find\n"
             "bot_tests/okta_one/ui_tests/pages/chat_page.py:12: in send\n",)
    helpers, gaps = run_helpers(uploaded[0], texts)
    assert len(helpers) == 1
    assert "Test code: not uploaded for smart_locator.py::find" in gaps


def test_fixtures_are_found_when_the_tests_excerpt_is_cut_off(uploaded, monkeypatch):
    # The excerpt sent ends mid-string, so it doesn't parse; the whole source does.
    monkeypatch.setattr(failure_analysis, "MAX_CHARS_PER_FUNCTION", 50)
    helpers, _ = run_helpers(uploaded[0], texts=(f"{TEST_PATH}::test_send FAILED",))
    assert [label.rsplit("::", 1)[1] for label, _ in helpers] == ["logged_in_page", "chat_text"]


def test_function_source_picks_the_function_containing_the_line():
    assert "old" in failure_analysis._function_source(CHAT_PAGE, "send")  # no line: the first, as before
    assert "click" in failure_analysis._function_source(CHAT_PAGE, "send", line=12)


def test_helpers_are_sent_with_the_tests_code(uploaded, monkeypatch):
    code_files, _ = uploaded
    monkeypatch.setattr(s3_reports, "run_files", lambda folder: code_files)
    logs, code, gaps = failure_analysis._run_inputs([RUN.rstrip("/").rsplit("/", 1)[0] + "/report.html"],
                                                    ["test_send"], [TRACEBACK])
    assert [label for label, _ in code] == [
        f"{TEST_PATH}::test_send",
        "bot_tests/okta_one/ui_tests/pages/chat_page.py::send",
        "bot_tests/okta_one/ui_tests/conftest.py::logged_in_page",
        f"{TEST_PATH}::chat_text",
    ]
    assert "Test code: not uploaded for smart_locator.py::find" in gaps

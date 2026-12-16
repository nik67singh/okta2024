"""Conftest for the Okta One security suite.

report_ctx and pytest_runtest_makereport come from the root conftest.py
(bot_tests/okta_one/conftest.py), which now wires the shared reporting hooks and
card renderer in bot_tests/okta_one/_reporting.py — probe severity/category/verdict
are recorded as extra report_ctx() fields and rendered as additional pills on the
same card layout every other Okta One suite uses. Deliberately NOT re-imported
here: pytest treats each conftest.py as its own plugin, so importing the same hook
function into this module's namespace would register a second, independent
hookimpl and double-record every test in this suite.

Reuses the session-scoped ``client`` fixture from ``bot_tests/okta_one/conftest.py``
(auto-inherited; skips the suite when ``OKTA_ONE_SESSION`` is unset).
"""

from __future__ import annotations

from bot_tests.okta_one._reporting import write_report


def pytest_sessionfinish(session, exitstatus):
    write_report("security", title="Okta One — Security / Jailbreak Report")

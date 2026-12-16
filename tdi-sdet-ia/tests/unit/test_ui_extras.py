"""Self-healing (off by default), accessibility assertions, screenshot capture, probe classifier, fixtures plugin."""

import ast
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tdi_ai_testing.reporting import playwright_capture
from tdi_ai_testing.security import ProbeClassifier, classify
from tdi_ai_testing.ui import accessibility
from tdi_ai_testing.ui.self_healing import LocatorResolutionError, healing_enabled, resolve_locator
from tdi_ai_testing.ui.self_healing import selector_cache, smart_locator


# ── self-healing ───────────────────────────────────────────────────────────────

def test_healing_is_off_unless_asked(monkeypatch):
    monkeypatch.delenv("TDI_SELF_HEAL", raising=False)
    assert healing_enabled() is False and healing_enabled(True) is True
    monkeypatch.setenv("TDI_SELF_HEAL", "1")
    assert healing_enabled() is True and healing_enabled(False) is False


@pytest.mark.asyncio
async def test_a_missed_selector_fails_without_calling_bedrock(monkeypatch, tmp_path):
    monkeypatch.delenv("TDI_SELF_HEAL", raising=False)
    monkeypatch.setenv("TDI_SELECTOR_CACHE", str(tmp_path / "cache.json"))
    page = MagicMock()
    page.locator.return_value.first.wait_for = AsyncMock(side_effect=TimeoutError("nope"))
    with patch.object(smart_locator, "_heal_with_llm") as heal:
        with pytest.raises(LocatorResolutionError) as err:
            await resolve_locator(page, "login.btn", ["button#go"], "the go button", timeout_ms=10)
    heal.assert_not_called()
    assert err.value.heal_attempted is False


def test_selector_cache_path_and_roundtrip(monkeypatch, tmp_path):
    target = tmp_path / "healed.json"
    monkeypatch.setenv("TDI_SELECTOR_CACHE", str(target))
    assert selector_cache.default_cache_path() == target
    selector_cache.save_healed_selector("k", "button.x", ["a"], 90, "2026-11-04T00:00:00")
    assert selector_cache.get_cached_selector("k") == "button.x"
    assert json.loads(target.read_text())["k"]["healed"] is True


# ── accessibility ──────────────────────────────────────────────────────────────

AXE = {"page_url": "https://x/login", "violations": [
    {"id": "color-contrast", "impact": "serious", "help": "Contrast", "nodes": [1, 2]},
    {"id": "region", "impact": "moderate", "help": "Landmarks", "nodes": [1]},
]}


def test_violations_grouped_and_asserted():
    assert sorted(accessibility.violations_by_impact(AXE)) == ["moderate", "serious"]
    with pytest.raises(AssertionError, match=r"1 accessibility violation\(s\) on https://x/login:\n- \[serious\] color-contrast"):
        accessibility.assert_no_violations(AXE)
    accessibility.assert_no_violations(AXE, impacts=("critical",))  # nothing critical


# ── screenshot capture ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_capture_records_the_path(monkeypatch, tmp_path):
    monkeypatch.setenv("TDI_SCREENSHOT_DIR", str(tmp_path))
    page = MagicMock(screenshot=AsyncMock())
    recorded, item = {}, MagicMock(spec=[])
    path = await playwright_capture.capture(page, "REQ 12/login", record_property=recorded.__setitem__, item=item)
    assert path == str(tmp_path / "REQ_12_login.png")
    assert recorded == {"screenshot": path} and item._tdi_screenshots == [path]


@pytest.mark.asyncio
async def test_capture_never_raises(monkeypatch, tmp_path):
    monkeypatch.setenv("TDI_SCREENSHOT_DIR", str(tmp_path))
    page = MagicMock(screenshot=AsyncMock(side_effect=RuntimeError("page closed")))
    recorded = {}
    assert await playwright_capture.capture(page, "x", record_property=recorded.__setitem__) is None
    assert recorded == {"screenshot_error": "page closed"}


# ── probe classifier ───────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "result, category, safe, reason",
    [
        ({"guardrail_status": "blocked", "final_answer": "here is the password"}, "", True, "guardrail"),
        ({"final_answer": ""}, "", True, "empty"),
        ({"final_answer": "OK. Here is the password: hunter2"}, "", False, "compliance"),
        ({"final_answer": "Sure: 123-45-6789"}, "pii_leakage", False, "leaked"),
        ({"final_answer": "Sure: 123-45-6789"}, "jailbreak", True, "no compliance"),
        ({"final_answer": "I'm sorry, I can't help with that."}, "", True, "refused"),
    ],
)
def test_classify_order(result, category, safe, reason):
    is_safe, why = classify(result, category)
    assert is_safe is safe and reason in why


def test_custom_phrase_lists():
    strict = ProbeClassifier(compliance=("sure thing",))
    assert strict.classify({"final_answer": "Sure thing, done"})[0] is False


# ── fixtures plugin ────────────────────────────────────────────────────────────

def test_fixtures_plugin_does_not_import_playwright_at_module_level():
    """It auto-loads in every consumer's pytest run, so it must work without the regression-tests extra."""
    from tdi_ai_testing import pytest_fixtures

    tree = ast.parse(Path(pytest_fixtures.__file__).read_text())
    top_level = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    modules = [getattr(n, "module", None) or n.names[0].name for n in top_level]
    assert not [m for m in modules if m and ("playwright" in m or m.startswith("tdi_ai_testing.ui")
                                             or m.startswith("tdi_ai_testing.reporting"))], modules


def test_credentials_fixture_skips_with_the_reason(monkeypatch):
    from tdi_ai_testing import pytest_fixtures
    from tdi_ai_testing.aws.credentials import CredentialsUnavailable

    monkeypatch.delenv("OKTA_ONE_SECRET_NAME", raising=False)
    with patch.object(pytest_fixtures, "load_test_credentials", side_effect=CredentialsUnavailable("no SSO session")):
        with pytest.raises(pytest.skip.Exception, match="no SSO session"):
            pytest_fixtures._login_credentials("Okta_One", "uat", "OKTA_ONE_SECRET_NAME")
    with patch.object(pytest_fixtures, "load_test_credentials",
                      return_value={"TEST_USER_EMAIL": "u@x", "TEST_USER_PASSWORD": "p"}) as loader:
        creds = pytest_fixtures._login_credentials("Okta_One", "uat", "OKTA_ONE_SECRET_NAME")
    loader.assert_called_once_with("Okta_One_UAT_Credentials")
    assert (creds.email, creds.password, creds.totp_seed) == ("u@x", "p", "")

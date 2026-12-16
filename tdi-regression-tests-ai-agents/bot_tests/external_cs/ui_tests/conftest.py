"""UI test configuration for external CS bot.

Provides profile-based fixtures that resolve credentials dynamically
from AWS Secrets Manager based on the --profile CLI option.

Supported profiles (auto-discovered from secrets with pattern {PREFIX}_TEST_USER_EMAIL):
  sa  — Super Admin
  ca  — Case Admin
  aa  — Application Admin
  all — Run all available profiles sequentially (one test per profile)

Usage:
    pytest bot_tests/external_cs/ui_tests/ --profile=sa -v -s
    pytest bot_tests/external_cs/ui_tests/ --profile=ca -v -s
    pytest bot_tests/external_cs/ui_tests/ --profile=aa -v -s
    pytest bot_tests/external_cs/ui_tests/ --profile=all -v -s
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass

import pytest
import pytest_asyncio

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

ALL_PROFILES = ["sa", "ca", "aa"]


def pytest_addoption(parser):
    parser.addoption(
        "--profile",
        action="store",
        default="sa",
        help="User profile to test with: sa, ca, aa, all (default: sa)",
    )


@dataclass
class UserProfile:
    """Credentials for a test user profile."""

    name: str
    email: str
    password: str
    totp_seed: str
    auth0_totp_seed: str | None

    @classmethod
    def from_env(cls, prefix: str) -> "UserProfile":
        """Load a profile from env vars using the given prefix (SA, CA, AA, etc.)."""
        prefix = prefix.upper()
        email = os.getenv(f"{prefix}_TEST_USER_EMAIL")
        if not email:
            raise ValueError(
                f"Profile '{prefix}' not found in secrets. "
                f"Expected env var: {prefix}_TEST_USER_EMAIL"
            )
        return cls(
            name=prefix.lower(),
            email=email,
            password=os.getenv(f"{prefix}_TEST_USER_PASSWORD", ""),
            totp_seed=os.getenv(f"{prefix}_TEST_USER_TOTP_SECRET_ID", ""),
            auth0_totp_seed=os.getenv(f"{prefix}_TEST_USER_TOTP_SECRET_EXP_MFA"),
        )

    @classmethod
    def discover_all(cls) -> list["UserProfile"]:
        """Discover all available profiles from env vars."""
        profiles = []
        for prefix in ALL_PROFILES:
            if os.getenv(f"{prefix.upper()}_TEST_USER_EMAIL"):
                profiles.append(cls.from_env(prefix))
        return profiles


def pytest_generate_tests(metafunc):
    """Parametrize tests when --profile=all is used."""
    if "user_profile" in metafunc.fixturenames:
        profile_opt = metafunc.config.getoption("--profile")
        if profile_opt == "all":
            SecretManagerHelper.load_secrets_to_env()
            profiles = UserProfile.discover_all()
            metafunc.parametrize(
                "user_profile",
                profiles,
                ids=[p.name for p in profiles],
                indirect=True,
            )


@pytest.fixture
def user_profile(request) -> UserProfile:
    """Load credentials for the selected profile from AWS Secrets Manager."""
    SecretManagerHelper.load_secrets_to_env()

    # If parametrized via --profile=all, use the param directly
    if hasattr(request, "param") and isinstance(request.param, UserProfile):
        profile = request.param
    else:
        profile_name = request.config.getoption("--profile")
        profile = UserProfile.from_env(profile_name)

    print(f"\n  [profile] Using profile: {profile.name} ({profile.email})", flush=True)
    return profile


@pytest.fixture(scope="session")
def community_domain() -> str:
    return os.getenv("COMMUNITY_DOMAIN", "clouditude.com")


@pytest.fixture(scope="session")
def support_login_url() -> str:
    return os.getenv("SUPPORT_LOGIN_URL", "")


@pytest.fixture(scope="session")
def okta_org_subdomain() -> str:
    return os.getenv("OKTA_ORG_SUBDOMAIN", "")


# ── Beacon UI cases: markers + persona-parametrized chat fixture ────────────
from pathlib import Path

_BEACON_SCREENSHOT_DIR = Path(__file__).resolve().parents[3] / "reports" / "screenshots" / "beacon_cases"

# Per-profile session cache: keyed by resolved profile name ('sa', 'ca', 'aa').
# The first test for a given profile performs a real SSO + MFA login and stores the
# Playwright storage_state here; subsequent tests for the same profile reuse it.
# Avoids Okta's TOTP rate-limit ("Too many attempts") on repeated logins per run.
# In-memory → resets each pytest run.
_AUTH_STATE_CACHE: dict[str, dict] = {}


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "llm_eval: uses an LLM judge (Bedrock); excluded from the fast PR gate"
    )
    config.addinivalue_line(
        "markers", "slow: long-running UI case (e.g. token-limit burst)"
    )


@pytest_asyncio.fixture
async def beacon_chat(request):
    """Return a ready ChatbotPage for a persona.

    Parametrize indirectly with one of:
      'guest'            → no login; navigates directly to the support URL
      'authenticated'    → Okta SSO + Auth0 MFA as the 'sa' profile
      'sa' | 'ca' | 'aa' → Okta SSO + Auth0 MFA as that specific profile

    All authenticated personas cache their Playwright storage_state by profile name
    so that the first test for each profile performs one real login and all subsequent
    tests reuse the session — avoiding Okta's TOTP rate-limit.

    Skips (not fails) if the widget never loads, so an environment/access gap is
    reported clearly rather than as a hard failure. Exposes `.persona` on the
    returned ChatbotPage.
    """
    from playwright.async_api import async_playwright
    from tdi_ai_testing.ui import OktaLoginPage
    from tdi_ai_testing.ui.okta_login import LoginCredentials
    from bot_tests.external_cs.ui_tests.pages.chatbot_page import ChatbotPage, HIDE_COOKIE_BANNER_JS

    persona = getattr(request, "param", "guest")
    # 'authenticated' is a backward-compat alias for 'sa'.
    profile_name = None if persona == "guest" else ("sa" if persona == "authenticated" else persona)

    SecretManagerHelper.load_secrets_to_env()
    community_domain = os.getenv("COMMUNITY_DOMAIN", "clouditude.com")
    support_url = f"https://support.{community_domain}/"

    headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=headless, slow_mo=int(os.getenv("PLAYWRIGHT_SLOW_MO", "0") or 0), args=["--start-maximized"])
        # HEADLESS pins a fixed viewport and device_scale_factor=1 so screenshot comparisons
        # are reproducible; HEADED keeps no_viewport so the page fills the real window and is
        # actually watchable.
        #
        # Why headless needs the pin: page.screenshot(clip=…) emits DEVICE pixels while
        # bounding_box() reports CSS pixels, so image size = CSS size x DPR. A Retina Mac
        # (DPR 2) wrote a 960x1340 baseline that CI's headless Linux (DPR 1) failed on every
        # run — "size changed: (960, 1340) → (480, 670)", exactly half, both personas.
        #
        # Why headed must NOT be pinned (measured 2026-08-26, Playwright 1.58.0):
        #   no_viewport + device_scale_factor=1   -> Playwright raises ('"deviceScaleFactor"
        #                                            not supported with null "viewport"')
        #   no_viewport + screenshot(scale="css") -> silently ignored, still 960x1340
        #   fixed 1920x1080 viewport headed       -> the WINDOW is only ~1200 CSS px wide, so
        #                                            the page renders 1920 wide and the right
        #                                            ~720px is off-screen. The widget is
        #                                            anchored right, so it lands in the
        #                                            invisible region: shifted and clipped,
        #                                            unusable for watching a run.
        #
        # This split is safe because baselines are mode-specific regardless: headed and
        # headless Chromium rasterise differently (a matched-size comparison across modes
        # still differed by ~6.9%). test_15_ui_layout therefore runs headless only.
        ctx_kwargs = (
            {"viewport": {"width": 1920, "height": 1080}, "device_scale_factor": 1}
            if headless
            else {"no_viewport": True}
        )
        # Reuse the cached session for this profile if one exists.
        if profile_name is not None and profile_name in _AUTH_STATE_CACHE:
            ctx_kwargs["storage_state"] = _AUTH_STATE_CACHE[profile_name]
        ctx = await browser.new_context(**ctx_kwargs)
        # Before the first page, so it covers every navigation in this context (SSO login,
        # 'Enable access' redirect, test_06's round-trip). See HIDE_COOKIE_BANNER_JS for why.
        await ctx.add_init_script(HIDE_COOKIE_BANNER_JS)
        page = await ctx.new_page()
        try:
            if profile_name is not None and profile_name not in _AUTH_STATE_CACHE:
                # First test for this profile this run → real SSO + MFA login, then cache.
                support_login_url = os.getenv("SUPPORT_LOGIN_URL", "")
                okta_org_subdomain = os.getenv("OKTA_ORG_SUBDOMAIN", "")
                if okta_org_subdomain:
                    entry_url = (
                        f"{support_login_url}?login_hint=https://{okta_org_subdomain}.{community_domain}"
                        f"&connection=Okta-Global-SSO"
                    )
                else:
                    entry_url = support_login_url
                profile = UserProfile.from_env(profile_name)
                creds = LoginCredentials(
                    email=profile.email,
                    password=profile.password,
                    totp_seed=profile.totp_seed,
                    auth0_totp_seed=profile.auth0_totp_seed,
                )
                await OktaLoginPage(page, community_domain).login(creds, entry_url)
                _AUTH_STATE_CACHE[profile_name] = await ctx.storage_state()
                print(f"  [beacon_chat] {profile_name} login OK — session cached", flush=True)
            else:
                # Guest, or profile with a cached session → navigate directly.
                await page.goto(support_url, wait_until="domcontentloaded", timeout=60_000)
                if profile_name is not None:
                    print(f"  [beacon_chat] reused cached {profile_name} session (no re-login)", flush=True)

            # Per-test screenshot subdir so ChatbotPage's step shots (01_before_click,
            # 02_chat_opened, 02b_after_checkbox, 03_tc_done, 05_message_sent, 06_bot_response)
            # are preserved per case instead of overwritten across the suite. The makereport
            # hook reads this path (stashed on the node) to embed the shots in the report.
            _safe = "".join(c if (c.isalnum() or c in "._-") else "_" for c in request.node.name)
            shot_dir = _BEACON_SCREENSHOT_DIR / _safe
            try:
                if shot_dir.exists():
                    for _old in shot_dir.glob("*.png"):
                        _old.unlink()
            except Exception:
                pass
            request.node._beacon_shot_dir = str(shot_dir)

            chatbot = ChatbotPage(page, shot_dir)
            chatbot.persona = persona

            # The Okta Support Center registration gate keeps the chat launcher hidden
            # (display:none — it has no layout box, so it is not merely covered) until its
            # Terms of Service are accepted. It must therefore be cleared BEFORE the
            # readiness check below, or wait_for_widget times out on a widget that is
            # present and would work: measured on UAT 2026-08-25, wait_for_widget returned
            # 'timeout' yet the flow then completed normally once accept_terms() had run
            # (send_message -> filled, 504-char reply).
            #
            # Handled by accept_registration_gate(), NOT accept_terms(): accept_terms targets
            # the in-widget T&C and reported 'accepted' here while the gate was still up — a
            # false positive. The gate is a Salesforce Lightning form whose checkbox input is
            # hidden by SLDS CSS, so it needs its own click targets (see that method).
            #
            # Guest never authenticates, so it never meets this gate. Opt-in via
            # EXTERNAL_CS_ACCEPT_TERMS=1 (set by CI and the ArgoCD gate) because accepting
            # is a legal action a local run should not take silently — without it the run
            # fails at wait_for_widget and the log below names the cause.
            if profile_name is not None:
                if os.getenv("EXTERNAL_CS_ACCEPT_TERMS") == "1":
                    gate = await chatbot.accept_registration_gate()
                    print(f"  [beacon_chat] pre-widget registration gate → {gate}", flush=True)
                else:
                    print("  [beacon_chat] EXTERNAL_CS_ACCEPT_TERMS is not set — the Support "
                          "Center registration gate (if up) will keep the widget hidden",
                          flush=True)

            status = await chatbot.wait_for_widget()
            if status != "ready":
                msg = f"[{persona}] chat widget did not load at {page.url} (status={status})"
                # Skip is right for local/exploratory runs: an environment or access gap
                # reads clearly instead of looking like a product bug.
                #
                # It is WRONG anywhere an exit code gates something. pytest exits 0 on skip,
                # so a total widget outage reports SUCCESS — observed 2026-08-25, a run
                # summarised "1 passed, 3 skipped" and exited 0 while three quarters of the
                # tests never executed. The ArgoCD promotion gate judges the UI stage on that
                # exit code, so it would green-light a deploy having tested nothing.
                #
                # CI and the gate set BEACON_STRICT_WIDGET=1 to turn this into a failure.
                if os.getenv("BEACON_STRICT_WIDGET") == "1":
                    pytest.fail(f"{msg} — failing, not skipping (BEACON_STRICT_WIDGET=1)")
                pytest.skip(msg)
            yield chatbot
        finally:
            # DO NOT re-cache storage_state here. Tried 2026-08-25 to avoid every
            # authenticated test replaying the 'Enable access' navigation (the state cached
            # at login predates the consent, which is granted inside send_message). Measured
            # result: the state captured after the consent's OAuth handshake breaks widget
            # initialisation in every later context — "Widget status: timeout", so 3 of 4
            # tests skipped while the run still reported green. Reverted; the repeated
            # navigation is the cheaper problem.
            await browser.close()


# ── Enhanced ChatbotE2EReport for the Beacon UI cases ───────────────────────
# Auto-collects ONE result per test in test_beacon_ui_cases.py into a rich HTML
# report (reports/beacon_ui_cases_report.html) via ChatbotE2EReport — so the suite
# gets the same enhanced report as the login-chat E2E without each case building it
# by hand. Scoped by nodeid: test_external_cs_login_chat.py (which writes its own
# report) is untouched. Best-effort — a parsing/write error must never fail a test.
import re as _re

from tdi_ai_testing.utils.ui_test_report import (
    ChatbotE2EReport as _E2EReport,
    ChatbotTestResult as _E2EResult,
    ChatbotTestStep as _E2EStep,
)

_BEACON_NODE = "test_beacon_ui_cases"
_BEACON_REPORT = _E2EReport(
    output_dir=str(Path(__file__).resolve().parents[3] / "reports"),
    bot_name="External CS — Beacon UI Cases",
)
_beacon_recorded: set[str] = set()

# Per-step screenshots ChatbotPage captures during a case (filename → report label),
# in flow order — same shots the login_chat E2E report embeds. Only those that exist
# for a given test are attached (a case that stops early won't have the later ones).
_BEACON_STEP_SHOTS = [
    ("01_before_click", "Widget loaded"),
    ("02_chat_opened", "Chat opened"),
    ("02b_after_checkbox", "T&C checkbox"),
    ("03_tc_done", "T&C accepted"),
    ("05_message_sent", "Message sent"),
    ("06_bot_response", "Bot response"),
]


def _beacon_persona(item) -> str:
    params = getattr(getattr(item, "callspec", None), "params", {}) or {}
    val = params.get("beacon_chat")
    if isinstance(val, str):
        return val
    m = _re.search(r"\[(.+?)\]$", item.nodeid)  # e.g. …[guest] / …[english-authenticated]
    return m.group(1) if m else ""


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Record one ChatbotTestResult per beacon test (pass/fail/skip/xfail/xpass)."""
    outcome = yield
    if _BEACON_NODE not in item.nodeid:
        return
    report = outcome.get_result()
    # One row per test: the 'call' phase, plus setup-phase outcomes that never reach 'call' —
    # skips (@pytest.mark.skip) AND failures (a fixture that fails or errors).
    #
    # Recording setup FAILURES is not hypothetical hygiene: BEACON_STRICT_WIDGET=1 turns an
    # unavailable widget into a setup failure, so without this every selected test could fail
    # while _BEACON_REPORT stayed empty. pytest_sessionfinish only writes when _results is
    # non-empty, so no enhanced report would be produced for exactly the run that most needs
    # one — and the Slack failure notification would link to a report that never existed.
    #
    # Guard against double-recording across phases via _beacon_recorded.
    is_setup_outcome = report.when == "setup" and (report.skipped or report.failed)
    if (report.when != "call" and not is_setup_outcome) or item.nodeid in _beacon_recorded:
        return
    _beacon_recorded.add(item.nodeid)

    try:
        stdout = report.capstdout or ""
        questions = _re.findall(r"Typing:\s*'(.*?)'", stdout)  # printed by ChatbotPage
        question = questions[-1] if questions else ""
        replies = _re.findall(r"\breply:\s*(.+)", stdout)
        bot_response = replies[-1].strip() if replies else ""

        wasxfail = getattr(report, "wasxfail", None)
        if report.failed:
            gran, passed, err = "FAIL", False, (report.longreprtext or "")[:2000]
        elif report.skipped and wasxfail is not None:
            gran, passed, err = "XFAIL", True, f"XFAIL (expected failure): {wasxfail}"
        elif report.skipped:
            reason = report.longrepr[2] if isinstance(report.longrepr, tuple) and len(report.longrepr) == 3 else ""
            gran, passed, err = "SKIP", True, f"SKIPPED: {reason}"
        elif wasxfail is not None:
            gran, passed, err = "XPASS", True, f"XPASS (passed despite xfail): {wasxfail}"
        else:
            gran, passed, err = "PASS", True, ""

        case = item.originalname or item.name
        persona = _beacon_persona(item)

        # Attach the per-step screenshots ChatbotPage captured for THIS test (from the
        # per-test subdir the beacon_chat fixture set), mirroring the login_chat E2E report.
        steps = []
        shot_dir = getattr(item, "_beacon_shot_dir", None)
        if shot_dir:
            for fname, label in _BEACON_STEP_SHOTS:
                sp = Path(shot_dir) / f"{fname}.png"
                if sp.exists():
                    steps.append(_E2EStep(name=label, status="pass", screenshot_path=str(sp)))
        # Final step carries the granular outcome (PASS/FAIL/SKIP/XFAIL/XPASS).
        final_status = "pass" if gran in ("PASS", "XPASS") else "fail" if gran == "FAIL" else "skip"
        steps.append(_E2EStep(name=f"Outcome — {gran}", status=final_status, detail=persona))

        _BEACON_REPORT.add_result(_E2EResult(
            profile=f"{case} [{persona}]" if persona else case,
            email=gran,  # rendered as the sub-label; carries the granular status
            environment=os.getenv("TEST_ENV", ""),
            question=question,
            bot_response=bot_response,
            passed=passed,
            total_duration_s=getattr(report, "duration", 0.0),
            error=err,
            steps=steps,
        ))
    except Exception as exc:  # never let reporting break a test run
        print(f"  [beacon-report] skipped recording {item.nodeid}: {exc}", flush=True)


def pytest_sessionfinish(session, exitstatus):
    """Write the enhanced beacon report once, if any beacon cases ran."""
    if _BEACON_REPORT._results:
        try:
            path = _BEACON_REPORT.write("beacon_ui_cases_report.html")
            print(f"\n[beacon-report] enhanced report → {path}", flush=True)
        except Exception as exc:
            print(f"[beacon-report] could not write report: {exc}", flush=True)

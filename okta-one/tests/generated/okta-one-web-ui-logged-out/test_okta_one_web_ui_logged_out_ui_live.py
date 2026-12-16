"""Logged-out UI tests for the Okta One chat web app (frontend/): REQ-01 to REQ-11.

Expected values are "characterization: current behaviour": they were read from the
frontend source and confirmed by the user (see intake.json). A mismatch on a string
may be version drift, since uat can run an older release than main.
"""
import asyncio
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, urljoin, urlparse

import pytest
from playwright.async_api import expect

pytestmark = pytest.mark.asyncio(loop_scope="session")

REDIRECT_STATUSES = (301, 302, 303, 307, 308)
SESSION_COOKIE = "okta1_session"

MSG_MISSING_PARAMS = "Oops! Something went wrong during login. Please try starting over."
MSG_SERVER_ERROR = "We're having a little trouble on our end. Mind giving it another shot?"
MSG_FALLBACK = "We hit an unexpected snag. Please try again or contact support if it keeps happening."
ALL_LOGIN_ERRORS = (MSG_MISSING_PARAMS, MSG_SERVER_ERROR, MSG_FALLBACK)


async def _assert_login_error(page, app_url, error, message):
    await page.goto(f"{app_url}/login?error={error}")
    await expect(page.get_by_text(message, exact=True)).to_be_visible()


async def test_req01_login_page_content(page, app_url):
    await page.goto(f"{app_url}/login")
    await expect(page).to_have_title("Okta One")
    await expect(page.get_by_role("img", name="Okta One", exact=True)).to_be_visible()
    await expect(
        page.get_by_text("Your digital co-workers, all in one place", exact=True)
    ).to_be_visible()
    await expect(page.get_by_role("button", name="Continue with Okta")).to_be_visible()


async def test_req02_login_error_missing_params(page, app_url):
    await _assert_login_error(page, app_url, "missing_params", MSG_MISSING_PARAMS)


async def test_req03_login_error_server_error(page, app_url):
    await _assert_login_error(page, app_url, "server_error", MSG_SERVER_ERROR)


async def test_req04_login_error_unknown_value_shows_fallback(page, app_url):
    await _assert_login_error(page, app_url, "something_else", MSG_FALLBACK)


async def test_req05_login_without_error_shows_no_error_message(page, app_url):
    await page.goto(f"{app_url}/login")
    # Wait for the page to be rendered before checking that something is absent.
    await expect(page.get_by_role("button", name="Continue with Okta")).to_be_visible()
    for message in ALL_LOGIN_ERRORS:
        await expect(page.get_by_text(message, exact=True)).to_have_count(0)


PROTECTED_PATHS = [
    pytest.param("/", id="REQ-06-home"),
    pytest.param("/connectors", id="REQ-06-connectors"),
    pytest.param("/tickets", id="REQ-06-tickets"),
    pytest.param("/thread/abc", id="REQ-06-thread"),
    pytest.param("/slack/connected", id="REQ-06-slack-connected"),
    pytest.param("/does-not-exist", id="REQ-06-unknown-path"),
]


@pytest.mark.parametrize("path", PROTECTED_PATHS)
async def test_req06_protected_route_redirects_to_login(page, app_url, path):
    await page.goto(f"{app_url}{path}")
    final = urlparse(page.url)
    assert final.path == "/login", f"{path} ended on {final.path}, expected /login"
    assert parse_qs(final.query).get("next") == [path], (
        f"{path} ended on query '{final.query}', expected next={path}"
    )


async def test_req07_continue_with_okta_redirects_to_another_host(page, app_url):
    seen = {}
    done = asyncio.Event()

    async def capture_login_redirect(route):
        # Ask the server ourselves without following the redirect, then abort the
        # browser's request so it never navigates to the identity provider.
        response = await route.fetch(max_redirects=0)
        seen["status"] = response.status
        seen["location"] = response.headers.get("location", "")
        done.set()
        await route.abort()

    await page.route(lambda url: urlparse(url).path == "/api/auth/login", capture_login_redirect)
    await page.goto(f"{app_url}/login")
    await page.get_by_role("button", name="Continue with Okta").click()
    try:
        await asyncio.wait_for(done.wait(), timeout=30)
    except asyncio.TimeoutError:
        pytest.fail("No request to /api/auth/login after clicking 'Continue with Okta'")

    target = urlparse(urljoin(app_url, seen["location"]))
    app_host = urlparse(app_url).netloc
    assert seen["status"] in REDIRECT_STATUSES, f"/api/auth/login answered {seen['status']}"
    assert target.netloc != app_host, (
        f"/api/auth/login redirected to {target.netloc}{target.path}, "
        f"expected a host other than {app_host}"
    )


def _cookie_is_expired(morsel) -> bool:
    max_age = morsel["max-age"]
    if max_age != "" and int(max_age) <= 0:
        return True
    if morsel["expires"]:
        return parsedate_to_datetime(morsel["expires"]) < datetime.now(timezone.utc)
    return False


async def test_req08_logout_redirects_to_login_and_expires_cookie(page, app_url):
    response = await page.context.request.get(f"{app_url}/api/auth/logout", max_redirects=0)
    assert response.status in (302, 307), f"logout answered {response.status}"
    assert urlparse(response.headers["location"]).path == "/login"

    set_cookies = [h["value"] for h in response.headers_array if h["name"].lower() == "set-cookie"]
    session_cookies = [c for c in set_cookies if c.startswith(f"{SESSION_COOKIE}=")]
    assert session_cookies, f"no Set-Cookie for {SESSION_COOKIE}"
    jar = SimpleCookie()
    jar.load(session_cookies[0])
    morsel = jar[SESSION_COOKIE]
    assert morsel.value == "", f"{SESSION_COOKIE} was not cleared"
    assert _cookie_is_expired(morsel), f"{SESSION_COOKIE} is cleared but not expired"


async def test_req09_callback_without_params_redirects_to_login_error(page, app_url):
    response = await page.context.request.get(f"{app_url}/api/auth/callback", max_redirects=0)
    assert response.status in (302, 307), f"callback answered {response.status}"
    location = urlparse(response.headers["location"])
    assert location.path == "/login"
    assert parse_qs(location.query).get("error") == ["missing_params"]


async def test_req10_callback_with_okta_error_returns_json(page, app_url):
    response = await page.context.request.get(
        f"{app_url}/api/auth/callback?error=login_required", max_redirects=0
    )
    assert response.status == 200
    assert await response.json() == {"ok": False, "error": "login_required"}


@pytest.mark.parametrize(
    "path",
    [
        pytest.param("/favicon.svg", id="REQ-11-favicon"),
        pytest.param("/okta-one-text-logo.svg", id="REQ-11-text-logo"),
    ],
)
async def test_req11_public_assets_are_served_without_login(page, app_url, path):
    response = await page.goto(f"{app_url}{path}")
    assert urlparse(page.url).path == path, f"{path} redirected to {urlparse(page.url).path}"
    assert response.status == 200, f"{path} answered {response.status}"

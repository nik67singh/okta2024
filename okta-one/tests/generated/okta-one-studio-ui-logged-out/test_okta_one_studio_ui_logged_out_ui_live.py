"""Logged-out UI tests for Okta One Studio (Studio/apps/web): REQ-01 to REQ-09.

Expected values are "characterization: current behaviour": they were read from the
Studio source and confirmed by the user (see intake.json). A mismatch on a string
may be version drift, since uat can run an older release than main.
"""
import asyncio
import json
from urllib.parse import parse_qs, quote, urlparse

import pytest
from playwright.async_api import expect

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_req01_signin_page_title(page, app_url):
    await page.goto(f"{app_url}/signin")
    await expect(page).to_have_title("Okta One Studio - Sign In")


async def test_req02_signin_page_content(page, app_url):
    await page.goto(f"{app_url}/signin")
    await expect(page.get_by_role("img", name="Okta One Studio", exact=True)).to_be_visible()
    await expect(
        page.get_by_text("Your digital co-workers, all in one place", exact=True)
    ).to_be_visible()
    await expect(page.get_by_role("button", name="Continue with Okta")).to_be_visible()


APP_PATHS = [
    pytest.param("/", id="REQ-03-home"),
    pytest.param("/digital-coworkers", id="REQ-03-digital-coworkers"),
    pytest.param("/coworker-skills", id="REQ-03-coworker-skills"),
    pytest.param("/tools", id="REQ-03-tools"),
    pytest.param("/udp-rag", id="REQ-03-udp-rag"),
    pytest.param("/datasets", id="REQ-03-datasets"),
    pytest.param("/play", id="REQ-03-play"),
    pytest.param("/observability", id="REQ-03-observability"),
    pytest.param("/admin", id="REQ-03-admin"),
    pytest.param("/thread/abc", id="REQ-03-thread"),
]


async def _assert_redirected_to_signin(page, app_url, requested, expected_return_to):
    await page.goto(f"{app_url}{requested}")
    final = urlparse(page.url)
    assert final.path == "/signin", f"{requested} ended on {final.path}, expected /signin"
    assert parse_qs(final.query).get("returnTo") == [expected_return_to], (
        f"{requested} ended on query '{final.query}', expected returnTo={expected_return_to}"
    )


@pytest.mark.parametrize("path", APP_PATHS)
async def test_req03_app_route_redirects_to_signin(page, app_url, path):
    await _assert_redirected_to_signin(page, app_url, path, path)


async def test_req04_redirect_keeps_query_string(page, app_url):
    path = "/udp-rag?dataSourceOwnership=mine"
    await _assert_redirected_to_signin(page, app_url, path, path)


async def test_req05_unknown_path_redirects_to_signin(page, app_url):
    await _assert_redirected_to_signin(page, app_url, "/does-not-exist", "/does-not-exist")


async def test_req06_signin_asset_is_served_without_login(page, app_url):
    path = "/images/signin/okta-one-login.svg"
    response = await page.goto(f"{app_url}{path}")
    assert urlparse(page.url).path == path, f"{path} redirected to {urlparse(page.url).path}"
    assert response.status == 200, f"{path} answered {response.status}"


def _callback_url_from_post(post_data: str) -> str:
    """next-auth posts the sign-in request form-encoded; accept JSON too."""
    if post_data.lstrip().startswith("{"):
        return json.loads(post_data).get("callbackUrl", "")
    return parse_qs(post_data).get("callbackUrl", [""])[0]


async def _click_continue_and_get_callback_url(page, app_url, return_to):
    """Open /signin?returnTo=..., click the button and return the callbackUrl it sends.

    The sign-in request is captured and aborted, so no Okta login is started.
    """
    captured = {}
    done = asyncio.Event()

    async def capture_signin_post(route):
        captured["body"] = route.request.post_data or ""
        done.set()
        await route.abort()

    await page.route(lambda url: urlparse(url).path == "/api/auth/signin/okta", capture_signin_post)
    await page.goto(f"{app_url}/signin?returnTo={quote(return_to, safe='')}")
    await page.get_by_role("button", name="Continue with Okta").click()
    try:
        await asyncio.wait_for(done.wait(), timeout=30)
    except asyncio.TimeoutError:
        pytest.fail("No sign-in request to /api/auth/signin/okta after clicking 'Continue with Okta'")
    return _callback_url_from_post(captured["body"])


@pytest.mark.parametrize(
    "unsafe_return_to",
    [
        pytest.param("//evil.com", id="REQ-07-protocol-relative"),
        pytest.param("https://evil.com", id="REQ-07-absolute-url"),
    ],
)
async def test_req07_unsafe_return_to_falls_back_to_root(page, app_url, unsafe_return_to):
    callback_url = await _click_continue_and_get_callback_url(page, app_url, unsafe_return_to)
    assert "evil.com" not in callback_url, f"callbackUrl still holds the unsafe value: {callback_url}"
    return_to = parse_qs(urlparse(callback_url).query).get("return_to")
    assert return_to == ["/"], f"callbackUrl was {callback_url}, expected return_to=/"


async def test_req08_safe_return_to_is_kept(page, app_url):
    callback_url = await _click_continue_and_get_callback_url(page, app_url, "/tools")
    return_to = parse_qs(urlparse(callback_url).query).get("return_to")
    assert return_to == ["/tools"], f"callbackUrl was {callback_url}, expected return_to=/tools"


async def test_req09_continue_with_okta_navigates_to_another_host(page, app_url):
    app_host = urlparse(app_url).netloc
    navigations = []
    done = asyncio.Event()

    async def block_other_host_navigation(route):
        request = route.request
        if request.is_navigation_request() and request.frame == page.main_frame:
            navigations.append(urlparse(request.url).netloc)
            done.set()
            await route.abort()
        else:
            await route.continue_()

    # Only requests to other hosts reach this handler: the sign-in POST to Studio goes through.
    await page.route(lambda url: urlparse(url).netloc != app_host, block_other_host_navigation)
    await page.goto(f"{app_url}/signin")
    await page.get_by_role("button", name="Continue with Okta").click()
    try:
        await asyncio.wait_for(done.wait(), timeout=30)
    except asyncio.TimeoutError:
        pytest.fail(f"The browser did not navigate away from {app_host} after clicking 'Continue with Okta'")
    assert navigations[0] != app_host

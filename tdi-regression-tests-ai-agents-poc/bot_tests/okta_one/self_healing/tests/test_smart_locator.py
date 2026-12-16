"""Unit tests for the self-healing locator resolution."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from bot_tests.okta_one.self_healing import LocatorResolutionError, resolve_locator, resolve_selector_string
from bot_tests.okta_one.self_healing.selector_cache import get_cached_selector, save_healed_selector


def _bedrock_response(selector, confidence=90, reasoning="matched"):
    body = MagicMock()
    body.read.return_value = json.dumps(
        {"content": [{"text": json.dumps({"selector": selector, "confidence": confidence, "reasoning": reasoning})}]}
    ).encode()
    return {"body": body}


@pytest.mark.asyncio
async def test_resolve_locator_uses_first_matching_candidate(page):
    await page.set_content('<button id="save">Save</button>')

    loc = await resolve_locator(
        page,
        key="test.save_button",
        candidates=["#nonexistent", "button#save"],
        description="the save button",
        timeout_ms=500,
    )
    assert await loc.inner_text() == "Save"


@pytest.mark.asyncio
async def test_resolve_locator_heals_when_all_candidates_fail(page, tmp_path):
    await page.set_content('<button data-new="save-btn">Save Now</button>')
    cache_path = tmp_path / "selector_cache.json"

    with patch("bot_tests.okta_one.self_healing.smart_locator.boto3") as mock_boto3:
        mock_boto3.client.return_value.invoke_model.return_value = _bedrock_response("[data-new='save-btn']")

        healed = []
        loc = await resolve_locator(
            page,
            key="test.save_button",
            candidates=["#does-not-exist"],
            description="the save button",
            healed_selectors=healed,
            timeout_ms=200,
            cache_path=cache_path,
        )

    assert await loc.inner_text() == "Save Now"
    assert healed == [{"key": "test.save_button", "selector": "[data-new='save-btn']", "confidence": 90}]
    assert get_cached_selector("test.save_button", cache_path) == "[data-new='save-btn']"


@pytest.mark.asyncio
async def test_resolve_locator_rejects_ambiguous_llm_suggestion(page, tmp_path):
    await page.set_content('<button class="x">A</button><button class="x">B</button>')
    cache_path = tmp_path / "selector_cache.json"

    with patch("bot_tests.okta_one.self_healing.smart_locator.boto3") as mock_boto3:
        # Suggests a selector that matches TWO elements — must be rejected.
        mock_boto3.client.return_value.invoke_model.return_value = _bedrock_response("button.x")

        with pytest.raises(LocatorResolutionError):
            await resolve_locator(
                page,
                key="test.ambiguous",
                candidates=["#does-not-exist"],
                description="a button",
                timeout_ms=200,
                cache_path=cache_path,
            )

    assert get_cached_selector("test.ambiguous", cache_path) is None


@pytest.mark.asyncio
async def test_resolve_locator_raises_when_bedrock_unavailable(page, tmp_path):
    await page.set_content('<div>nothing relevant</div>')
    cache_path = tmp_path / "selector_cache.json"

    with patch("bot_tests.okta_one.self_healing.smart_locator.boto3") as mock_boto3:
        mock_boto3.client.side_effect = Exception("no AWS credentials")

        with pytest.raises(LocatorResolutionError):
            await resolve_locator(
                page,
                key="test.missing",
                candidates=["#does-not-exist"],
                description="a missing element",
                timeout_ms=200,
                cache_path=cache_path,
            )


@pytest.mark.asyncio
async def test_resolve_locator_uses_cached_selector_without_calling_bedrock(page, tmp_path):
    await page.set_content('<button data-new="save-btn">Save Now</button>')
    cache_path = tmp_path / "selector_cache.json"
    save_healed_selector(
        key="test.save_button",
        selector="[data-new='save-btn']",
        original_candidates=["#does-not-exist"],
        confidence=90,
        healed_at="2026-01-01T00:00:00",
        cache_path=cache_path,
    )

    with patch("bot_tests.okta_one.self_healing.smart_locator.boto3") as mock_boto3:
        loc = await resolve_locator(
            page,
            key="test.save_button",
            candidates=["#does-not-exist"],
            description="the save button",
            timeout_ms=200,
            cache_path=cache_path,
        )
        mock_boto3.client.assert_not_called()

    assert await loc.inner_text() == "Save Now"


@pytest.mark.asyncio
async def test_resolve_locator_with_heal_false_skips_bedrock_call(page, tmp_path):
    await page.set_content('<div>no approve button on this turn</div>')
    cache_path = tmp_path / "selector_cache.json"

    with patch("bot_tests.okta_one.self_healing.smart_locator.boto3") as mock_boto3:
        with pytest.raises(LocatorResolutionError):
            await resolve_locator(
                page,
                key="test.approve_button",
                candidates=["button:has-text('Approve')"],
                description="an optional approve button",
                timeout_ms=200,
                cache_path=cache_path,
                heal=False,
            )
        mock_boto3.client.assert_not_called()


@pytest.mark.asyncio
async def test_resolve_selector_string_accepts_presence_not_visibility(page, tmp_path):
    # Element exists in the DOM but has zero content yet — still a valid match
    # for scraping use cases (e.g. no bot reply has streamed in yet).
    await page.set_content('<p class="msg"></p>')
    cache_path = tmp_path / "selector_cache.json"

    selector = await resolve_selector_string(
        page,
        key="test.messages",
        candidates=["p.msg"],
        description="chat message paragraphs",
        cache_path=cache_path,
    )
    assert selector == "p.msg"

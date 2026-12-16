"""Unit tests for the self-healing locator resolution.

Parameterized over BOTH copies of the module — this suite's and okta_one's — because
they are deliberately independent files with identical public surfaces. A regression
introduced in one is exactly the failure mode this file exists to catch: before it, the
only self_healing tests in the repo imported ``bot_tests.okta_one`` directly, so the
Studio copy that the Studio runtime actually uses was untested.

Each case runs twice, once per module, and the Bedrock patch target is derived from the
module under test so the right ``boto3`` is mocked.

Run with:
    pytest bot_tests/okta_one_studio/self_healing/tests/ -v
"""

from __future__ import annotations

import importlib
import json
from unittest.mock import MagicMock, patch

import pytest

# The two independent implementations. Keep okta_one in the list: these tests are the
# only coverage either copy has, and dropping it would leave nine okta_one modules
# unguarded. If self_healing is ever promoted into tdi-ai-testing, collapse this to the
# single package path and delete both local copies.
_MODULES = [
    "bot_tests.okta_one_studio.self_healing",
    "bot_tests.okta_one.self_healing",
]


@pytest.fixture(params=_MODULES, ids=["studio", "okta_one"])
def healing(request):
    """The module under test, plus the names each case needs from it.

    Returned as a namespace rather than bare imports so the Bedrock patch target
    tracks whichever copy is being exercised — patching the wrong module's boto3
    would let a real client through and make the test hit AWS.
    """
    pkg = importlib.import_module(request.param)
    cache = importlib.import_module(f"{request.param}.selector_cache")
    return _Healing(
        module=request.param,
        resolve_locator=pkg.resolve_locator,
        resolve_selector_string=pkg.resolve_selector_string,
        LocatorResolutionError=pkg.LocatorResolutionError,
        get_cached_selector=cache.get_cached_selector,
        boto3_target=f"{request.param}.smart_locator.boto3",
    )


class _Healing:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _bedrock_response(selector: str | None, confidence: int = 90) -> dict:
    """Shape a Bedrock invoke_model response the way smart_locator parses it."""
    body = json.dumps(
        {
            "content": [
                {
                    "text": json.dumps(
                        {"selector": selector, "confidence": confidence, "reasoning": "test"}
                    )
                }
            ]
        }
    )
    stream = MagicMock()
    stream.read.return_value = body.encode()
    return {"body": stream}


@pytest.mark.asyncio
async def test_uses_first_matching_candidate(page, healing):
    """A working candidate short-circuits before any healing."""
    await page.set_content('<button id="save">Save</button>')

    loc = await healing.resolve_locator(
        page,
        key="test.save_button",
        candidates=["#nonexistent", "button#save"],
        description="the save button",
        timeout_ms=500,
    )
    assert await loc.inner_text() == "Save"


@pytest.mark.asyncio
async def test_heals_when_all_candidates_fail(page, healing, tmp_path):
    """Bedrock proposes a selector, it is used, reported and cached."""
    await page.set_content('<button data-new="save-btn">Save Now</button>')
    cache_path = tmp_path / "selector_cache.json"

    with patch(healing.boto3_target) as mock_boto3:
        mock_boto3.client.return_value.invoke_model.return_value = _bedrock_response(
            "[data-new='save-btn']"
        )
        healed: list[dict] = []
        loc = await healing.resolve_locator(
            page,
            key="test.save_button",
            candidates=["#does-not-exist"],
            description="the save button",
            healed_selectors=healed,
            timeout_ms=200,
            cache_path=cache_path,
        )

    assert await loc.inner_text() == "Save Now"
    assert healed == [
        {"key": "test.save_button", "selector": "[data-new='save-btn']", "confidence": 90}
    ]
    assert healing.get_cached_selector("test.save_button", cache_path) == "[data-new='save-btn']"


@pytest.mark.asyncio
async def test_rejects_ambiguous_llm_suggestion(page, healing, tmp_path):
    """A selector matching more than one element is refused, not guessed with."""
    await page.set_content("<button>One</button><button>Two</button>")

    with patch(healing.boto3_target) as mock_boto3:
        mock_boto3.client.return_value.invoke_model.return_value = _bedrock_response("button")
        with pytest.raises(healing.LocatorResolutionError):
            await healing.resolve_locator(
                page,
                key="test.ambiguous",
                candidates=["#nope"],
                description="a button",
                timeout_ms=200,
                cache_path=tmp_path / "c.json",
            )


@pytest.mark.asyncio
async def test_uses_cached_selector_without_calling_bedrock(page, healing, tmp_path):
    """A previously healed selector is reused; Bedrock is not called again."""
    await page.set_content('<button data-new="cached">Cached</button>')
    cache_path = tmp_path / "selector_cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "test.cached": {
                    "selector": "[data-new='cached']",
                    "healed": True,
                    "original_candidates": ["#old"],
                    "healed_at": "now",
                    "confidence": 95,
                }
            }
        )
    )

    with patch(healing.boto3_target) as mock_boto3:
        loc = await healing.resolve_locator(
            page,
            key="test.cached",
            candidates=["#old"],
            description="the cached button",
            timeout_ms=200,
            cache_path=cache_path,
        )
        mock_boto3.client.assert_not_called()

    assert await loc.inner_text() == "Cached"


@pytest.mark.asyncio
async def test_heal_false_skips_bedrock_and_says_so(page, healing, tmp_path):
    """heal=False must not call Bedrock, and the error must not claim healing failed.

    The message used to assert "Tried N candidate(s) and AI healing; all failed" on
    every raise, including this one where healing was deliberately skipped — which sent
    triage looking for a UI change that had not happened.
    """
    await page.set_content("<div>no button here</div>")

    with patch(healing.boto3_target) as mock_boto3:
        with pytest.raises(healing.LocatorResolutionError) as exc:
            await healing.resolve_locator(
                page,
                key="test.absent",
                candidates=["#nope"],
                description="a conditional button",
                timeout_ms=200,
                cache_path=tmp_path / "c.json",
                heal=False,
            )
        mock_boto3.client.assert_not_called()

    assert exc.value.heal_attempted is False
    assert "skipped" in str(exc.value)
    assert "and AI healing; all failed" not in str(exc.value)


@pytest.mark.asyncio
async def test_failed_heal_reports_that_healing_ran(page, healing, tmp_path):
    """The counterpart: when Bedrock is tried and cannot help, say so."""
    await page.set_content("<div>nothing matches</div>")

    with patch(healing.boto3_target) as mock_boto3:
        # selector: null -> the model declines to guess.
        mock_boto3.client.return_value.invoke_model.return_value = _bedrock_response(None)
        with pytest.raises(healing.LocatorResolutionError) as exc:
            await healing.resolve_locator(
                page,
                key="test.gone",
                candidates=["#nope"],
                description="a missing element",
                timeout_ms=200,
                cache_path=tmp_path / "c.json",
            )

    assert exc.value.heal_attempted is True
    assert "and AI healing; all failed" in str(exc.value)


@pytest.mark.asyncio
async def test_resolve_selector_string_accepts_presence_not_visibility(page, healing, tmp_path):
    """resolve_selector_string succeeds on DOM presence, unlike resolve_locator.

    Its callers interpolate the result into page.evaluate() JS to scrape content that
    may not be visible yet, so visibility is the wrong bar there.
    """
    await page.set_content('<div id="hidden" style="display:none">text</div>')

    selector = await healing.resolve_selector_string(
        page,
        key="test.hidden",
        candidates=["#hidden"],
        description="a hidden container",
        cache_path=tmp_path / "c.json",
    )
    assert selector == "#hidden"


@pytest.mark.asyncio
async def test_no_form_values_in_bedrock_payload(page, healing):
    """The DOM snapshot sent to Bedrock must never carry typed-in values.

    Healing can run right after a login form is filled (okta_one's login_page.py
    resolves a locator immediately after filling the password), so a snapshot that
    included ``el.value`` would disclose credentials to the model. Asserted against the
    extractor directly, since that is what builds the prompt payload.
    """
    await page.set_content(
        '<input name="identifier"><input name="pw" type="password">'
        '<textarea name="prompt"></textarea><button>Go</button>'
    )
    await page.fill('input[name="identifier"]', "user@example.com")
    await page.fill('input[name="pw"]', "SuperSecret-Passw0rd")
    await page.fill('textarea[name="prompt"]', "confidential prompt text")

    smart = importlib.import_module(f"{healing.module}.smart_locator")
    blob = json.dumps(await page.evaluate(smart._EXTRACT_VISIBLE_ELEMENTS_JS))

    for secret in ("user@example.com", "SuperSecret-Passw0rd", "confidential prompt text"):
        assert secret not in blob, f"{secret!r} leaked into the Bedrock payload"

    # The attributes healing actually needs are still there.
    assert '"name": "pw"' in blob.replace('"name":"', '"name": "')

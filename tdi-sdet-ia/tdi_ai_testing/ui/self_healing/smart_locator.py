"""Self-healing Playwright locator resolution.

Resolution order for a logical element `key`:
  1. A previously AI-healed selector from selector_cache.json, if it still resolves.
  2. Each string in `candidates`, in order (the same hardcoded fallback chains
     already written throughout this codebase — passed in as-is).
  3. Last resort: capture a screenshot + a compact list of visible interactive
     elements, ask Bedrock/Claude to propose a selector for `description`,
     validate it resolves to exactly one visible element, cache it, and use it.

The element list sent to Bedrock carries stable attributes only — id, name, class,
placeholder, type, role, data-testid and element innerText. It deliberately does NOT
include form-control `.value`: healing can run after a login form has been filled (see
ui_tests/pages/login_page.py, which resolves a locator right after filling the password),
and a selector never needs the typed content to be resolved.

Raises LocatorResolutionError only when all three fail — that's a distinct,
greppable failure category (UI structure change), not a bot/business failure.
"""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import boto3
from playwright.async_api import Locator, Page

from .errors import LocatorResolutionError
from .selector_cache import get_cached_selector, save_healed_selector

logger = logging.getLogger(__name__)

# Healing settings come from the environment (names only):
#   TDI_SELF_HEAL=1            turn AI healing on (default OFF: a missed selector just fails)
#   TDI_SELF_HEAL_MODEL_ID     Bedrock model for healing
#   TDI_SELF_HEAL_REGION       Bedrock region (falls back to AWS_REGION, then us-west-2)
#   TDI_SELECTOR_CACHE         where healed selectors are stored (see selector_cache.py)
_DEFAULT_MODEL_ID = os.environ.get("TDI_SELF_HEAL_MODEL_ID", "us.anthropic.claude-sonnet-4-20250514-v1:0")
_DEFAULT_AWS_REGION = os.environ.get("TDI_SELF_HEAL_REGION") or os.environ.get("AWS_REGION") or "us-west-2"


def healing_enabled(heal: Optional[bool] = None) -> bool:
    """An explicit ``heal=`` wins; otherwise healing is on only when ``TDI_SELF_HEAL=1``."""
    return heal if heal is not None else os.environ.get("TDI_SELF_HEAL") == "1"

_EXTRACT_VISIBLE_ELEMENTS_JS = """() => {
    const nodes = document.querySelectorAll(
        'button, input, textarea, a, select, [role="button"], [data-testid]'
    );
    const out = [];
    for (const el of nodes) {
        const rect = el.getBoundingClientRect();
        const style = getComputedStyle(el);
        if (rect.width <= 0 || rect.height <= 0 || style.visibility === 'hidden' || style.display === 'none') {
            continue;
        }
        out.push({
            tag: el.tagName.toLowerCase(),
            id: el.id || undefined,
            class: el.className || undefined,
            name: el.getAttribute('name') || undefined,
            placeholder: el.getAttribute('placeholder') || undefined,
            type: el.getAttribute('type') || undefined,
            role: el.getAttribute('role') || undefined,
            testid: el.getAttribute('data-testid') || undefined,
            // innerText ONLY — never el.value. A form control's value is whatever the
            // user or test has typed into it, and this snapshot is sent to Bedrock.
            // login_page.py resolves a locator immediately AFTER filling the password
            // field, so healing there would have disclosed the password. Selector
            // resolution needs stable attributes (id/name/placeholder/role/testid) only.
            //
            // `hasValue` keeps the one occasionally-useful bit — "this field is filled" —
            // without disclosing the content.
            text: (el.innerText || '').trim().slice(0, 60) || undefined,
            hasValue: ('value' in el && el.value) ? true : undefined,
        });
        if (out.length >= 80) break;
    }
    return out;
}"""


async def _try_locator(page: Page, selector: str, timeout_ms: int) -> Optional[Locator]:
    try:
        loc = page.locator(selector).first
        await loc.wait_for(state="visible", timeout=timeout_ms)
        return loc
    except Exception:
        return None


async def _heal_with_llm(
    page: Page,
    key: str,
    description: str,
    aws_region: str,
    model_id: str,
) -> Optional[tuple]:
    """Ask Bedrock/Claude to propose a selector. Returns (selector, confidence) or None."""
    try:
        bedrock = boto3.client(service_name="bedrock-runtime", region_name=aws_region)
    except Exception as e:
        logger.warning(f"[self_healing] Bedrock unavailable for healing '{key}': {e}")
        return None

    try:
        elements = await page.evaluate(_EXTRACT_VISIBLE_ELEMENTS_JS)
    except Exception as e:
        logger.warning(f"[self_healing] could not extract DOM elements for '{key}': {e}")
        return None

    if not elements:
        logger.warning(f"[self_healing] no visible interactive elements found on page for '{key}'")
        return None

    prompt = f"""A test automation script is looking for an element on a web page. It may be missing
because the UI changed, OR it may simply not be present right now (e.g. a conditional button that
only shows up at certain points in a conversation) — that is a normal, valid outcome, not an error.

Element we need: {description}
Logical key: {key}

Here are the visible interactive elements currently on the page (JSON):
{json.dumps(elements, indent=2)}

If one of these elements clearly matches "{description}", return a CSS selector that uniquely
identifies it (prefer id, then name/data-testid/placeholder/role attributes, then tag+class).
If NONE of them plausibly match — do not guess or pick the closest unrelated element — return
null for "selector". Respond ONLY with a JSON object, no other text:
{{"selector": "<css selector>" or null, "confidence": <0-100>, "reasoning": "<brief>"}}"""

    try:
        response = bedrock.invoke_model(
            modelId=model_id,
            body=json.dumps(
                {
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 300,
                    "temperature": 0.1,
                    "messages": [{"role": "user", "content": prompt}],
                }
            ),
        )
        response_body = json.loads(response["body"].read())
        content = response_body["content"][0]["text"]
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if not match:
            logger.warning(f"[self_healing] LLM response for '{key}' was not valid JSON")
            return None
        parsed = json.loads(match.group())
        selector = parsed.get("selector")
        confidence = parsed.get("confidence")
        if not selector:
            return None
    except Exception as e:
        logger.warning(f"[self_healing] Bedrock healing call failed for '{key}': {e}")
        return None

    try:
        count = await page.locator(selector).count()
    except Exception as e:
        logger.warning(f"[self_healing] LLM-suggested selector for '{key}' is invalid: {e}")
        return None

    if count != 1:
        logger.warning(
            f"[self_healing] LLM-suggested selector for '{key}' matched {count} element(s) "
            f"(expected exactly 1) — rejecting: {selector!r}"
        )
        return None

    loc = await _try_locator(page, selector, timeout_ms=3000)
    if loc is None:
        logger.warning(f"[self_healing] LLM-suggested selector for '{key}' is not visible: {selector!r}")
        return None

    return selector, confidence


async def resolve_locator(
    page: Page,
    key: str,
    candidates: List[str],
    description: str,
    screenshot_dir: Optional[Path] = None,
    healed_selectors: Optional[List[Dict]] = None,
    timeout_ms: int = 5000,
    cache_path: Optional[Path] = None,
    aws_region: str = _DEFAULT_AWS_REGION,
    model_id: str = _DEFAULT_MODEL_ID,
    heal: Optional[bool] = None,
) -> Locator:
    """Resolve a logical element to a visible Playwright Locator, healing if needed.

    Args:
        key: Stable logical identifier for this element, e.g. "login.identifier_input".
        candidates: Ordered list of CSS/text/xpath= selectors to try (existing fallback chain).
        description: Natural-language description used only if AI healing is needed.
        screenshot_dir: Where to save a diagnostic screenshot if resolution fails entirely.
        healed_selectors: Optional list to append {"key", "selector", "confidence"} to
            when healing occurs, for surfacing in test reports.
        heal: Set False for elements that are legitimately, frequently absent (e.g. a
            conditional approve button, a loading spinner that may not appear) — skips
            the screenshot+Bedrock round trip and raises immediately once candidates are
            exhausted, instead of paying LLM latency for an expected "not present" result
            on every call.
    """
    cached = get_cached_selector(key, cache_path)
    if cached:
        loc = await _try_locator(page, cached, timeout_ms)
        if loc is not None:
            return loc
        logger.warning(f"[self_healing] cached healed selector for '{key}' no longer resolves — retrying candidates")

    for selector in candidates:
        loc = await _try_locator(page, selector, timeout_ms)
        if loc is not None:
            return loc

    if not healing_enabled(heal):
        # heal_attempted=False: the caller opted out, healing never ran.
        raise LocatorResolutionError(
            key, description, candidates, screenshot_path=None, heal_attempted=False
        )

    selector = await _heal_or_raise(
        page, key, description, candidates, screenshot_dir, healed_selectors, cache_path, aws_region, model_id
    )
    return page.locator(selector).first


async def resolve_selector_string(
    page: Page,
    key: str,
    candidates: List[str],
    description: str,
    screenshot_dir: Optional[Path] = None,
    healed_selectors: Optional[List[Dict]] = None,
    cache_path: Optional[Path] = None,
    aws_region: str = _DEFAULT_AWS_REGION,
    model_id: str = _DEFAULT_MODEL_ID,
    heal: Optional[bool] = None,
) -> str:
    """Like resolve_locator, but for selectors used inside page.evaluate() JS
    (e.g. scraping streamed chat text) rather than direct Playwright interaction.

    Success is DOM presence (count() > 0), not visibility — the target content
    may not exist yet at call time (e.g. no bot reply has arrived) and that is
    not itself a sign the selector is broken. Returns the winning selector
    string to interpolate into the caller's JS.
    """
    cached = get_cached_selector(key, cache_path)
    if cached:
        try:
            if await page.locator(cached).count() > 0:
                return cached
        except Exception:
            pass

    for selector in candidates:
        try:
            if await page.locator(selector).count() > 0:
                return selector
        except Exception:
            continue

    if not healing_enabled(heal):
        # heal_attempted=False: the caller opted out, healing never ran.
        raise LocatorResolutionError(
            key, description, candidates, screenshot_path=None, heal_attempted=False
        )

    return await _heal_or_raise(
        page, key, description, candidates, screenshot_dir, healed_selectors, cache_path, aws_region, model_id
    )


async def _heal_or_raise(
    page: Page,
    key: str,
    description: str,
    candidates: List[str],
    screenshot_dir: Optional[Path],
    healed_selectors: Optional[List[Dict]],
    cache_path: Optional[Path],
    aws_region: str,
    model_id: str,
) -> str:
    """Shared tail: attempt AI healing, cache + report on success, raise on failure."""
    logger.warning(
        f"[self_healing] all {len(candidates)} candidate selector(s) failed for '{key}' — attempting AI heal"
    )
    healed = await _heal_with_llm(page, key, description, aws_region, model_id)
    if healed is not None:
        selector, confidence = healed
        save_healed_selector(
            key=key,
            selector=selector,
            original_candidates=candidates,
            confidence=confidence,
            healed_at=datetime.now().isoformat(),
            cache_path=cache_path,
        )
        if healed_selectors is not None:
            healed_selectors.append({"key": key, "selector": selector, "confidence": confidence})
        logger.warning(f"[self_healing] HEALED '{key}' -> {selector!r} (confidence={confidence})")
        return selector

    screenshot_path = None
    if screenshot_dir is not None:
        try:
            screenshot_dir = Path(screenshot_dir)
            screenshot_dir.mkdir(parents=True, exist_ok=True)
            screenshot_path = str(screenshot_dir / f"HEAL_FAILED_{key.replace('.', '_')}.png")
            await page.screenshot(path=screenshot_path)
        except Exception:
            screenshot_path = None

    # heal_attempted=True: candidates failed AND Bedrock could not propose one.
    raise LocatorResolutionError(
        key, description, candidates, screenshot_path, heal_attempted=True
    )

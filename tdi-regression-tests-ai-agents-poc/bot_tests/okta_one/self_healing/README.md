# Self-healing locators

Centralizes the multi-selector fallback pattern that used to be duplicated
across `login_page.py`, `chat_page.py`, `catalog_test_runner.py`,
`servicenow_smart_ai_helper.py`, and `workday_test_helper.py`, and adds a last
resort when every known selector fails.

## How it works

`resolve_locator(page, key, candidates, description, ...)`:

1. Checks `selector_cache.json` for a previously healed selector for `key`; uses it if it still resolves.
2. Tries each selector in `candidates`, in order — this is the existing hardcoded fallback chain, unchanged.
3. If all fail: screenshots the page, extracts a compact list of visible interactive elements, and asks
   AWS Bedrock (Claude) to propose a selector for `description`. The suggestion is only trusted if it
   resolves to **exactly one visible element**. If accepted, it's persisted to `selector_cache.json`.
4. If healing also fails (Bedrock unavailable, or no valid suggestion), raises `LocatorResolutionError` —
   a distinct exception so callers can tag this as a UI-structure-change failure, not a bot/business failure.

## Reviewing healed selectors

`selector_cache.json` is checked into git so healed entries show up in PR diffs. Any entry with
`"healed": true` means the real UI changed and a human should:

1. Open the diff, see what changed (`original_candidates` vs `selector`).
2. Hand-update the real candidate list in the source file (e.g. `login_page.py`) to include the new selector.
3. Delete that entry from `selector_cache.json` — the cache is a CI safety net, not a substitute for fixing
   the code. Leaving healed entries around indefinitely means future genuine breakages next to that same
   entry go undetected (the cache is checked before candidates).

## Adding a new self-healed element

```python
from bot_tests.okta_one.self_healing import resolve_locator, LocatorResolutionError

el = await resolve_locator(
    page,
    key="login.identifier_input",
    candidates=["input[name='identifier']"],
    description="the username/email input field on the Okta sign-in page",
    screenshot_dir=self.screenshot_dir,
)
await el.fill(email)
```

Catch `LocatorResolutionError` at the point you already build a `failure_reason` string, and prefix it
with `[UI_STRUCTURE_CHANGE]` so it's distinguishable from `BOT_FAILURE_PATTERNS.md`-style business
failures in reports.

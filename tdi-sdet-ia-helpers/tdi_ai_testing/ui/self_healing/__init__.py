"""Self-healing Playwright locators: try known selectors, optionally ask Bedrock for a new one.

AI healing is OFF by default: a selector miss raises LocatorResolutionError.
Turn it on with ``TDI_SELF_HEAL=1`` (or ``heal=True`` per call); healed selectors are
cached in ``TDI_SELECTOR_CACHE`` (default ./selector_cache.json) for review in PRs.

    from tdi_ai_testing.ui.self_healing import resolve_locator
    button = await resolve_locator(page, "login.continue", ["button:has-text('Continue with Okta')"],
                                   "the Continue with Okta button")
"""

from .errors import LocatorResolutionError
from .selector_cache import default_cache_path
from .smart_locator import healing_enabled, resolve_locator, resolve_selector_string

__all__ = ["resolve_locator", "resolve_selector_string", "LocatorResolutionError", "healing_enabled",
           "default_cache_path"]

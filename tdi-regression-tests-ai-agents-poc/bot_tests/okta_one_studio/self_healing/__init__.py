"""Self-healing Playwright locator resolution for the Okta One Studio UI suite.

A local copy, not an import from ``bot_tests.okta_one.self_healing``: each bot folder is
self-contained so no suite breaks when a sibling changes. The code is generic (Playwright +
Bedrock, nothing Okta-One-specific), so this is a candidate to promote into the
``tdi_ai_testing`` package later — at which point both copies should be deleted in favour
of the package import.
"""

from .errors import LocatorResolutionError
from .smart_locator import resolve_locator, resolve_selector_string

__all__ = ["resolve_locator", "resolve_selector_string", "LocatorResolutionError"]

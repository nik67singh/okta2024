"""Self-healing Playwright locator resolution for the Okta One UI suites."""

from .errors import LocatorResolutionError
from .smart_locator import resolve_locator, resolve_selector_string

__all__ = ["resolve_locator", "resolve_selector_string", "LocatorResolutionError"]

"""
Environment-variable helpers.

Single source of truth for parsing boolean env flags so the codebase has ONE
convention. The canonical value in config/manifests is ``"true"`` / ``"false"``,
but the parser is tolerant (accepts ``1/yes/on`` and ``0/no/off`` too, case-
insensitively) so a flag can never silently misfire because someone wrote
``"1"`` where the code expected ``"true"`` (or vice-versa).
"""
import os
from typing import Optional

_TRUE = frozenset({"1", "true", "yes", "on"})
_FALSE = frozenset({"0", "false", "no", "off", ""})


def env_bool(name: str, default: bool = False) -> bool:
    """Parse a boolean environment variable.

    Args:
        name: env var name.
        default: value when the var is unset OR set to an unrecognized value.

    Returns:
        True for {1,true,yes,on}, False for {0,false,no,off,""} (case-
        insensitive). Unrecognized non-empty values return ``default``.
    """
    raw: Optional[str] = os.getenv(name)
    if raw is None:
        return default
    v = raw.strip().lower()
    if v in _TRUE:
        return True
    if v in _FALSE:
        return False
    return default

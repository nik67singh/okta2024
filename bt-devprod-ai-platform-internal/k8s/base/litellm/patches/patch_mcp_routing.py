"""Backport UnicodeDecodeError handling in the two bounded MCP body sniffs.

Only exception clauses change. Full ASGI messages, authentication, and session
locking retain native behavior. Remove when both native sniffs pass the routing
regressions without this patch.
"""

import inspect
import textwrap
from types import CodeType, FunctionType

from _patchlib import log

_OLD = "except (json.JSONDecodeError, TypeError):"
_FIXED = "except (json.JSONDecodeError, UnicodeDecodeError, TypeError):"
_TARGETS = ("_is_initialize_request", "handle_streamable_http_mcp")
_MARKER = "_okta_mcp_routing_utf8_patch"
_applied = False


def _replacement_code(target):
    if (
        not isinstance(target, FunctionType)
        or target.__closure__
        or hasattr(target, "__wrapped__")
    ):
        raise ValueError("expected an unwrapped module-level function")
    if getattr(target, _MARKER, False):
        return None
    lines, start = inspect.getsourcelines(target)
    source = textwrap.dedent("".join(lines))
    if source.count(_OLD) == 0 and source.count(_FIXED) == 1:
        return None
    if source.count(_OLD) != 1 or _FIXED in source or "json.loads(body)" not in source:
        raise ValueError("routing JSON exception clause changed")
    compiled = compile(
        "\n" * (start - 1) + source.replace(_OLD, _FIXED),
        target.__code__.co_filename,
        "exec",
        dont_inherit=True,
    )
    replacement = next(
        code
        for code in compiled.co_consts
        if isinstance(code, CodeType) and code.co_name == target.__name__
    )
    if replacement.co_freevars != target.__code__.co_freevars:
        raise ValueError("routing function closure changed")
    return replacement


def apply():
    global _applied
    if _applied:
        return
    try:
        from litellm.proxy._experimental.mcp_server import server
    except ImportError as exc:
        log(f"Could not import MCP routing patch targets: {type(exc).__name__}")
        return

    try:
        targets = tuple(getattr(server, name) for name in _TARGETS)
        replacements = tuple(_replacement_code(target) for target in targets)
    except (
        AttributeError,
        OSError,
        TypeError,
        ValueError,
        SyntaxError,
        StopIteration,
    ) as exc:
        log(
            f"MCP routing UTF-8 patch incompatible; not installed: {type(exc).__name__}"
        )
        return

    # Mounted ASGI routes can already hold the original handler reference.
    # Prepare both code objects first, then preserve those function identities.
    for target, replacement in zip(targets, replacements):
        if replacement is not None:
            target.__code__ = replacement
            setattr(target, _MARKER, True)
    _applied = True
    if any(replacement is not None for replacement in replacements):
        log("Installed MCP routing UTF-8 preview guards")
    else:
        log("MCP routing UTF-8 preview guards already present")

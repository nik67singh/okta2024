"""Relax ``ssl.VERIFY_X509_STRICT`` for Okta's internal CA chain.

Python 3.13 added ssl.VERIFY_X509_STRICT to ssl.create_default_context()'s
default verify_flags. That enforces RFC 5280 SHOULDs (e.g. Basic Constraints
must be marked critical on CA certs). Several internal Okta CAs in our chain —
Okta Global CA, Okta Engineering Services Prod CA — carry CA:TRUE *without* the
critical flag, which is fine per pre-3.13 Python, curl, browsers, and every
other TLS client we use. With strict mode on, httpx (which calls
ssl.create_default_context() under the hood) fails with "Basic Constraints of CA
cert not marked critical" when reaching out to *.saasure.net hosts (Sourcegraph
MCP, etc.).

Clearing the flag does NOT skip signature/chain validation; only the
extension-criticality structural check is dropped.

This must be applied before any module imports/creates an SSL context, so the
entrypoint calls it first — ahead of importing litellm.
"""

import functools
import ssl

from _patchlib import log

_applied = False


def apply():
    global _applied
    if _applied:
        return
    if not hasattr(ssl, "VERIFY_X509_STRICT"):
        return  # Older Python, nothing to do.

    _orig_factory = ssl.create_default_context

    @functools.wraps(_orig_factory)
    def _relaxed_default_context(*args, **kwargs):
        ctx = _orig_factory(*args, **kwargs)
        ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
        return ctx

    ssl.create_default_context = _relaxed_default_context
    _applied = True
    log(
        "Cleared VERIFY_X509_STRICT in ssl.create_default_context "
        "(allows non-critical Basic Constraints in internal Okta CAs)"
    )

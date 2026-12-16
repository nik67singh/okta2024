"""Prefer email for sub-based identity lookups during the Okta token migration.

Enabled by LITELLM_JWT_EMAIL_FALLBACK=true. Only identity extraction sees a
copy with email in sub; verified claims, role/team extraction, and forwarded
tokens retain their original subject. Virtual-key mappings keep their existing
claim name (sub), so both token shapes find the same database/cache entry.
"""

import functools
import importlib
import inspect
import os

from _patchlib import log

_applied = False
_FIELDS = {
    "get_user_id": "user_id_jwt_field",
    "get_user_email": "user_email_jwt_field",
    "get_end_user_id": "end_user_id_jwt_field",
}


def _identity_claims(claims, field):
    if field != "sub":
        return claims
    email = claims.get("email")
    if email is None or email == "":
        return claims
    if not isinstance(email, str) or not email.strip():
        raise ValueError("JWT email claim must be a non-empty string")
    return {**claims, "sub": email}


def _wrap_getter(original, field):
    @functools.wraps(original)
    def get_identity(self, token, default_value):
        return original(
            self,
            _identity_claims(token, getattr(self.litellm_jwtauth, field)),
            default_value,
        )

    return get_identity


def apply():
    global _applied
    if _applied or os.environ.get("LITELLM_JWT_EMAIL_FALLBACK") != "true":
        return

    try:
        from litellm.proxy.auth.handle_jwt import JWTHandler

        auth = importlib.import_module("litellm.proxy.auth.user_api_key_auth")
    except ImportError as exc:
        log(f"Could not import JWT email fallback targets: {exc}")
        return

    resolver = getattr(auth, "_resolve_jwt_to_virtual_key", None)
    targets = [
        (getattr(JWTHandler, name, None), ("self", "token", "default_value"))
        for name in _FIELDS
    ]
    targets.append(
        (
            resolver,
            (
                "jwt_claims",
                "jwt_handler",
                "prisma_client",
                "user_api_key_cache",
                "parent_otel_span",
                "proxy_logging_obj",
            ),
        )
    )
    # Check every target before installing any wrapper; a partial patch would
    # split user identity from virtual-key identity.
    for target, parameters in targets:
        if (
            not callable(target)
            or tuple(inspect.signature(target).parameters) != parameters
        ):
            log(
                "JWT email fallback targets changed; skipping patch (do not migrate tokens)"
            )
            return
    if not inspect.iscoroutinefunction(resolver):
        log(
            "JWT virtual-key resolver is no longer async; skipping email fallback patch"
        )
        return
    if getattr(resolver, "_okta_jwt_email_fallback", False):
        _applied = True
        return

    @functools.wraps(resolver)
    async def resolve(
        jwt_claims,
        jwt_handler,
        prisma_client,
        user_api_key_cache,
        parent_otel_span,
        proxy_logging_obj,
    ):
        return await resolver(
            _identity_claims(
                jwt_claims, jwt_handler.litellm_jwtauth.virtual_key_claim_field
            ),
            jwt_handler,
            prisma_client,
            user_api_key_cache,
            parent_otel_span,
            proxy_logging_obj,
        )

    for name, field in _FIELDS.items():
        setattr(JWTHandler, name, _wrap_getter(getattr(JWTHandler, name), field))
    resolve._okta_jwt_email_fallback = True
    auth._resolve_jwt_to_virtual_key = resolve
    _applied = True
    log("Installed JWT email-first/sub-fallback identity and virtual-key lookups")

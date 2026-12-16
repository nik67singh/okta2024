"""Bearer JWT validation for direct agent calls (Okta org AS).

Validates the Authorization: Bearer <token> header when x-user-id is absent.
Only active when OKTA_ISSUER env var is set; disabled otherwise (ALB path).

Caches JWKS for 1 hour to avoid per-request key fetches.

Token path: user token from Okta org AS — OKTA_ISSUER / OKTA_AUDIENCE.
"""
import logging
import os
from typing import Optional

import jwt as pyjwt
from jwt import PyJWKClient

log = logging.getLogger(__name__)

_JWKS_TTL = 3600


def _jwks_uri(issuer: str) -> str:
    base = issuer.rstrip("/")
    # Custom AS (contains /oauth2/): .../oauth2/<id>/v1/keys
    # Org AS (no /oauth2/):          .../oauth2/v1/keys
    return f"{base}/v1/keys" if "/oauth2/" in base else f"{base}/oauth2/v1/keys"


def _trusted_pairs() -> list[tuple[str, list[str]]]:
    """Return [(issuer, audiences)] pairs tried in order, or [] if unconfigured (ALB path).

    Primary:  OKTA_ISSUER / OKTA_AUDIENCE (org AS, comma-separated audiences).
    Fallback: OKTA_ISSUER_FALLBACK / OKTA_AUDIENCE_FALLBACK — used for a second
              trusted AS (e.g. Studio custom AS) so its tokens are validated
              cryptographically rather than trusted via x-user-id header bypass.
    """
    pairs = []
    # Primary issuer — must be explicitly configured. No hardcoded default:
    # a stray "" env in staging must NOT silently activate JWT validation
    # against the prod Okta preview tenant.
    if issuer := os.environ.get("OKTA_ISSUER"):
        raw = os.environ.get("OKTA_AUDIENCE", "")
        if raw:
            pairs.append((issuer, [a.strip() for a in raw.split(",") if a.strip()]))
    if fallback_issuer := os.environ.get("OKTA_ISSUER_FALLBACK"):
        raw = os.environ.get("OKTA_AUDIENCE_FALLBACK", "")
        if raw:
            pairs.append((fallback_issuer, [a.strip() for a in raw.split(",") if a.strip()]))
    return pairs


def extract_claims(authorization_header: str | None) -> Optional[dict]:
    """
    Validate a Bearer JWT and return its full claims dict, or None if invalid/absent.

    Returns None immediately if OKTA_ISSUER is not configured (ALB path) or header absent.
    """
    pairs = _trusted_pairs()
    if not pairs:
        return None
    if not authorization_header or not authorization_header.startswith("Bearer "):
        return None
    token = authorization_header[len("Bearer "):]

    last_exc: Exception | None = None
    for issuer, audience in pairs:
        try:
            jwks_client = PyJWKClient(_jwks_uri(issuer), cache_jwk_set=True, lifespan=_JWKS_TTL)
            signing_key = jwks_client.get_signing_key_from_jwt(token)
            return pyjwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=audience,
                issuer=issuer,
            )
        except pyjwt.ExpiredSignatureError as exc:
            log.warning("Bearer JWT expired")
            return None  # expired is definitive — no point trying other issuers
        except Exception as exc:
            last_exc = exc
            continue

    log.warning("Bearer JWT did not match any trusted issuer: %s", last_exc)
    return None


def extract_sub(authorization_header: str | None) -> Optional[str]:
    """Return the Okta user UUID from a validated Bearer JWT, or None.

    Prefers `uid` (Okta user ID, what FGA expects) over `sub` (may be email).
    """
    claims = extract_claims(authorization_header)
    if not claims:
        return None
    return claims.get("uid") or claims.get("sub")

"""Okta JWT verification helpers, shared across main.py and the standalone routers.

Three extractors (`extract_user_email_from_jwt`, `extract_user_groups_from_jwt`,
`extract_claims_from_jwt`) all verify against the same JWKS client and the same
OKTA_ISSUER/OKTA_AUDIENCE — they differ only in what they return from the verified claim set.
`rag/routes.py` and `middleware/rbac.py` reach into these via a lazy, function-body-local
import (`from auth import ...`) to avoid a load-time circular import with whichever module
mounts their router.
"""
from typing import Any, Dict, List, Optional

import jwt
from jwt import PyJWKClient

from config import OKTA_AUDIENCE, OKTA_ISSUER
from observability import emit_metric, get_logger

logger = get_logger(__name__)

# JWKS client is created once and reused; it caches Okta's public keys internally.
_jwks_client: Optional[PyJWKClient] = None


def _get_jwks_client() -> Optional[PyJWKClient]:
    global _jwks_client
    if _jwks_client is None and OKTA_ISSUER:
        # Derive JWKS URL based on issuer format:
        # - Custom auth server (contains /oauth2/): append /v1/keys
        # - Org auth server (no /oauth2/): append /oauth2/v1/keys
        issuer = OKTA_ISSUER.rstrip("/")
        if "/oauth2/" in issuer:
            jwks_url = f"{issuer}/v1/keys"
        else:
            jwks_url = f"{issuer}/oauth2/v1/keys"
        _jwks_client = PyJWKClient(jwks_url)
    return _jwks_client


def record_jwt_failure(reason: str) -> None:
    """Count one rejected token as ``JWTValidationFailure`` (same metric okta-one emits).

    Expired tokens are deliberately not counted: they are routine session churn, not a sign
    that auth is broken. Callers pass one of ``audience_mismatch``, ``issuer_mismatch``,
    ``decode_failed``, ``jwks_unreachable``, ``verification_error`` or
    ``no_trusted_issuer_matched``. Studio authenticates with the Okta ID token.
    """
    emit_metric(
        "JWTValidationFailure",
        1,
        unit="Count",
        dimensions={"reason": reason, "token_type": "id_token"},
    )


def unexpected_jwt_failure_reason(exc: Exception) -> str:
    """A JWKS fetch failure is an outage of Okta's key endpoint, not a bad token."""
    if isinstance(exc, jwt.PyJWKClientConnectionError):
        return "jwks_unreachable"
    return "verification_error"


# Helper functions for JWT and authentication
def extract_user_email_from_jwt(authorization: Optional[str] = None) -> Optional[str]:
    """Extract user email from an Okta JWT token, verifying its signature.

    Requires OKTA_ISSUER and OKTA_AUDIENCE to be configured — without them this fails
    closed and returns None. There is no unverified-decode fallback: `jwt.decode(token,
    options={"verify_signature": True})` with no key always raises on PyJWT 2.x, so an
    "unconfigured means unverified" branch would either always raise (dead code) or, if
    "fixed" into a real unverified decode, let anyone mint an identity when the env is
    misconfigured. See `extract_claims_from_jwt` below for the same reasoning.
    """
    if not authorization:
        return None
    try:
        token = authorization[7:] if authorization.startswith("Bearer ") else authorization

        jwks_client = _get_jwks_client()
        if not (jwks_client and OKTA_AUDIENCE):
            logger.error("okta_env_not_configured", reason="refusing to read email from unverified token")
            return None

        signing_key = jwks_client.get_signing_key_from_jwt(token)
        decoded = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=OKTA_AUDIENCE,
            issuer=OKTA_ISSUER,
        )

        user_email = decoded.get("email") or decoded.get("sub")
        if user_email:
            return user_email
        logger.warning("jwt_email_missing")
        return None
    except jwt.ExpiredSignatureError:
        logger.warning("jwt_expired")
        return None
    except jwt.InvalidAudienceError:
        logger.error("jwt_audience_mismatch")
        record_jwt_failure("audience_mismatch")
        return None
    except jwt.InvalidIssuerError:
        logger.error("jwt_issuer_mismatch")
        record_jwt_failure("issuer_mismatch")
        return None
    except jwt.DecodeError as e:
        logger.error("jwt_decode_failed", error=str(e))
        record_jwt_failure("decode_failed")
        return None
    except Exception as e:
        logger.error("jwt_email_extraction_failed", error=str(e))
        record_jwt_failure(unexpected_jwt_failure_reason(e))
        return None


def extract_user_groups_from_jwt(authorization: Optional[str] = None) -> List[str]:
    """Extract Okta group memberships from a JWT.

    Mirrors `extract_user_email_from_jwt` for verification rules — same fail-closed
    behavior when OKTA_ISSUER/OKTA_AUDIENCE aren't configured. Returns an empty list on
    any decode/verification failure. Groups must be included in the ID-token claims
    (configure the `groups` claim in the Okta auth server policy) for this to return
    non-empty values.
    """
    if not authorization:
        return []
    try:
        token = authorization[7:] if authorization.startswith("Bearer ") else authorization
        jwks_client = _get_jwks_client()
        if not (jwks_client and OKTA_AUDIENCE):
            logger.error("okta_env_not_configured", reason="refusing to read groups from unverified token")
            return []

        signing_key = jwks_client.get_signing_key_from_jwt(token)
        decoded = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=OKTA_AUDIENCE,
            issuer=OKTA_ISSUER,
        )

        groups = decoded.get("groups") or []
        return list(groups) if isinstance(groups, list) else []
    except Exception as e:
        logger.warning("jwt_groups_extraction_failed", error=str(e))
        return []


def extract_claims_from_jwt(authorization: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Verify an Okta JWT and return its FULL claim set, or None if it doesn't verify.

    Same JWKS client and the same issuer/audience as the two extractors above — it is the
    same verification, just returning every claim instead of one field. Callers that need to
    tell claims apart use this: RBAC identity provisioning stores `sub` in its own column
    and must never let it land in `email`, which `extract_user_email_from_jwt` cannot express
    because it returns `email or sub` as a single string.

    Same fail-closed behavior as the two extractors above when Okta env is unconfigured —
    no unverified-decode fallback. "Fixing" that into a genuinely unverified decode would
    let anyone mint an identity when the env is misconfigured, so this fails closed instead.
    """
    if not authorization:
        return None

    token = authorization[7:] if authorization.startswith("Bearer ") else authorization
    jwks_client = _get_jwks_client()
    if not (jwks_client and OKTA_AUDIENCE):
        logger.error("okta_env_not_configured", reason="refusing to read claims from unverified token")
        return None

    try:
        return jwt.decode(
            token,
            jwks_client.get_signing_key_from_jwt(token).key,
            algorithms=["RS256"],
            audience=OKTA_AUDIENCE,
            issuer=OKTA_ISSUER,
        )
    except jwt.ExpiredSignatureError:
        logger.warning("jwt_expired")
        return None
    except jwt.InvalidAudienceError:
        logger.error("jwt_audience_mismatch")
        record_jwt_failure("audience_mismatch")
        return None
    except jwt.InvalidIssuerError:
        logger.error("jwt_issuer_mismatch")
        record_jwt_failure("issuer_mismatch")
        return None
    except jwt.DecodeError as e:
        logger.error("jwt_decode_failed", error=str(e))
        record_jwt_failure("decode_failed")
        return None
    except Exception as e:
        logger.error("jwt_claims_extraction_failed", error=str(e))
        record_jwt_failure(unexpected_jwt_failure_reason(e))
        return None

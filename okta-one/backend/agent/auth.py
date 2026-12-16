"""
OAuth2/OIDC JWT Authentication for LangGraph Agent.

This module provides custom authentication for LangGraph deployments using OAuth2/OIDC JWT tokens.
Supports any OIDC-compliant provider (Auth0, Okta, etc.).

Configuration via environment variables:
- AUDIENCE: The API audience/identifier
- ISSUER: Token issuer URL
- JWKS_URI: JWKS endpoint URL for public key retrieval
- IP_RANGE: Optional JSON array of allowed IP ranges (e.g., '["10.0.0.0/8", "192.168.1.0/24"]')

Optional agent token, minted by Dex for an MCP caller. Off unless
MCP_AGENT_TOKEN_ISSUER is set. When it is set, these are also required:
- MCP_AGENT_TOKEN_AUDIENCE: Audience of the agent token
- MCP_AGENT_TOKEN_CLIENT_IDS: Comma or space separated client ids allowed in the token `cid`
- MCP_AGENT_TOKEN_SCOPE: Scope that must be in the token `scp` or `scope`
- MCP_AGENT_TOKEN_JWKS_URI: Optional. Default is <MCP_AGENT_TOKEN_ISSUER>/v1/keys
"""

import os
import asyncio
from dataclasses import dataclass
from typing import Any, Mapping, Optional
import httpx
import jwt

from langgraph_sdk.auth import Auth, is_studio_user
from langgraph_sdk import get_client
from starlette.authentication import AuthenticationError
from observability import get_logger
from observability.client_context import (
    DEFAULT_CLIENT,
    DEFAULT_TRAFFIC,
    normalize_client,
    normalize_traffic,
)

from agent_core.core.errors import ErrorCode, error_log_fields

# Configure logging
logger = get_logger(__name__)

# Initialize Auth instance
auth = Auth()

# ============================================================================
# Configuration
# ============================================================================

AUDIENCE = os.getenv("AUDIENCE")
ISSUER = os.getenv("ISSUER")
JWKS_URI = os.getenv("JWKS_URI")
IP_RANGE = os.getenv("IP_RANGE")

if not AUDIENCE:
    raise ValueError("AUDIENCE environment variable is required")
if not ISSUER:
    raise ValueError("ISSUER environment variable is required")
if not JWKS_URI:
    raise ValueError("JWKS_URI environment variable is required")


@dataclass(frozen=True)
class AgentTokenConfig:
    """Settings for the optional agent token issuer."""

    issuer: str
    audience: str
    jwks_uri: str
    client_ids: frozenset
    required_scope: str


def _load_agent_token_config(env: Mapping[str, str]) -> Optional[AgentTokenConfig]:
    """Read the agent token settings. Return None when the feature is off or incomplete."""
    issuer = (env.get("MCP_AGENT_TOKEN_ISSUER") or "").strip()
    if not issuer:
        return None

    audience = (env.get("MCP_AGENT_TOKEN_AUDIENCE") or "").strip()
    client_ids = frozenset((env.get("MCP_AGENT_TOKEN_CLIENT_IDS") or "").replace(",", " ").split())
    required_scope = (env.get("MCP_AGENT_TOKEN_SCOPE") or "").strip()

    missing = []
    if not audience:
        missing.append("MCP_AGENT_TOKEN_AUDIENCE")
    if not client_ids:
        missing.append("MCP_AGENT_TOKEN_CLIENT_IDS")
    if not required_scope:
        missing.append("MCP_AGENT_TOKEN_SCOPE")
    if missing:
        # The agent token is optional: incomplete settings turn it off, not the agent.
        logger.error("Agent token check is off: configuration is incomplete", keys=missing)
        return None

    issuer = issuer.rstrip("/")
    jwks_uri = (env.get("MCP_AGENT_TOKEN_JWKS_URI") or "").strip() or f"{issuer}/v1/keys"
    return AgentTokenConfig(
        issuer=issuer,
        audience=audience,
        jwks_uri=jwks_uri,
        client_ids=client_ids,
        required_scope=required_scope,
    )


AGENT_TOKEN = _load_agent_token_config(os.environ)

# Pre-parse IP ranges at module load (avoid parsing on every request)
_allowed_networks: list = []
if IP_RANGE:
    try:
        import json
        import ipaddress
        for range_str in json.loads(IP_RANGE):
            try:
                _allowed_networks.append(ipaddress.ip_network(range_str, strict=False))
            except ValueError:
                logger.warning(f"Invalid IP range in configuration: {range_str}")
        logger.info(f"Loaded {len(_allowed_networks)} IP ranges for access control")
    except json.JSONDecodeError:
        logger.error(
            "Invalid IP_RANGE JSON format - IP restriction disabled",
            error_code=ErrorCode.AUTH_UNEXPECTED.value,
        )

# JWKS cache with thread-safe locking, one entry per JWKS URI
_jwks_cache: dict[str, tuple[float, dict]] = {}
_jwks_lock: asyncio.Lock = asyncio.Lock()
JWKS_CACHE_TTL = 3600  # 1 hour


async def _fetch_jwks(uri: str) -> dict:
    """Fetch JWKS from a URI with caching (async-safe with lock)."""
    import time

    entry = _jwks_cache.get(uri)
    if entry and (time.time() - entry[0]) < JWKS_CACHE_TTL:
        return entry[1]

    # Slow path: acquire lock and fetch (prevents thundering herd)
    async with _jwks_lock:
        # Double-check after acquiring lock
        current_time = time.time()
        entry = _jwks_cache.get(uri)
        if entry and (current_time - entry[0]) < JWKS_CACHE_TTL:
            return entry[1]

        async with httpx.AsyncClient() as client:
            response = await client.get(uri, timeout=10.0)
            response.raise_for_status()
            jwks = response.json()
        _jwks_cache[uri] = (current_time, jwks)
        logger.debug(f"Refreshed JWKS from {uri}")
        return jwks


async def get_jwks() -> dict:
    """Fetch the primary JWKS from the identity provider."""
    return await _fetch_jwks(JWKS_URI)


async def get_agent_token_jwks() -> dict:
    """Fetch the agent token issuer JWKS. Has its own cache entry."""
    return await _fetch_jwks(AGENT_TOKEN.jwks_uri)


def get_signing_key(jwks: dict, kid: str):
    """Get signing key from JWKS by key ID."""
    for key in jwks.get("keys", []):
        if key.get("kid") == kid:
            return jwt.algorithms.RSAAlgorithm.from_jwk(key)
    raise ValueError(f"Unable to find signing key with kid: {kid}")


# ============================================================================
# Token Extraction & Validation
# ============================================================================

def _token_scopes(decoded: dict) -> list:
    """Return scopes from `scp` (list, custom auth servers) or `scope` (space-separated)."""
    scp = decoded.get("scp")
    if isinstance(scp, list):
        return [str(item) for item in scp]
    if isinstance(scp, str) and scp:
        return scp.split()
    scope = decoded.get("scope")
    return scope.split() if isinstance(scope, str) and scope else []


def _check_agent_token_claims(decoded: dict, scopes: list) -> None:
    """Require an allowed client id and the required scope on an agent token."""
    if decoded.get("cid") not in AGENT_TOKEN.client_ids:
        logger.warning("Agent token rejected: client id not allowed", cid=decoded.get("cid"))
        raise AuthenticationError("Invalid token")
    if AGENT_TOKEN.required_scope not in scopes:
        logger.warning("Agent token rejected: required scope missing")
        raise AuthenticationError("Invalid token")


def extract_token(authorization: str) -> str:
    """
    Extract Bearer token from Authorization header.
    
    Args:
        authorization: The Authorization header value
        
    Returns:
        The extracted JWT token
        
    Raises:
        ValueError: If the header format is invalid
    """
    if not authorization:
        raise ValueError('Missing Authorization header')
    
    # Simple and secure: just split on space
    # PyJWT handles all token validation (structure, encoding, signature)
    parts = authorization.split(' ', 1)
    if len(parts) != 2 or parts[0].lower() != 'bearer':
        raise ValueError('Invalid Authorization header format. Expected "Bearer <token>"')
    
    return parts[1]


def validate_ip(source_ip: Optional[str]) -> bool:
    """
    Validate if the source IP is within allowed ranges.
    Uses pre-parsed networks from module load for performance.
    
    Args:
        source_ip: The source IP address to validate
        
    Returns:
        True if IP is valid or no IP restriction is configured
    """
    # No IP restriction configured - allow all
    if not _allowed_networks:
        return True
    
    if not source_ip:
        logger.warning("No source IP provided, but IP_RANGE is configured")
        return False
    
    try:
        import ipaddress
        source = ipaddress.ip_address(source_ip)
        
        for network in _allowed_networks:
            if source in network:
                return True
        
        logger.warning(f"IP {source_ip} not in allowed ranges")
        return False
        
    except ValueError:
        logger.error(
            "Invalid source IP address",
            error_code=ErrorCode.AUTH_UNEXPECTED.value,
            source_ip=source_ip,
        )
        return False


# ============================================================================
# Authentication Handler
# ============================================================================

@auth.authenticate
async def authenticate(
    authorization: str,
    request: Optional[Any] = None,
    headers: Optional[dict] = None,
) -> dict:
    """
    Authenticate incoming requests using OAuth2/OIDC JWT tokens.

    Validates JWT tokens from any OIDC-compliant provider (Auth0, Okta, etc.).
    Studio access (via x-api-key) is handled by LangGraph's built-in auth
    when disable_studio_auth=false in langgraph.json.

    Args:
        authorization: The Authorization header value (Bearer token)
        request: Optional request object (for IP validation)
        headers: Optional headers dict

    Returns:
        Dict with 'identity' (user ID) and 'permissions' (scopes)

    Raises:
        AuthenticationError: If authentication fails (returns 401)
    """
    # No Authorization header provided
    # Note: Studio auth (x-api-key) is handled by LangGraph before this handler
    if not authorization:
        raise AuthenticationError("Missing Authorization header - provide Bearer token")
    
    try:
        # Extract source IP for validation (if available)
        # WARNING: X-Forwarded-For can be spoofed. Only trust it behind a known proxy.
        # In production, prefer request.client.host if running behind a trusted load balancer
        # that overwrites X-Forwarded-For, or configure your proxy to set a trusted header.
        source_ip = None
        if request and hasattr(request, 'client') and request.client:
            source_ip = request.client.host
        elif headers and 'x-forwarded-for' in headers:
            # Take leftmost IP (original client) from X-Forwarded-For header.
            # Format: "client, proxy1, proxy2" - [0] gives the original client IP.
            # Adjust based on your proxy/load balancer trust model.
            source_ip = headers['x-forwarded-for'].split(',')[0].strip()
        
        # Validate IP if configured
        if not validate_ip(source_ip):
            logger.warning(f"IP validation failed for {source_ip}")
            raise AuthenticationError("Access denied: IP not allowed")
        
        # Extract and validate token format
        token = extract_token(authorization)
        
        # Get unverified header to find key ID
        unverified_header = jwt.get_unverified_header(token)
        kid = unverified_header.get("kid")
        if not kid:
            raise AuthenticationError("Invalid token: missing 'kid' header")
        
        # The unverified iss only selects which trusted issuer to validate against.
        # Trust comes from that issuer's signature and claims check below.
        use_agent_token = False
        if AGENT_TOKEN:
            unverified_iss = jwt.decode(token, options={"verify_signature": False}).get("iss")
            use_agent_token = (
                isinstance(unverified_iss, str)
                and unverified_iss.rstrip("/") == AGENT_TOKEN.issuer
            )

        # Fetch JWKS and get signing key (async-safe)
        if use_agent_token:
            jwks = await get_agent_token_jwks()
        else:
            jwks = await get_jwks()
        signing_key = get_signing_key(jwks, kid)

        # Verify token with all standard claims
        decoded = jwt.decode(
            token,
            signing_key,
            algorithms=["RS256"],
            audience=AGENT_TOKEN.audience if use_agent_token else AUDIENCE,
            issuer=AGENT_TOKEN.issuer if use_agent_token else ISSUER,
            options={
                "verify_exp": True,     # Token not expired
                "verify_nbf": True,     # Token not used before valid time
                "verify_iat": True,     # Issued-at is present
                "verify_aud": True,     # Audience matches
                "verify_iss": True,     # Issuer matches
                "require": ["exp", "iat", "sub"],  # Required claims
            }
        )

        scopes = _token_scopes(decoded)
        if use_agent_token:
            _check_agent_token_claims(decoded, scopes)

        # Extract user info.
        # Prefer the Okta user id (uid) over sub. For Okta Org-AS access tokens
        # the `sub` claim is the user's email, while `uid` is the stable okta
        # user id (00u...). api/ keys thread ownership (metadata.user_sub) off
        # the okta id, so the agent MUST resolve to the same namespace or its
        # ownership checks and read/search filters never match api/-created
        # threads. Mirrors api/'s bearer adapter
        # (middleware/auth_adapters/okta_bearer_token.py: `uid or sub`).
        user_id = decoded.get("uid") or decoded.get("sub", "")

        logger.debug(f"Authenticated user: {user_id}...")

        return {
            "identity": user_id,
            "permissions": scopes,
            "raw_token": authorization,  # Full "Bearer <token>" - injected into context by @auth.on.runs.create
        }
        
    except AuthenticationError:
        # Re-raise AuthenticationError as-is (returns 401)
        raise
    except jwt.ExpiredSignatureError:
        logger.warning("Token has expired")
        raise AuthenticationError("Token has expired")
    except jwt.InvalidAudienceError:
        logger.warning("Invalid token audience")
        raise AuthenticationError("Invalid token audience")
    except jwt.InvalidIssuerError:
        logger.warning("Invalid token issuer")
        raise AuthenticationError("Invalid token issuer")
    except jwt.InvalidTokenError as e:
        # Log details server-side, but return generic message to client
        logger.warning("Invalid token", error_code=ErrorCode.AUTH_TOKEN_INVALID.value, error=str(e))
        raise AuthenticationError("Invalid token")
    except ValueError as e:
        # Log details server-side, but return generic message to client
        logger.warning("Token validation error", error_code=ErrorCode.AUTH_TOKEN_INVALID.value, error=str(e))
        raise AuthenticationError("Invalid token format")
    except Exception as e:
        # Log full details server-side for debugging
        logger.exception(
            "Authentication error",
            **error_log_fields(e, default_code=ErrorCode.AUTH_UNEXPECTED),
        )
        raise AuthenticationError("Authentication failed")


# ============================================================================
# Authorization Handlers (Restricted Access for Studio, Full Access for Authenticated Users)
# ============================================================================

# SDK compatibility: older langgraph-sdk builds may not expose auth.on.runs at runtime
# even if it appears in type hints. Prefer runs.create when available, otherwise fall back
# to threads.create_run.
if hasattr(auth.on, "runs") and hasattr(auth.on.runs, "create"):
    _on_run_create = auth.on.runs.create
else:
    _on_run_create = auth.on.threads.create_run


def _read_client_tags(thread_metadata: Any) -> tuple[str, str]:
    """Return normalized (client, traffic_type) from thread metadata.

    Never raises: anything unexpected yields the defaults, so tag reading can't
    break a run.
    """
    try:
        if hasattr(thread_metadata, "get"):
            return (
                normalize_client(thread_metadata.get("client")),
                normalize_traffic(thread_metadata.get("traffic_type")),
            )
    except Exception:
        pass
    return DEFAULT_CLIENT, DEFAULT_TRAFFIC


@_on_run_create
async def validate_thread_ownership_and_inject_token(ctx: Auth.types.AuthContext, value: Any) -> bool:
    """
    Validate thread ownership and inject Okta access token into Runtime[Context].

    Security: Ensures only the user who created a thread can use it (thread ownership validation).
    Convenience: Auto-injects access_token from Authorization header for MCP server calls.
    """
    if ctx.user is None:
        logger.warning("Auth hook called but ctx.user is None")
        return False

    # 1. Thread Ownership Validation
    # Validate that the caller's authenticated identity matches the thread owner.
    thread_id = value.get("thread_id")

    # Context is inside kwargs, not at top level — ensure it exists so the
    # graph always receives a context object, even an empty one.
    kwargs = value.setdefault("kwargs", {})
    kwargs.setdefault("context", {})

    # Client/traffic tags (advisory log labels, never used for authorization).
    # Read only from the thread's stored metadata below; defaults otherwise.
    thread_client = DEFAULT_CLIENT
    thread_traffic = DEFAULT_TRAFFIC

    # Use the caller's verified identity from the JWT (ctx.user), NOT
    # context.get("user_id") — that field is caller-supplied and used
    # downstream for personalization, not authorization. Trusting it here
    # would let any authenticated caller set it to another user's id and
    # sail past the ownership check below.
    caller_identity = get_user_identity(ctx.user)

    if caller_identity and not thread_id:
        # No thread_id supplied — the runtime will auto-create a fresh thread
        # for this run (e.g. client.runs.wait(thread_id=None, ...), as used by
        # the local smoke test / interactive chat scripts). Stamp ownership
        # now: this metadata dict is spread into the new thread's metadata,
        # so it's what scope_thread_read_search will later match against.
        value.setdefault("metadata", {})["user_sub"] = caller_identity

    if not thread_id:
        # The runtime auto-creates this run's thread from ``value["metadata"]``.
        # Callers that skip the BFF (which stamps the tags in create_thread)
        # would otherwise produce an untagged thread, so stamp the registry
        # values here. A caller-supplied tag is kept only if it is registered.
        # This run then reads the same values, so the stored thread and the
        # run's logs agree.
        new_thread_metadata = value.get("metadata")
        if not isinstance(new_thread_metadata, dict):
            new_thread_metadata = {}
            value["metadata"] = new_thread_metadata
        thread_client, thread_traffic = _read_client_tags(new_thread_metadata)
        new_thread_metadata["client"] = thread_client
        new_thread_metadata["traffic_type"] = thread_traffic

    elif thread_id and caller_identity:
        try:
            # Get LangGraph client to fetch thread metadata
            client = get_client()
            thread = await client.threads.get(thread_id=str(thread_id))

            # Check if thread has owner metadata (thread is a dict). "user_sub" is
            # the key api/'s create_thread actually stamps (ThreadMetadata.user_sub);
            # this must match that key or the check silently never fires.
            thread_metadata = thread.get("metadata") if isinstance(thread, dict) else getattr(thread, "metadata", None)
            thread_client, thread_traffic = _read_client_tags(thread_metadata)
            if thread_metadata and "user_sub" in thread_metadata:
                thread_owner = thread_metadata["user_sub"]

                # Validate ownership: caller's identity must match thread owner
                if thread_owner != caller_identity:
                    logger.warning(
                        f"Thread ownership violation: user {caller_identity} attempted to access thread {thread_id} owned by user {thread_owner}"
                    )
                    raise Auth.exceptions.HTTPException(
                        status_code=403,
                        detail="Access denied: You do not have permission to access this conversation thread"
                    )

                logger.debug(f"Thread ownership validated: user {caller_identity} owns thread {thread_id}")
            else:
                # Thread exists but has no user_sub metadata - backward compatibility for threads created before ownership enforcement
                logger.debug(f"Thread {thread_id} has no user_sub metadata - allowing access for backward compatibility")

        except Auth.exceptions.HTTPException:
            raise
        except Exception as e:
            # Only treat an explicit 404 as "thread doesn't exist yet"
            status_code = getattr(getattr(e, "response", None), "status_code", None)
            if status_code is None:
                status_code = getattr(e, "status_code", None)

            is_not_found = (
                status_code == 404
                or (status_code is None and ("not found" in str(e).lower() or "404" in str(e)))
            )

            if is_not_found:
                logger.debug(f"Thread {thread_id} does not exist, will be created with owner user {caller_identity}")
                value.setdefault("metadata", {})["user_sub"] = caller_identity
            else:
                logger.exception(
                    "Error validating thread ownership",
                    thread_id=thread_id,
                    **error_log_fields(e, default_code=ErrorCode.AUTH_UNEXPECTED),
                )
                raise Auth.exceptions.HTTPException(
                    status_code=503,
                    detail="Unable to validate conversation thread ownership"
                ) from e

    # The thread's stored traffic_type only says what the thread was created as.
    # The BFF also sends the current request's value as run metadata, which
    # differs when e.g. /eval runs on a thread created as organic. Non-organic
    # from either source wins, so eval/tester traffic never lands in organic
    # logs or traces, and a follow-up request that omits the header cannot
    # downgrade a non-organic thread. Normalized, advisory, never authorization.
    # ``client`` is different: it says who sent this turn, so a registered
    # per-run value replaces the thread's (e.g. a web follow-up on a thread
    # started in Slack). The thread's origin is still on its ``thread_created``
    # event in the BFF.
    run_metadata = value.get("metadata")
    if isinstance(run_metadata, dict):
        run_traffic = normalize_traffic(run_metadata.get("traffic_type"))
        if run_traffic != DEFAULT_TRAFFIC:
            thread_traffic = run_traffic
        run_client = normalize_client(run_metadata.get("client"))
        if run_client != DEFAULT_CLIENT:
            thread_client = run_client

    # Expose the tags as plain configurable keys so SetupNode can bind them to
    # the log context (and LangChain copies them into trace metadata). The
    # effective value always wins: a caller-supplied configurable value is
    # overwritten, so the tag can't be chosen per request through config.
    tag_configurable = kwargs.setdefault("config", {}).setdefault("configurable", {})
    tag_configurable["client"] = thread_client
    tag_configurable["traffic_type"] = thread_traffic

    # 2. Inject Access Token into config["configurable"] under a "__"-prefixed key.
    # LangChain/LangGraph copy plain configurable keys into LangSmith trace
    # metadata (and run metadata); only keys starting with "__" are excluded
    # (langchain_core.runnables.config / langgraph._internal._config). The key
    # MUST therefore be "__access_token" or the bearer token leaks into traces.
    # "__"-prefixed keys are still propagated to (sub)graph nodes, which read it
    # via config.get("configurable", {}).get("__access_token").
    raw_token = None
    if hasattr(ctx.user, "get"):
        raw_token = ctx.user.get("raw_token")
    elif hasattr(ctx.user, "raw_token"):
        raw_token = getattr(ctx.user, "raw_token", None)

    if raw_token:
        configurable = kwargs.setdefault("config", {}).setdefault("configurable", {})
        if "__access_token" not in configurable:
            configurable["__access_token"] = raw_token
            logger.debug("Injected access_token from Bearer header into run configurable")
    else:
        logger.warning("No Bearer token available - okta_bearer MCP auth will fail")
    return True


@auth.on.threads.create
async def authorize_thread_create(ctx: Auth.types.AuthContext, value: Any) -> bool:
    """
    Authorize thread creation and tag thread with owner user_sub.

    Studio users cannot create threads. For regular requests, stamp the
    caller's authenticated identity into metadata.user_sub — overriding any
    caller-supplied value, so it can't be spoofed — for every thread created
    via an explicit threads.create call (e.g. a direct SDK call from the
    local smoke test / interactive chat scripts, which pass no metadata at
    all). Without this, scope_thread_read_search below has nothing to match
    against and the thread's own creator can't read it back.
    """
    if ctx.user is None:
        return False
    if is_studio_user(ctx.user):
        logger.debug("StudioUser denied: threads.create")
        return False

    value.setdefault("metadata", {})["user_sub"] = get_user_identity(ctx.user)
    logger.debug("Thread creation authorized")

    return True


@auth.on.threads.update
async def authorize_thread_update(ctx: Auth.types.AuthContext, value: Any) -> bool:
    """Studio users cannot update threads."""
    if ctx.user is None:
        return False
    if is_studio_user(ctx.user):
        logger.debug(f"StudioUser denied: threads.update")
        return False
    return True


@auth.on.threads.delete
async def authorize_thread_delete(ctx: Auth.types.AuthContext, value: Any) -> bool:
    """Studio users cannot delete threads."""
    if ctx.user is None:
        return False
    if is_studio_user(ctx.user):
        logger.debug(f"StudioUser denied: threads.delete")
        return False
    return True


def _assistant_metadata(value: Any) -> dict:
    """Return value["metadata"] as a dict, replacing a missing/None one in place."""
    metadata = value.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
        value["metadata"] = metadata
    return metadata


def _stamp_assistant_owner(value: Any, identity: str) -> None:
    """Pin metadata.owner to the caller and drop any caller-supplied created_by.

    created_by="system" marks the deployment's own assistants: the read filters
    below show them to everyone, and the runtime skips its per-run assistants.read
    check for them. A user must not be able to claim that marker for their own
    assistant, on create or via an update (which merges metadata).
    """
    metadata = _assistant_metadata(value)
    metadata["owner"] = identity
    metadata.pop("created_by", None)


@auth.on.assistants.create
async def authorize_assistant_create(ctx: Auth.types.AuthContext, value: Any) -> bool:
    """
    Authorize assistant creation and tag the assistant with its owner.

    Stamps the caller's identity into metadata.owner, overriding any
    caller-supplied value so it can't be spoofed. assistants.update/delete
    below only let that owner through, so system assistants (the graph's
    default assistant, created by the deployment with no owner) can't be
    modified by any user.
    """
    if ctx.user is None:
        return False
    if is_studio_user(ctx.user):
        return True

    _stamp_assistant_owner(value, get_user_identity(ctx.user))
    logger.debug("Assistant creation authorized")
    return True


@auth.on.assistants.update
async def authorize_assistant_update(ctx: Auth.types.AuthContext, value: Any) -> Any:
    """Only an assistant's owner may update it; ownership itself can't be reassigned."""
    if ctx.user is None:
        return False
    if is_studio_user(ctx.user):
        return True

    identity = get_user_identity(ctx.user)
    _stamp_assistant_owner(value, identity)
    return {"owner": identity}


@auth.on.assistants.delete
async def authorize_assistant_delete(ctx: Auth.types.AuthContext, value: Any) -> Any:
    """Only an assistant's owner may delete it."""
    if ctx.user is None:
        return False
    if is_studio_user(ctx.user):
        return True
    return {"owner": get_user_identity(ctx.user)}


def _assistant_visibility_filter(identity: str) -> dict:
    """Assistants a user may read: the deployment's own (system) ones and their own."""
    return {"$or": [{"created_by": "system"}, {"owner": identity}]}


@auth.on.assistants.read
async def authorize_assistant_read(ctx: Auth.types.AuthContext, value: Any) -> Any:
    """
    Scope assistant reads to system assistants and the caller's own.

    Also applied by the runtime when a run is created against a non-system
    assistant, so a user can't run against someone else's assistant either.
    Assistants with no owner and no system marker (created before ownership
    was stamped) are visible only to LangGraph Studio debug users.
    """
    if ctx.user is None:
        return False
    if is_studio_user(ctx.user):
        return True
    return _assistant_visibility_filter(get_user_identity(ctx.user))


@auth.on.assistants.search
async def authorize_assistant_search(ctx: Auth.types.AuthContext, value: Any) -> Any:
    """Scope assistant searches to system assistants and the caller's own."""
    if ctx.user is None:
        return False
    if is_studio_user(ctx.user):
        return True
    return _assistant_visibility_filter(get_user_identity(ctx.user))


@auth.on.crons
async def authorize_crons(ctx: Auth.types.AuthContext, value: Any) -> bool:
    """
    No end user may manage scheduled runs.

    Nothing in this repo creates crons, and a cron-triggered run bypasses the
    per-request token injection in validate_thread_ownership_and_inject_token.
    Only LangGraph Studio (debugging) is allowed.
    """
    if ctx.user is None:
        return False
    if is_studio_user(ctx.user):
        return True
    logger.warning(f"Denied {ctx.resource}.{ctx.action} for user={get_user_identity(ctx.user)}")
    return False


@auth.on.store
async def authorize_store(ctx: Auth.types.AuthContext, value: Any) -> bool:
    """
    No end user may use the deployment's shared key-value store.

    The agent doesn't use it today, and it isn't namespaced per user, so any
    caller could read or overwrite another user's entries. Only LangGraph
    Studio (debugging) is allowed.
    """
    if ctx.user is None:
        return False
    if is_studio_user(ctx.user):
        return True
    logger.warning(f"Denied {ctx.resource}.{ctx.action} for user={get_user_identity(ctx.user)}")
    return False


def get_user_identity(user) -> str:
    """Safely get user identity from user object (handles both object and dict patterns)."""
    if user is None:
        return "unknown"
    # Try object attribute first
    if hasattr(user, 'identity'):
        return getattr(user, 'identity', 'unknown')
    # Try dict-like access
    if hasattr(user, 'get'):
        return user.get('identity', 'unknown')
    return "unknown"


@auth.on.threads
async def scope_thread_read_search(ctx: Auth.types.AuthContext, value: Any) -> Any:
    """
    Scope thread/run reads and searches to the caller's own conversations.

    Per the SDK's handler resolution order, an exact resource+action handler
    (threads.create, .update, .delete, create_run above) always takes
    precedence over this resource-level handler, so this only ever fires for
    threads.read and threads.search — which also cover reading/searching a
    specific run nested under a thread. Returning a FilterType scopes the
    underlying query itself, so a caller can never see or read another user's
    conversation even if they guess or enumerate a thread id.
    """
    if ctx.user is None:
        logger.warning(f"Unauthorized thread read/search attempt: {ctx.resource}.{ctx.action}")
        return False
    if is_studio_user(ctx.user):
        # Preserve existing Studio debugging access (see authorize_default).
        return True
    return {"user_sub": get_user_identity(ctx.user)}


@auth.on
async def authorize_default(ctx: Auth.types.AuthContext, value: Any) -> bool:
    """
    Default authorization handler for all authenticated users.
    
    StudioUser has restricted access - blocked from operations that would
    create or modify user data (threads, runs). This prevents Studio from
    being used to interact with the agent on behalf of real users.
    
    Note: auth.on.runs is not available in langgraph-sdk, so we handle
    runs.create here. Use auth.on.threads.create_run when SDK supports it.
    
    StudioUser BLOCKED:
    - threads.create ❌ (handled by dedicated handler above)
    - threads.update ❌ (handled by dedicated handler above)
    - threads.delete ❌ (handled by dedicated handler above)
    - runs.create ❌ (handled here - prevents chatting with agent)
    
    StudioUser ALLOWED (for debugging/monitoring in LangGraph Studio):
    - threads.read, runs.read, assistants.*, crons.*, store.*

    Resource-level handlers above override this default for assistants
    (owner-scoped reads and writes), crons and store (denied to end users).

    Note: "StudioUser" means a caller authenticated by LangGraph Studio's own
    x-api-key flow. It does NOT cover users of the Studio web app, who are
    ordinary Okta users and reach this deployment through Studio's API proxy.
    Don't treat this default as safe for them: anything they must not do needs
    its own resource-level handler.
    """
    if ctx.user is None:
        logger.warning(f"Unauthorized access attempt to {ctx.resource}.{ctx.action}")
        return False
    
    # Block StudioUser from creating runs (chatting with agent)
    if is_studio_user(ctx.user):
        if ctx.resource == "runs" and ctx.action == "create":
            logger.debug(f"StudioUser denied: runs.create")
            return False
        # Allow other actions for StudioUser (debugging via Studio UI)
    
    user_id = get_user_identity(ctx.user)
    logger.debug(f"Authorized: user={user_id} resource={ctx.resource} action={ctx.action}")
    return True

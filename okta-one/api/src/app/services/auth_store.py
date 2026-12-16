"""Centralized auth persistence and token storage.

Data classification: Okta Restricted — Okta Data Classification and Handling
Standard. The Redis-backed stores in this module hold secrets and session
material: Fernet-encrypted Okta access/refresh tokens (OktaTokenStore),
connector-token refs (TokenStore), OAuth PKCE state (OAuthStateStore), Slack
account-link intents (SlackLinkStore), and per-user auth records (UserStore).
API keys / OAuth tokens / session tokens are canonical Restricted examples, so
all of this material is Restricted.
"""

from __future__ import annotations

import asyncio
import json
import random
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import redis
from observability import get_logger
from redis.exceptions import RedisError, WatchError

from app.core.crypto import decrypt_token, encrypt_token

if TYPE_CHECKING:
    from redis.asyncio import Redis as AsyncRedis

    from app.core.config import Settings
    from app.services.okta_auth import OktaAuth

logger = get_logger(__name__)

USER_PREFIX = "okta1:user:"
KEY_PREFIX = "okta1:tokens:"
USERTOKEN_PREFIX = "okta1:usertoken:"
AUTH_STATE_PREFIX = "okta1:authstate:"
SLACK_LINK_PREFIX = "okta1:slack:link:"

# Long enough to walk through Okta SSO (possibly with MFA), short enough that a
# leaked link URL is not useful for long.
SLACK_LINK_TTL = 900

# Bound for optimistic-lock retries in UserStore.merge. Each retry means that
# another writer changed the record between WATCH and EXEC. The jittered
# backoff spreads out a burst of writers so that each one can commit.
USER_MERGE_MAX_ATTEMPTS = 10
USER_MERGE_BACKOFF_SECONDS = 0.005


class UserStoreUnavailableError(Exception):
    """Raised when Redis cannot serve user records."""


class RefreshTokenInvalidError(Exception):
    """Raised when the user must re-login to recover auth state."""


class RefreshTemporarilyFailedError(RefreshTokenInvalidError):
    """The refresh failed for a reason that does not prove the refresh token is
    dead: Okta was unreachable, answered 5xx, or sent an unusable response.

    A subclass, so request paths still answer 401 for it; callers that must not
    discard a record over a transient failure (the agent-login callback) catch
    it first.
    """


class TokenStoreUnavailableError(Exception):
    """Raised when Redis cannot serve token-related operations."""


class UserStore:
    """Redis-backed store for long-lived per-user auth records."""

    def __init__(self, async_redis: AsyncRedis, settings: Settings) -> None:
        self._redis = async_redis
        self._ttl = settings.user_record_ttl_seconds

    async def get(self, user_sub: str) -> dict | None:
        """Return a user record or None when missing/corrupt."""
        if not user_sub:
            return None
        try:
            raw = await self._redis.get(f"{USER_PREFIX}{user_sub}")
        except RedisError as exc:
            logger.exception("Redis unavailable while reading user record", user_sub=user_sub[:8], error=str(exc))
            raise UserStoreUnavailableError("Could not read user record") from exc
        if not raw:
            return None
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            logger.error("User record is corrupt", user_sub=user_sub[:8])
            return None
        if not isinstance(parsed, dict):
            logger.error(
                "User record has unexpected JSON type",
                user_sub=user_sub[:8],
                json_type=type(parsed).__name__,
            )
            return None
        return parsed

    async def upsert(self, user_sub: str, data: dict) -> None:
        """Write a complete user record and reset its sliding TTL."""
        if not user_sub:
            raise ValueError("user_sub must be non-empty")
        try:
            await self._redis.setex(f"{USER_PREFIX}{user_sub}", self._ttl, json.dumps(data))
        except RedisError as exc:
            logger.exception("Redis unavailable while writing user record", user_sub=user_sub[:8], error=str(exc))
            raise UserStoreUnavailableError("Could not write user record") from exc

    async def merge(self, user_sub: str, fields: dict[str, Any]) -> bool:
        """Write only the given top-level fields into an existing user record.

        The method reads the record inside a WATCH/MULTI/EXEC transaction, so
        keys that other writers change stay intact. It retries when another
        writer changes the record before EXEC, and resets the sliding TTL.

        Return False when the record is missing (for example, after a logout)
        or corrupt. The method does not recreate or overwrite such a record.
        """
        if not user_sub:
            raise ValueError("user_sub must be non-empty")
        key = f"{USER_PREFIX}{user_sub}"
        try:
            for attempt in range(USER_MERGE_MAX_ATTEMPTS):
                if attempt:
                    await asyncio.sleep(random.uniform(0, USER_MERGE_BACKOFF_SECONDS * attempt))  # noqa: S311
                async with self._redis.pipeline(transaction=True) as pipe:
                    try:
                        await pipe.watch(key)
                        raw = await pipe.get(key)
                        if not raw:
                            return False
                        try:
                            record = json.loads(raw)
                        except json.JSONDecodeError:
                            logger.error("User record is corrupt; merge skipped", user_sub=user_sub[:8])
                            return False
                        if not isinstance(record, dict):
                            logger.error(
                                "User record has unexpected JSON type; merge skipped",
                                user_sub=user_sub[:8],
                                json_type=type(record).__name__,
                            )
                            return False
                        record.update(fields)
                        pipe.multi()  # type: ignore[no-untyped-call]
                        pipe.setex(key, self._ttl, json.dumps(record))
                        await pipe.execute()
                        return True
                    except WatchError:
                        logger.info("User record changed during merge; retry", user_sub=user_sub[:8])
        except RedisError as exc:
            logger.exception("Redis unavailable while merging user record", user_sub=user_sub[:8], error=str(exc))
            raise UserStoreUnavailableError("Could not write user record") from exc
        logger.error(
            "User record merge failed after retries",
            user_sub=user_sub[:8],
            attempts=USER_MERGE_MAX_ATTEMPTS,
        )
        raise UserStoreUnavailableError("Could not write user record after retries")

    async def delete(self, user_sub: str) -> None:
        """Delete a user's persisted auth record."""
        if not user_sub:
            return
        try:
            await self._redis.delete(f"{USER_PREFIX}{user_sub}")
        except RedisError as exc:
            logger.exception("Redis unavailable while deleting user record", user_sub=user_sub[:8], error=str(exc))
            raise UserStoreUnavailableError("Could not delete user record") from exc

    async def touch(self, user_sub: str) -> None:
        """Slide the user record TTL on authenticated activity."""
        if not user_sub:
            return
        try:
            await self._redis.expire(f"{USER_PREFIX}{user_sub}", self._ttl)
        except RedisError as exc:
            logger.exception("Redis unavailable while touching user record", user_sub=user_sub[:8], error=str(exc))
            raise UserStoreUnavailableError("Could not touch user record") from exc


class TokenStore:
    """Redis-backed ephemeral connector token store."""

    def __init__(self, redis_client: redis.Redis, *, ttl: int = 900) -> None:
        self._redis = redis_client
        self._default_ttl = ttl

    def store_tokens(
        self,
        tokens: dict[str, str | None],
        user_sub: str,
        ttl: int | None = None,
    ) -> str:
        """Store connector tokens and return an opaque ref_id."""
        ref_id = str(uuid.uuid4())
        key = f"{KEY_PREFIX}{ref_id}"
        expiry = ttl or self._default_ttl

        active_tokens = {k: v for k, v in tokens.items() if v}
        if not active_tokens:
            logger.warning("no_active_tokens_to_store")
            return ref_id

        payload = {"tokens": active_tokens, "user_sub": user_sub}
        self._redis.setex(name=key, time=expiry, value=json.dumps(payload))

        logger.info(
            "tokens_stored",
            count=len(active_tokens),
            ref_id=ref_id[:8],
            ttl=expiry,
            user_sub=user_sub[:8],
        )
        return ref_id

    def _load_payload(self, ref_id: str) -> dict[str, Any] | None:
        """Return the raw stored payload for a ref_id."""
        raw = self._redis.get(f"{KEY_PREFIX}{ref_id}")
        if not raw:
            logger.warning("token_ref_not_found", ref_id=ref_id[:8])
            return None

        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.error("corrupt_token_payload", ref_id=ref_id[:8], error=str(exc))
            return None

        if not isinstance(payload, dict):
            logger.error(
                "corrupt_token_payload",
                ref_id=ref_id[:8],
                json_type=type(payload).__name__,
            )
            return None
        return payload

    def resolve_tokens(self, ref_id: str) -> dict[str, str] | None:
        """Resolve a ref_id back to stored connector tokens."""
        payload = self._load_payload(ref_id)
        if payload is None:
            return None

        tokens = payload.get("tokens", {})
        if not isinstance(tokens, dict):
            logger.error(
                "corrupt_token_payload",
                ref_id=ref_id[:8],
                reason="tokens_missing_or_invalid",
            )
            return None

        resolved = {
            connector_id: token
            for connector_id, token in tokens.items()
            if isinstance(connector_id, str) and isinstance(token, str)
        }
        logger.info("tokens_resolved", ref_id=ref_id[:8], count=len(resolved))
        return resolved

    def resolve_with_owner(self, ref_id: str) -> tuple[dict[str, str], str] | None:
        """Resolve a ref_id into connector tokens plus the owning user_sub."""
        payload = self._load_payload(ref_id)
        if payload is None:
            return None

        tokens = payload.get("tokens", {})
        owner_sub = payload.get("user_sub")
        if not isinstance(tokens, dict) or not isinstance(owner_sub, str) or not owner_sub:
            logger.error(
                "corrupt_token_payload",
                ref_id=ref_id[:8],
                reason="owner_or_tokens_invalid",
            )
            return None

        resolved = {
            connector_id: token
            for connector_id, token in tokens.items()
            if isinstance(connector_id, str) and isinstance(token, str)
        }
        logger.info(
            "tokens_resolved_with_owner",
            ref_id=ref_id[:8],
            count=len(resolved),
            user_sub=owner_sub[:8],
        )
        return resolved, owner_sub

    def resolve_token(self, ref_id: str, connector_id: str) -> str | None:
        """Resolve a single connector token from a ref_id."""
        tokens = self.resolve_tokens(ref_id)
        if not tokens:
            return None
        return tokens.get(connector_id)

    def is_valid(self, ref_id: str) -> bool:
        """Check whether a ref_id still exists in Redis."""
        return self._redis.exists(f"{KEY_PREFIX}{ref_id}") > 0

    def ttl(self, ref_id: str) -> int | None:
        """Return seconds remaining until the ref_id expires."""
        remaining = self._redis.ttl(f"{KEY_PREFIX}{ref_id}")
        if remaining is None or remaining < 0:
            return None
        return int(remaining)

    def revoke(self, ref_id: str) -> bool:
        """Immediately delete a stored token set."""
        deleted = self._redis.delete(f"{KEY_PREFIX}{ref_id}")
        if deleted:
            logger.info("token_revoked", ref_id=ref_id[:8])
        return bool(deleted)

    def refresh(
        self,
        ref_id: str,
        tokens: dict[str, str | None],
        user_sub: str,
        ttl: int | None = None,
    ) -> str:
        """Replace the tokens under an existing ref_id."""
        expiry = ttl or self._default_ttl
        active_tokens = {k: v for k, v in tokens.items() if v}
        payload = {"tokens": active_tokens, "user_sub": user_sub}
        self._redis.setex(name=f"{KEY_PREFIX}{ref_id}", time=expiry, value=json.dumps(payload))
        logger.info("token_refreshed", ref_id=ref_id[:8], count=len(active_tokens))
        return ref_id

    def ping(self) -> bool:
        """Health check — verify Redis is reachable."""
        try:
            return self._redis.ping()
        except redis.ConnectionError:
            return False


class OktaTokenStore:
    """Async Redis-backed store for the Okta user access token."""

    def __init__(
        self,
        async_redis: AsyncRedis,
        settings: Settings,
        user_store: UserStore | None = None,
    ) -> None:
        self._redis = async_redis
        self._settings = settings
        self._token_secret = settings.token_secret
        self._refresh_buffer = settings.access_token_refresh_buffer_seconds
        self._user_store = user_store or UserStore(async_redis, settings)

    async def store(
        self,
        user_sub: str,
        access_token: str,
        expires_in: int,
    ) -> None:
        """Encrypt and persist an access_token. Redis TTL matches expires_in."""
        if not access_token:
            logger.error("Refusing to store empty access_token", user_sub=user_sub[:8])
            raise ValueError("access_token must be non-empty")
        if expires_in <= 0:
            logger.error(
                "Refusing to store access_token with non-positive expires_in",
                user_sub=user_sub[:8],
                expires_in=expires_in,
            )
            raise ValueError("expires_in must be positive")

        try:
            encrypted = encrypt_token(access_token, self._token_secret)
        except Exception as exc:
            logger.exception(
                "Failed to encrypt access_token before storing",
                user_sub=user_sub[:8],
                error=str(exc),
            )
            raise

        expires_at = int(time.time()) + int(expires_in)
        payload = {"access_token": encrypted, "expires_at": expires_at}

        try:
            await self._redis.setex(f"{USERTOKEN_PREFIX}{user_sub}", int(expires_in), json.dumps(payload))
        except RedisError as exc:
            logger.exception(
                "Redis unavailable while storing access_token",
                user_sub=user_sub[:8],
                error=str(exc),
            )
            raise TokenStoreUnavailableError("Could not persist access_token to Redis") from exc

        logger.info("Stored Okta access token", user_sub=user_sub[:8], expires_in=expires_in)

    async def get(self, user_sub: str) -> dict | None:
        """Return a decrypted Okta access token payload or None."""
        try:
            raw = await self._redis.get(f"{USERTOKEN_PREFIX}{user_sub}")
        except RedisError as exc:
            logger.exception(
                "Redis unavailable while reading access_token",
                user_sub=user_sub[:8],
                error=str(exc),
            )
            raise TokenStoreUnavailableError("Could not read access_token from Redis") from exc

        if not raw:
            logger.debug("No access_token found in Redis", user_sub=user_sub[:8])
            return None

        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.error(
                "Access token payload in Redis is not valid JSON — treating as absent",
                user_sub=user_sub[:8],
                error=str(exc),
            )
            return None

        encrypted = payload.get("access_token")
        if not encrypted:
            logger.error("Access token payload is missing the access_token field", user_sub=user_sub[:8])
            return None

        try:
            plaintext = decrypt_token(encrypted, self._token_secret)
        except ValueError as exc:
            logger.error(
                "Failed to decrypt stored access_token — treating as absent",
                user_sub=user_sub[:8],
                error=str(exc),
            )
            return None

        expires_at = payload.get("expires_at")
        try:
            expires_at_int = int(expires_at)
        except (TypeError, ValueError):
            logger.error(
                "Access token payload has non-integer expires_at — treating as absent",
                user_sub=user_sub[:8],
                expires_at=expires_at,
            )
            return None

        return {"access_token": plaintext, "expires_at": expires_at_int}

    async def delete(self, user_sub: str) -> None:
        """Remove the access_token entry for a user."""
        try:
            await self._redis.delete(f"{USERTOKEN_PREFIX}{user_sub}")
            logger.info("Deleted Okta access token", user_sub=user_sub[:8])
        except RedisError as exc:
            logger.warning(
                "Redis error while deleting access_token — key will expire on TTL",
                user_sub=user_sub[:8],
                error=str(exc),
            )

    def _needs_refresh(self, payload: dict) -> bool:
        """True if already expired or within the refresh buffer window."""
        return payload["expires_at"] <= (int(time.time()) + self._refresh_buffer)

    async def ensure_fresh(
        self,
        user_sub: str,
        user_record: dict,
        okta_auth: OktaAuth,
    ) -> str:
        """Return a valid access_token, refreshing if needed."""
        current = await self.get(user_sub)
        if current and not self._needs_refresh(current):
            await self._touch_user(user_sub)
            return current["access_token"]

        encrypted_refresh = user_record.get("refresh_token")
        if not encrypted_refresh:
            logger.warning("No refresh_token in user record — cannot refresh access_token", user_sub=user_sub[:8])
            raise RefreshTokenInvalidError("User record has no refresh_token — re-login required")

        return await self._do_refresh(
            user_sub=user_sub,
            user_record=user_record,
            encrypted_refresh_token=encrypted_refresh,
            okta_auth=okta_auth,
        )

    async def _do_refresh(
        self,
        user_sub: str,
        user_record: dict,
        encrypted_refresh_token: str,
        okta_auth: OktaAuth,
    ) -> str:
        try:
            refresh_token = decrypt_token(encrypted_refresh_token, self._token_secret)
        except ValueError as exc:
            logger.error(
                "Failed to decrypt refresh_token from user record — re-login required",
                user_sub=user_sub[:8],
                error=str(exc),
            )
            raise RefreshTokenInvalidError("Session refresh_token could not be decrypted") from exc

        try:
            token_response = await okta_auth.refresh_access_token(refresh_token)
        except Exception as exc:
            logger.exception(
                "Unexpected error calling Okta refresh endpoint",
                user_sub=user_sub[:8],
                error=str(exc),
            )
            raise RefreshTemporarilyFailedError("Unexpected error during Okta refresh") from exc

        if not token_response:
            logger.warning("Okta rejected refresh_token — re-login required", user_sub=user_sub[:8])
            raise RefreshTokenInvalidError("Okta rejected the refresh_token (revoked or expired)")

        new_access_token = token_response.get("access_token")
        expires_in_raw = token_response.get("expires_in", 0)
        new_refresh_token = token_response.get("refresh_token")
        new_id_token = token_response.get("id_token")

        try:
            expires_in = int(expires_in_raw)
        except (TypeError, ValueError):
            expires_in = 0

        if not new_access_token or expires_in <= 0:
            logger.error(
                "Okta refresh response missing access_token or has non-positive expires_in",
                user_sub=user_sub[:8],
                has_access_token=bool(new_access_token),
                expires_in=expires_in,
            )
            raise RefreshTemporarilyFailedError("Okta refresh returned no access_token or non-positive expires_in")

        await self.store(user_sub, new_access_token, expires_in)

        rotated: dict[str, str] = {}
        if new_id_token:
            try:
                rotated["id_token"] = encrypt_token(new_id_token, self._token_secret)
            except Exception as exc:
                logger.warning(
                    "Failed to encrypt refreshed id_token — id_token not updated in user record",
                    user_sub=user_sub[:8],
                    error=str(exc),
                )

        if new_refresh_token:
            try:
                rotated["refresh_token"] = encrypt_token(new_refresh_token, self._token_secret)
            except Exception as exc:
                logger.warning(
                    "Failed to encrypt rotated refresh_token",
                    user_sub=user_sub[:8],
                    error=str(exc),
                )

        if rotated:
            user_record.update(rotated)
            await self._persist_user(user_sub, rotated)
        else:
            await self._touch_user(user_sub)

        logger.info(
            "Refreshed Okta access token",
            user_sub=user_sub[:8],
            expires_in=expires_in,
            rotated=bool(rotated),
        )
        return new_access_token

    async def _persist_user(self, user_sub: str, rotated: dict[str, str]) -> None:
        try:
            merged = await self._user_store.merge(user_sub, rotated)
        except UserStoreUnavailableError as exc:
            logger.exception(
                "Redis unavailable while persisting user record after refresh rotation",
                user_sub=user_sub[:8],
                error=str(exc),
            )
            raise TokenStoreUnavailableError("Could not persist user record to Redis") from exc
        if not merged:
            logger.info("Rotated tokens not persisted; user record was deleted", user_sub=user_sub[:8])

    async def _touch_user(self, user_sub: str) -> None:
        try:
            await self._user_store.touch(user_sub)
        except UserStoreUnavailableError as exc:
            raise TokenStoreUnavailableError("Could not touch user record") from exc


class OAuthStateStore:
    """Redis-backed short-lived storage for OAuth PKCE state."""

    def __init__(self, redis_client: redis.Redis) -> None:
        self._redis = redis_client

    def store(self, auth_state: dict[str, Any], ttl_seconds: int = 600) -> None:
        """Persist a generated OAuth auth_state by its opaque state token."""
        state = auth_state.get("state")
        if not isinstance(state, str) or not state:
            raise ValueError("auth_state must include a non-empty state value")
        self._redis.setex(f"{AUTH_STATE_PREFIX}{state}", ttl_seconds, json.dumps(auth_state))

    def pop(self, state: str) -> dict[str, Any] | None:
        """Return and delete a stored OAuth auth_state."""
        key = f"{AUTH_STATE_PREFIX}{state}"
        raw = self._redis.get(key)
        if not raw:
            return None
        self._redis.delete(key)
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None


class SlackLinkStore:
    """Redis-backed single-use tokens for the Slack → Okta account-link flow.

    The token is an opaque random id, not a signed payload: the Slack ids stay
    server-side, so nothing user-supplied is trusted and there is no signature to
    verify. Single-use — popped on redemption to stop link replay.
    """

    def __init__(self, redis_client: redis.Redis) -> None:
        self._redis = redis_client

    def create(
        self,
        *,
        enterprise_id: str,
        slack_user_id: str,
        channel_id: str,
        thread_ts: str,
    ) -> str:
        """Store a pending link intent and return its token."""
        token = secrets.token_urlsafe(32)
        payload = {
            "enterprise_id": enterprise_id,
            "slack_user_id": slack_user_id,
            "channel_id": channel_id,
            "thread_ts": thread_ts,
        }
        self._redis.setex(
            f"{SLACK_LINK_PREFIX}{token}", SLACK_LINK_TTL, json.dumps(payload),
        )
        logger.info("Slack link token issued", slack_user=slack_user_id[:12])
        return token

    def pop(self, token: str) -> dict[str, Any] | None:
        """Redeem a link token. None when unknown, expired, or already used.

        GETDEL, not GET-then-DELETE: the read and the delete must be one atomic
        step or two concurrent redemptions could both see the payload and bind the
        same Slack account to two Okta identities.
        """
        if not token:
            return None
        raw = self._redis.getdel(f"{SLACK_LINK_PREFIX}{token}")
        if not raw:
            return None
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None


@dataclass(slots=True)
class AuthStore:
    """Aggregate auth persistence behind one explicit root service."""

    users: UserStore
    connector_refs: TokenStore
    okta_tokens: OktaTokenStore
    oauth_states: OAuthStateStore
    slack_links: SlackLinkStore


def build_auth_store(
    redis_client: redis.Redis,
    async_redis: AsyncRedis,
    settings: Settings,
) -> AuthStore:
    """Construct the centralized auth storage root."""
    users = UserStore(async_redis, settings)
    return AuthStore(
        users=users,
        connector_refs=TokenStore(redis_client, ttl=settings.token_ttl_seconds),
        okta_tokens=OktaTokenStore(async_redis, settings, users),
        oauth_states=OAuthStateStore(redis_client),
        slack_links=SlackLinkStore(redis_client),
    )

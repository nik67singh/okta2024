"""Okta AI Agent Directory user delegation and category-token broker."""

from __future__ import annotations

import asyncio
import time
import urllib.parse
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import httpx
import jwt
from jwt import PyJWKClient
from observability import get_logger

from app.core.crypto import decrypt_token, encrypt_token
from app.services.sts_token_exchange import (
    ACCESS_TOKEN_SUBJECT_TYPE,
    STSClient,
    sign_client_assertion,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from app.core.config import Settings
    from app.services.auth_store import UserStore

logger = get_logger(__name__)

TOKEN_EXCHANGE_GRANT = "urn:ietf:params:oauth:grant-type:token-exchange"
JWT_BEARER_GRANT = "urn:ietf:params:oauth:grant-type:jwt-bearer"
ID_TOKEN_TYPE = "urn:ietf:params:oauth:token-type:id_token"
ACCESS_TOKEN_TYPE = ACCESS_TOKEN_SUBJECT_TYPE
ID_JAG_TOKEN_TYPE = "urn:ietf:params:oauth:token-type:id-jag"
CLIENT_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
CATEGORY_TOKEN_CACHE_SECONDS = 60
# Backoff for re-reads of the user record after a lost refresh race. The total
# (about 1.5 s) is the maximum delay before a revoked refresh token fails closed.
REFRESH_RACE_POLL_DELAYS_SECONDS = (0.05, 0.1, 0.2, 0.4, 0.8)


class AgentDelegationError(RuntimeError):
    """A Dex bootstrap, refresh, or category exchange failed closed."""

    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class CategoryGrant:
    resource: str
    scope: str


def resolve_category_grant(category_name: str, settings: Settings) -> CategoryGrant:
    raw = settings.okta_agent_categories.get(category_name)
    if not isinstance(raw, dict):
        raise AgentDelegationError(
            f"Category agent '{category_name}' is not configured",
            status_code=400,
        )
    resource = str(raw.get("resource", "")).strip()
    scope = str(raw.get("scope", "")).strip()
    if not resource or not scope:
        raise AgentDelegationError(
            f"Category agent '{category_name}' has incomplete configuration",
            status_code=503,
        )
    return CategoryGrant(resource=resource, scope=scope)


def build_id_jag_request(
    *,
    subject_token: str,
    client_assertion: str,
    custom_as_issuer: str,
    grant: CategoryGrant,
    subject_token_type: str = ID_TOKEN_TYPE,
) -> dict[str, str]:
    request = {
        "grant_type": TOKEN_EXCHANGE_GRANT,
        "subject_token": subject_token,
        "subject_token_type": subject_token_type,
        "requested_token_type": ID_JAG_TOKEN_TYPE,
        "audience": custom_as_issuer,
        "scope": grant.scope,
        "client_assertion_type": CLIENT_ASSERTION_TYPE,
        "client_assertion": client_assertion,
    }
    # Okta rejects ``resource`` for a connection to the custom AS itself
    # (invalid_target). That connection's resource is the AS audience.
    if grant.resource:
        request["resource"] = grant.resource
    return request


def build_id_jag_redemption_request(
    *,
    id_jag: str,
    client_assertion: str,
) -> dict[str, str]:
    # Okta requires scope to be inherited from the ID-JAG. Supplying scope on
    # this grant produces invalid_request, even when the value is identical.
    return {
        "grant_type": JWT_BEARER_GRANT,
        "assertion": id_jag,
        "client_assertion_type": CLIENT_ASSERTION_TYPE,
        "client_assertion": client_assertion,
    }


def _scopes(claims: dict[str, Any]) -> set[str]:
    raw = claims.get("scp", claims.get("scope", []))
    if isinstance(raw, str):
        return set(raw.split())
    if isinstance(raw, list):
        return {str(value) for value in raw}
    return set()


def _actor_subjects(actor: Any) -> set[str]:
    if not isinstance(actor, dict):
        return set()
    current = {str(actor["sub"])} if actor.get("sub") else set()
    return current | _actor_subjects(actor.get("act"))


def validate_category_claims(
    *,
    claims: dict[str, Any],
    grant: CategoryGrant,
    user: dict[str, Any],
    dex_client_id: str,
) -> None:
    expected_subjects = {
        str(user[key]).casefold()
        for key in ("sub", "email", "preferred_username")
        if user.get(key)
    }
    actual_subject = str(claims.get("sub", "")).casefold()
    if not actual_subject or actual_subject not in expected_subjects:
        raise AgentDelegationError("Category token user does not match the authenticated user")
    if grant.scope not in _scopes(claims):
        raise AgentDelegationError("Category token is missing the required scope")
    if dex_client_id not in _actor_subjects(claims.get("act")):
        raise AgentDelegationError("Category token actor chain does not contain Dex")


def _get_cached_category_token(
    *,
    user_record: dict[str, Any],
    category_name: str,
    grant: CategoryGrant,
    token_secret: str,
    now: int,
) -> tuple[str, int] | None:
    cache = user_record.get("agent_category_tokens")
    entry = cache.get(category_name) if isinstance(cache, dict) else None
    if not isinstance(entry, dict):
        return None
    if entry.get("resource") != grant.resource or entry.get("scope") != grant.scope:
        return None
    try:
        expires_at = int(entry["expires_at"])
        cache_until = int(entry["cache_until"])
        encrypted_token = entry["token"]
        if not isinstance(encrypted_token, str) or expires_at <= now or cache_until <= now:
            return None
        token = decrypt_token(encrypted_token, token_secret)
    except (KeyError, TypeError, ValueError):
        return None
    return token, expires_at - now


def _cache_category_token(
    *,
    user_record: dict[str, Any],
    category_name: str,
    grant: CategoryGrant,
    access_token: str,
    expires_at: int,
    token_secret: str,
    now: int,
) -> None:
    cache = user_record.get("agent_category_tokens")
    if not isinstance(cache, dict):
        cache = {}
        user_record["agent_category_tokens"] = cache
    cache[category_name] = {
        "token": encrypt_token(access_token, token_secret),
        "expires_at": expires_at,
        "cache_until": min(expires_at, now + CATEGORY_TOKEN_CACHE_SECONDS),
        "resource": grant.resource,
        "scope": grant.scope,
    }


class OktaAgentDelegation:
    """Owns Dex credentials and performs fresh category exchanges."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.org_issuer = settings.okta_domain.rstrip("/")
        self.org_token_endpoint = f"{self.org_issuer}/oauth2/v1/token"
        self.custom_as_issuer = settings.okta_agent_custom_as_issuer.rstrip("/")
        self.custom_as_token_endpoint = f"{self.custom_as_issuer}/v1/token"
        self._org_jwks = PyJWKClient(f"{self.org_issuer}/oauth2/v1/keys")
        self._custom_jwks = PyJWKClient(f"{self.custom_as_issuer}/v1/keys")

    @property
    def enabled(self) -> bool:
        return bool(self.settings.agent_delegation_enabled)

    @property
    def connector_sts_enabled(self) -> bool:
        """True when connector STS exchanges run as Dex instead of the legacy principal."""
        return self.enabled and bool(self.settings.connector_sts_via_agent)

    def _assertion(self, token_endpoint: str) -> str:
        try:
            return sign_client_assertion(
                self.settings.okta_agent_client_id,
                self.settings.okta_agent_private_jwk,
                token_endpoint,
            )
        except RuntimeError as exc:
            raise AgentDelegationError(f"Dex client assertion failed: {exc}", status_code=503) from exc

    def get_authorization_url(
        self,
        auth_state: dict[str, Any],
        *,
        redirect_uri: str | None = None,
        prompt: str | None = "none",
        scopes: list[str] | None = None,
    ) -> str:
        params = {
            "client_id": self.settings.okta_agent_client_id,
            "response_type": "code",
            "scope": " ".join(scopes or self.settings.okta_agent_scopes),
            "redirect_uri": redirect_uri or self.settings.okta_agent_redirect_uri,
            "state": auth_state["state"],
            "nonce": auth_state["nonce"],
            "code_challenge": auth_state["code_challenge"],
            "code_challenge_method": "S256",
        }
        # None leaves the choice to Okta's sign-on policy (the agent login,
        # which has no earlier sign-in to stay silent behind).
        if prompt is not None:
            params["prompt"] = prompt
        return f"{self.org_issuer}/oauth2/v1/authorize?{urllib.parse.urlencode(params)}"

    async def _post_token(
        self,
        endpoint: str,
        data: dict[str, str],
        step: str,
        *,
        rejection_status: int = 502,
    ) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(
                    endpoint,
                    data=data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
        except httpx.RequestError as exc:
            raise AgentDelegationError(f"{step} network failure") from exc

        try:
            body = response.json()
        except ValueError as exc:
            raise AgentDelegationError(f"{step} returned invalid JSON") from exc
        if response.status_code != 200:
            description = body.get("error_description") or body.get("error") or "request rejected"
            error = str(body.get("error") or "")
            status_code = (
                403
                if response.status_code == 403 or error in {"access_denied", "insufficient_scope"}
                else rejection_status
            )
            logger.warning(
                "Okta agent delegation request rejected",
                step=step,
                status=response.status_code,
                error=error,
            )
            raise AgentDelegationError(f"{step} failed: {description}", status_code=status_code)
        return body

    def verify_agent_id_token(self, token: str, *, expected_nonce: str | None = None) -> dict[str, Any]:
        try:
            signing_key = self._org_jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                issuer=self.org_issuer,
                audience=self.settings.okta_agent_client_id,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as exc:
            raise AgentDelegationError("Dex ID token validation failed", status_code=401) from exc
        if expected_nonce is not None and claims.get("nonce") != expected_nonce:
            raise AgentDelegationError("Dex ID token nonce mismatch", status_code=401)
        return claims

    def verify_agent_access_token(self, token: str) -> dict[str, Any]:
        """Verify an org-AS access token issued to the Dex agent client.

        Mirrors ``OktaAuth.verify_access_token`` (the org AS sets ``aud`` to
        the org URL for every app) but pins ``cid`` to Dex instead of okta-one.
        """
        try:
            signing_key = self._org_jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                issuer=self.org_issuer,
                audience=self.org_issuer,
                options={"require": ["exp", "iat", "iss", "aud", "sub", "cid"]},
            )
        except jwt.PyJWTError as exc:
            raise AgentDelegationError("Dex access token validation failed", status_code=401) from exc
        if claims.get("cid") != self.settings.okta_agent_client_id:
            raise AgentDelegationError("Access token was not issued to Dex", status_code=401)
        return claims

    async def exchange_authorization_code(
        self,
        *,
        code: str,
        code_verifier: str,
        redirect_uri: str | None = None,
    ) -> dict[str, Any]:
        return await self._post_token(
            self.org_token_endpoint,
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri or self.settings.okta_agent_redirect_uri,
                "code_verifier": code_verifier,
                "client_assertion_type": CLIENT_ASSERTION_TYPE,
                "client_assertion": self._assertion(self.org_token_endpoint),
            },
            "Dex authorization-code exchange",
            rejection_status=400,
        )

    async def complete_authorization(
        self,
        *,
        code: str,
        auth_state: dict[str, Any],
        user_store: UserStore,
    ) -> dict[str, Any]:
        user_sub = str(auth_state.get("user_sub", ""))
        user_record = await user_store.get(user_sub)
        if not user_sub or not user_record:
            raise AgentDelegationError("Dex authorization user record is unavailable", status_code=401)

        token_response = await self.exchange_authorization_code(
            code=code,
            code_verifier=str(auth_state.get("code_verifier", "")),
        )
        id_token = token_response.get("id_token")
        refresh_token = token_response.get("refresh_token")
        if not id_token:
            logger.warning("Dex authorization returned no ID token")
            raise AgentDelegationError(
                "Dex authorization returned no ID token; ensure the openid scope is enabled",
                status_code=401,
            )
        if not refresh_token:
            logger.warning("Dex authorization returned no refresh token")
            raise AgentDelegationError(
                "Dex authorization returned no refresh token; enable the Refresh Token grant on OktaOne-Dex",
                status_code=401,
            )

        claims = self.verify_agent_id_token(id_token, expected_nonce=str(auth_state.get("nonce", "")))
        if claims.get("sub") != user_sub:
            raise AgentDelegationError("Dex authorization user does not match the login user", status_code=403)

        agent_fields = {
            "agent_id_token": encrypt_token(id_token, self.settings.token_secret),
            "agent_refresh_token": encrypt_token(refresh_token, self.settings.token_secret),
        }
        user_record.update(agent_fields)
        if not await user_store.merge(user_sub, agent_fields):
            logger.info("Dex credentials not persisted; user record was deleted", user_sub=user_sub[:8])
            raise AgentDelegationError("Dex authorization user record is unavailable", status_code=401)
        return user_record

    def _current_agent_id_token(self, user_record: dict[str, Any]) -> str | None:
        """Return the stored Dex ID token, or None when it needs a refresh."""
        encrypted_id_token = user_record.get("agent_id_token")
        if not encrypted_id_token:
            raise AgentDelegationError("Dex authorization is missing; sign in again", status_code=401)
        try:
            id_token = decrypt_token(encrypted_id_token, self.settings.token_secret)
            claims = self.verify_agent_id_token(id_token)
        except ValueError as exc:
            raise AgentDelegationError("Dex authorization data is invalid; sign in again", status_code=401) from exc
        except AgentDelegationError as exc:
            if not isinstance(exc.__cause__, jwt.ExpiredSignatureError):
                raise
            return None

        refresh_at = int(time.time()) + self.settings.okta_agent_token_refresh_buffer_seconds
        if int(claims.get("exp", 0)) > refresh_at:
            return id_token
        return None

    def _agent_refresh_token(self, user_record: dict[str, Any]) -> str:
        encrypted_refresh = user_record.get("agent_refresh_token")
        if not encrypted_refresh:
            raise AgentDelegationError("Dex refresh credential is missing; sign in again", status_code=401)
        try:
            return decrypt_token(encrypted_refresh, self.settings.token_secret)
        except ValueError as exc:
            raise AgentDelegationError("Dex refresh credential is invalid; sign in again", status_code=401) from exc

    async def _redeem_refresh_token(self, refresh_token: str) -> dict[str, Any]:
        return await self._post_token(
            self.org_token_endpoint,
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "scope": " ".join(self.settings.okta_agent_scopes),
                "client_assertion_type": CLIENT_ASSERTION_TYPE,
                "client_assertion": self._assertion(self.org_token_endpoint),
            },
            "Dex refresh-token exchange",
            rejection_status=401,
        )

    async def _persist_existing_record(
        self,
        *,
        user_sub: str,
        fields: dict[str, Any],
        user_store: UserStore,
    ) -> None:
        # A logout can delete the record during a refresh. Do not recreate it.
        if not await user_store.merge(user_sub, fields):
            logger.info("Dex credentials not persisted; user record was deleted", user_sub=user_sub[:8])
            raise AgentDelegationError("Dex authorization is missing; sign in again", status_code=401)

    def _current_agent_access_token(self, user_record: dict[str, Any]) -> str | None:
        """Return the stored Dex access token, or None when it needs a refresh."""
        encrypted_access_token = user_record.get("agent_access_token")
        if not encrypted_access_token:
            return None
        try:
            expires_at = int(user_record.get("agent_access_token_expires_at", 0))
            access_token = decrypt_token(encrypted_access_token, self.settings.token_secret)
        except (TypeError, ValueError):
            return None
        refresh_at = int(time.time()) + self.settings.okta_agent_token_refresh_buffer_seconds
        return access_token if expires_at > refresh_at else None

    def _access_token_fields(self, access_token: str, expires_in: Any) -> dict[str, Any]:
        try:
            lifetime = int(expires_in)
        except (TypeError, ValueError):
            lifetime = 0
        return {
            "agent_access_token": encrypt_token(access_token, self.settings.token_secret),
            # A missing lifetime stores an already-stale token, so the next use refreshes.
            "agent_access_token_expires_at": int(time.time()) + max(lifetime, 0),
        }

    async def _poll_rotated_record(
        self,
        *,
        user_sub: str,
        user_store: UserStore,
        used_refresh_token: str,
        is_fresh: Callable[[dict[str, Any]], str | None],
    ) -> dict[str, Any] | None:
        """Return the stored user record after a concurrent refresh rotates it."""
        for delay in REFRESH_RACE_POLL_DELAYS_SECONDS:
            await asyncio.sleep(delay)
            record = await user_store.get(user_sub)
            if not record:
                return None
            if is_fresh(record) or self._agent_refresh_token(record) != used_refresh_token:
                return record
        return None

    async def _refresh_agent_tokens(
        self,
        *,
        user_sub: str,
        user_record: dict[str, Any],
        user_store: UserStore,
        is_fresh: Callable[[dict[str, Any]], str | None],
        want_access_token: bool,
    ) -> str:
        """Redeem Dex's refresh token, persist the result, and return the wanted token."""
        refresh_token = self._agent_refresh_token(user_record)
        try:
            token_response = await self._redeem_refresh_token(refresh_token)
        except AgentDelegationError as exc:
            if exc.status_code != 401:
                raise
            # Refresh tokens are single-use, so a concurrent caller can rotate this one first.
            # Retry at most once with the stored credentials, so revocation fails closed.
            fresh_record = await self._poll_rotated_record(
                user_sub=user_sub,
                user_store=user_store,
                used_refresh_token=refresh_token,
                is_fresh=is_fresh,
            )
            if fresh_record is None:
                raise
            user_record.update(fresh_record)
            token = is_fresh(user_record)
            if token:
                return token
            logger.info("Retrying Dex refresh with a concurrently rotated token", user_sub=user_sub[:8])
            token_response = await self._redeem_refresh_token(self._agent_refresh_token(user_record))

        new_id_token = str(token_response.get("id_token") or "")
        if not new_id_token:
            raise AgentDelegationError("Dex refresh returned no ID token", status_code=401)
        new_claims = self.verify_agent_id_token(new_id_token)
        if new_claims.get("sub") != user_sub:
            raise AgentDelegationError("Refreshed Dex identity does not match the user", status_code=403)
        new_access_token = str(token_response.get("access_token") or "")
        if want_access_token and not new_access_token:
            raise AgentDelegationError("Dex refresh returned no access token", status_code=401)

        agent_fields: dict[str, Any] = {"agent_id_token": encrypt_token(new_id_token, self.settings.token_secret)}
        if token_response.get("refresh_token"):
            agent_fields["agent_refresh_token"] = encrypt_token(
                token_response["refresh_token"],
                self.settings.token_secret,
            )
        if new_access_token and "agent_access_token" in user_record:
            # Only agent-login records use the access token; others never store one.
            agent_fields.update(self._access_token_fields(new_access_token, token_response.get("expires_in")))
        user_record.update(agent_fields)
        await self._persist_existing_record(user_sub=user_sub, fields=agent_fields, user_store=user_store)
        return new_access_token if want_access_token else new_id_token

    async def ensure_agent_id_token(
        self,
        *,
        user_sub: str,
        user_record: dict[str, Any],
        user_store: UserStore,
    ) -> str:
        id_token = self._current_agent_id_token(user_record)
        if id_token:
            return id_token
        return await self._refresh_agent_tokens(
            user_sub=user_sub,
            user_record=user_record,
            user_store=user_store,
            is_fresh=self._current_agent_id_token,
            want_access_token=False,
        )

    async def ensure_agent_access_token(
        self,
        *,
        user_sub: str,
        user_record: dict[str, Any],
        user_store: UserStore,
    ) -> str:
        """Return a fresh Dex access token for an agent-login user, refreshing if needed.

        Agent-login users have no okta-one app tokens, so this is what their
        LangGraph calls carry as ``Authorization: Bearer``.
        """
        access_token = self._current_agent_access_token(user_record)
        if access_token:
            return access_token
        return await self._refresh_agent_tokens(
            user_sub=user_sub,
            user_record=user_record,
            user_store=user_store,
            is_fresh=self._current_agent_access_token,
            want_access_token=True,
        )

    async def complete_agent_login(
        self,
        *,
        code: str,
        auth_state: dict[str, Any],
        redirect_uri: str,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Exchange an agent-login code; return ``(id_token_claims, agent_fields)``.

        Unlike ``complete_authorization``, there is no earlier okta-one login:
        the Dex ID token alone identifies the user.
        """
        token_response = await self.exchange_authorization_code(
            code=code,
            code_verifier=str(auth_state.get("code_verifier", "")),
            redirect_uri=redirect_uri,
        )
        id_token = token_response.get("id_token")
        refresh_token = token_response.get("refresh_token")
        access_token = token_response.get("access_token")
        if not id_token or not refresh_token or not access_token:
            logger.warning(
                "Agent login returned incomplete tokens",
                has_id_token=bool(id_token),
                has_refresh_token=bool(refresh_token),
                has_access_token=bool(access_token),
            )
            raise AgentDelegationError(
                "Agent login needs an ID, access, and refresh token; check the openid "
                "and offline_access scopes and the Refresh Token grant on OktaOne-Dex",
                status_code=401,
            )
        claims = self.verify_agent_id_token(id_token, expected_nonce=str(auth_state.get("nonce", "")))
        agent_fields = {
            "agent_id_token": encrypt_token(id_token, self.settings.token_secret),
            "agent_refresh_token": encrypt_token(refresh_token, self.settings.token_secret),
            **self._access_token_fields(access_token, token_response.get("expires_in")),
        }
        return claims, agent_fields

    async def _exchange_subject(
        self,
        *,
        user_sub: str,
        user_record: dict[str, Any],
        user_store: UserStore,
        xaa_subject: str | None,
    ) -> tuple[str, str]:
        """Return ``(subject_token, subject_token_type)`` for Dex's exchanges.

        An MCP caller's XAA access token is the subject, so the gateway stays
        in the ``act`` chain. A web user's Dex ID token is the subject otherwise.
        """
        if xaa_subject:
            return xaa_subject, ACCESS_TOKEN_TYPE
        id_token = await self.ensure_agent_id_token(
            user_sub=user_sub,
            user_record=user_record,
            user_store=user_store,
        )
        return id_token, ID_TOKEN_TYPE

    async def _mint_custom_as_token(
        self,
        *,
        subject_token: str,
        subject_token_type: str,
        grant: CategoryGrant,
        step: str,
    ) -> tuple[str, dict[str, Any]]:
        id_jag_response = await self._post_token(
            self.org_token_endpoint,
            build_id_jag_request(
                subject_token=subject_token,
                client_assertion=self._assertion(self.org_token_endpoint),
                custom_as_issuer=self.custom_as_issuer,
                grant=grant,
                subject_token_type=subject_token_type,
            ),
            f"{step} resource-connection exchange",
        )
        id_jag = id_jag_response.get("access_token")
        if not id_jag:
            raise AgentDelegationError("ID-JAG response contained no access token")

        final_response = await self._post_token(
            self.custom_as_token_endpoint,
            build_id_jag_redemption_request(
                id_jag=id_jag,
                client_assertion=self._assertion(self.custom_as_token_endpoint),
            ),
            f"{step} ID-JAG redemption",
        )
        access_token = final_response.get("access_token")
        if not access_token:
            raise AgentDelegationError(f"{step} exchange returned no access token")
        return access_token, final_response

    async def mint_agent_token(self, *, user_sub: str, xaa_subject: str) -> tuple[str, dict[str, Any]]:
        """Return ``(token, claims)`` for the LangGraph agent, minted as Dex for an MCP caller."""
        grant = CategoryGrant(resource="", scope=self.settings.mcp_agent_token_scope)
        token, _ = await self._mint_custom_as_token(
            subject_token=xaa_subject, subject_token_type=ACCESS_TOKEN_TYPE, grant=grant, step="Agent token",
        )
        claims = self.verify_agent_token(token)
        if str(claims.get("uid", "")) != user_sub:
            raise AgentDelegationError("Agent token user does not match the caller", status_code=403)
        return token, claims

    def verify_agent_token(self, token: str) -> dict[str, Any]:
        """Verify an agent token that Dex minted for an MCP caller."""
        try:
            signing_key = self._custom_jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                issuer=self.custom_as_issuer,
                audience=self.settings.mcp_agent_token_audience,
                options={"require": ["exp", "iat", "iss", "aud", "uid", "cid"]},
            )
        except jwt.PyJWTError as exc:
            raise AgentDelegationError("Agent token validation failed") from exc
        if str(claims.get("cid")) != self.settings.okta_agent_client_id:
            raise AgentDelegationError("Agent token client is not Dex", status_code=403)
        if self.settings.mcp_agent_token_scope not in _scopes(claims):
            raise AgentDelegationError("Agent token is missing the required scope", status_code=403)
        if self.settings.okta_agent_client_id not in _actor_subjects(claims.get("act")):
            raise AgentDelegationError("Agent token was not issued through Dex", status_code=403)
        return claims

    async def connector_sts_subject(
        self,
        *,
        user_sub: str,
        user_record: dict[str, Any],
        user_store: UserStore,
    ) -> tuple[str, STSClient]:
        """Return Dex's ID token and client for a connector STS exchange.

        Okta only accepts an ID token subject minted for the requesting agent,
        so the subject must be Dex's own ID token, never the web-app one.
        """
        id_token = await self.ensure_agent_id_token(
            user_sub=user_sub,
            user_record=user_record,
            user_store=user_store,
        )
        return id_token, self.sts_client()

    def sts_client(self, *, subject_token_type: str = ID_TOKEN_TYPE) -> STSClient:
        return STSClient(
            client_id=self.settings.okta_agent_client_id,
            jwk=self.settings.okta_agent_private_jwk,
            subject_token_type=subject_token_type,
        )

    async def mint_category_token(
        self,
        *,
        category_name: str,
        user_sub: str,
        user_record: dict[str, Any],
        user_store: UserStore,
        xaa_subject: str | None = None,
    ) -> tuple[str, int]:
        """Mint a category token. ``xaa_subject`` is set for an MCP caller.

        MCP callers skip the cache in the user record, because their tokens carry
        a different ``act`` chain and must stop when the gateway loses access.
        """
        grant = resolve_category_grant(category_name, self.settings)
        now = int(time.time())
        cached = None if xaa_subject else _get_cached_category_token(
            user_record=user_record,
            category_name=category_name,
            grant=grant,
            token_secret=self.settings.token_secret,
            now=now,
        )
        if cached is not None:
            return cached

        subject, subject_type = await self._exchange_subject(
            user_sub=user_sub, user_record=user_record, user_store=user_store, xaa_subject=xaa_subject,
        )
        access_token, _ = await self._mint_custom_as_token(
            subject_token=subject, subject_token_type=subject_type, grant=grant, step=category_name,
        )
        try:
            signing_key = self._custom_jwks.get_signing_key_from_jwt(access_token)
            claims = jwt.decode(
                access_token,
                signing_key.key,
                algorithms=["RS256"],
                issuer=self.custom_as_issuer,
                audience=grant.resource,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as exc:
            raise AgentDelegationError("Category access token validation failed") from exc

        validate_category_claims(
            claims=claims,
            grant=grant,
            user=user_record.get("user", {}),
            dex_client_id=self.settings.okta_agent_client_id,
        )
        now = int(time.time())
        expires_at = int(claims["exp"])
        expires_in = max(0, expires_at - now)
        if xaa_subject:
            return access_token, expires_in
        _cache_category_token(
            user_record=user_record,
            category_name=category_name,
            grant=grant,
            access_token=access_token,
            expires_at=expires_at,
            token_secret=self.settings.token_secret,
            now=now,
        )
        await self._persist_existing_record(
            user_sub=user_sub,
            fields={"agent_category_tokens": user_record["agent_category_tokens"]},
            user_store=user_store,
        )
        return access_token, expires_in

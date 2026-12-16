"""Sync verified Okta profile claims and snapshot them into native spend metadata."""

import time
from typing import Mapping

from prisma import Json

from litellm._logging import verbose_proxy_logger
from litellm.caching.caching import DualCache
from litellm.integrations.custom_logger import CustomLogger
from litellm.litellm_core_utils.core_helpers import (
    get_litellm_metadata_from_kwargs,
    get_metadata_variable_name_from_kwargs,
)
from litellm.proxy._types import LiteLLM_UserTable, UserAPIKeyAuth
from litellm.repositories.user_repository import UserRepository
from litellm.types.utils import CallTypesLiteral

PROFILE_FIELDS = ("manager", "cost_center_id")
PROFILE_CACHE_TTL = 60
UPDATE_ATTEMPTS = 3


def _profile_fields(values: Mapping[str, object]) -> dict[str, str]:
    fields = {}
    for name in PROFILE_FIELDS:
        value = values.get(name)
        if value is None or value == "":
            continue
        if name == "cost_center_id" and type(value) is int and value >= 0:
            value = str(value)
        if not isinstance(value, str) or not value.strip() or len(value) > 1024:
            verbose_proxy_logger.warning(
                "User attribution: ignoring invalid %s; expected a non-empty string",
                name,
            )
            continue
        fields[name] = value
    return fields


def _cache_key(user_id: str) -> str:
    return f"okta_user_attribution:{user_id}"


async def _cache_user(
    cache: DualCache, user: LiteLLM_UserTable, lookup_id: str
) -> None:
    # A separate namespace avoids caching stale budgets or permissions for auth.
    snapshot = {
        "expires_at": time.time() + PROFILE_CACHE_TTL,
        "user": user.model_dump(
            mode="json", include={"user_id", "user_email", "sso_user_id", "metadata"}
        ),
    }
    for identity in {lookup_id, user.user_id}:
        await cache.async_set_cache(
            key=_cache_key(identity),
            value=snapshot,
            ttl=PROFILE_CACHE_TTL,
        )


async def _find_user(
    repository: UserRepository,
    cache: DualCache,
    user_id: str,
    user_email: str | None = None,
) -> LiteLLM_UserTable | None:
    cached = await cache.async_get_cache(key=_cache_key(user_id))
    # Redis-to-memory promotion can apply a different local TTL. Bound the age
    # of the snapshot itself as well as the lifetime of either cache entry.
    if cached is not None and cached["expires_at"] > time.time():
        return LiteLLM_UserTable.model_validate(cached["user"])

    user = await repository.find_by_id(user_id)
    if user is None:
        user = await repository.find_by_sso_id(user_id)
    email = user_email or (user_id if "@" in user_id else None)
    if user is None and email:
        user = await repository.find_by_email(email)
    if user is not None:
        await _cache_user(cache, user, user_id)
    else:
        verbose_proxy_logger.warning(
            "User attribution: no existing profile for requested user"
        )
    return user


async def _sync_claims(
    repository: UserRepository,
    cache: DualCache,
    user: LiteLLM_UserTable,
    lookup_id: str,
    fields: dict[str, str],
) -> LiteLLM_UserTable:
    for attempt in range(UPDATE_ATTEMPTS):
        existing = user.metadata or {}
        if all(existing.get(name) == value for name, value in fields.items()):
            if attempt:
                await _cache_user(cache, user, lookup_id)
            return user
        merged = {**existing, **fields}
        # Native Prisma JSON equality makes this a compare-and-swap: retry on
        # concurrent metadata changes instead of replacing them with our snapshot.
        updated = await repository.table.update_many(
            where={"user_id": user.user_id, "metadata": {"equals": Json(existing)}},
            data={"metadata": Json(merged)},
        )
        if updated:
            user = user.model_copy(update={"metadata": merged})
            # Native auth entries use raw identities. Our namespaced profile
            # snapshots are overwritten with the new metadata immediately below.
            for identity in {lookup_id, user.user_id}:
                await cache.async_delete_cache(key=identity)
            await _cache_user(cache, user, lookup_id)
            return user
        refreshed = await repository.find_by_id(user.user_id)
        if refreshed is None:
            raise RuntimeError("User attribution: profile disappeared during sync")
        user = refreshed
    raise RuntimeError("User attribution: profile changed during all sync attempts")


def _stamp_metadata(metadata: dict, fields: dict[str, str]) -> None:
    existing = metadata.get("spend_logs_metadata")
    if existing is not None and not isinstance(existing, dict):
        raise ValueError("spend_logs_metadata must be an object")
    # These two fields are server-owned even when there is no profile value.
    # Copy so shared key metadata and cached request objects are never mutated.
    metadata["spend_logs_metadata"] = {
        **{k: v for k, v in (existing or {}).items() if k not in PROFILE_FIELDS},
        **fields,
    }


class UserAttribution(CustomLogger):
    async def async_post_mcp_tool_call_hook(
        self, kwargs, response_obj, start_time, end_time
    ):
        # MCP discards arbitrary metadata from its synthetic pre-call request.
        # Its native post-call hook runs before success/isError spend logging.
        from litellm.proxy import proxy_server

        metadata = get_litellm_metadata_from_kwargs(kwargs)
        user_id = metadata.get("user_api_key_user_id")
        fields = {}
        if user_id:
            if proxy_server.prisma_client is None:
                raise RuntimeError("User attribution: database is not connected")
            user = await _find_user(
                UserRepository(proxy_server.prisma_client),
                proxy_server.user_api_key_cache,
                user_id,
            )
            if user is not None:
                fields = _profile_fields(user.metadata or {})
        _stamp_metadata(metadata, fields)
        standard = kwargs.get("standard_logging_object")
        if standard is not None:
            _stamp_metadata(standard.setdefault("metadata", {}), fields)

    async def async_pre_call_hook(
        self,
        user_api_key_dict: UserAPIKeyAuth,
        cache: DualCache,
        data: dict,
        call_type: CallTypesLiteral,
    ) -> dict:
        from litellm.proxy import proxy_server

        claims = user_api_key_dict.jwt_claims or {}
        fields = _profile_fields(claims)
        attributed_id = user_api_key_dict.user_id
        profile = None
        if fields or attributed_id:
            if proxy_server.prisma_client is None:
                raise RuntimeError("User attribution: database is not connected")
            repository = UserRepository(proxy_server.prisma_client)
            if fields:
                # Request attribution headers can overwrite auth.user_id. Resolve
                # the verified JWT independently before updating anyone's profile.
                handler = proxy_server.jwt_handler
                if handler is None:
                    raise RuntimeError(
                        "User attribution: JWT handler is not configured"
                    )
                email = handler.get_user_email(claims, default_value=None)
                identity = handler.get_user_id(claims, default_value=email)
                if identity:
                    actor = await _find_user(repository, cache, identity, email)
                    if actor is not None:
                        actor = await _sync_claims(
                            repository, cache, actor, identity, fields
                        )
                        if attributed_id in {identity, actor.user_id}:
                            profile = actor
                else:
                    verbose_proxy_logger.warning(
                        "User attribution: verified claims have no configured user identity"
                    )
            if profile is None and attributed_id:
                profile = await _find_user(repository, cache, attributed_id)

        fields = _profile_fields(profile.metadata or {}) if profile else {}
        metadata_name = get_metadata_variable_name_from_kwargs(data)
        metadata = dict(data.get(metadata_name) or {})
        _stamp_metadata(metadata, fields)
        data[metadata_name] = metadata

        # LiteLLM creates the logging object before pre-call callbacks. Snapshot
        # there too so a later guardrail rejection has the same attribution.
        logging_obj = data.get("litellm_logging_obj")
        if logging_obj is not None:
            params = logging_obj.model_call_details.setdefault("litellm_params", {})
            if call_type == "call_mcp_tool":
                # MCP's synthetic request shares the real logger but lacks its
                # authenticated identity and requester metadata.
                _stamp_metadata(params.setdefault(metadata_name, {}), fields)
            else:
                params[metadata_name] = metadata
        return data


callback = UserAttribution()

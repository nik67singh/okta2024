"""Scope JWT team-membership sync to the teams the ``team_ids`` claim OWNS.

Upstream ``JWTAuthManager.sync_user_role_and_teams`` reconciles the user's WHOLE
team list against the claim (``existing_teams - jwt_team_ids``), so any team the
claim does not mention is dropped on the next request — including teams managed
by SCIM or by hand. This replacement narrows removal to the managed name
prefixes below and leaves everything else untouched.

Still required as of v1.99.1: upstream's reconciliation is unscoped.

Two deliberate divergences from v1.99.1's body, both matching our config:
* it reads ``get_team_ids_from_jwt`` (the plural-only arm) because
  ``litellm_jwtauth.fallback_to_db_teams`` is not set in config.yaml.
* it writes the role through ``prisma_client.db.litellm_usertable`` where
  upstream now goes via ``UserRepository``, and caches with the
  ``DEFAULT_MANAGEMENT_OBJECT_IN_MEMORY_CACHE_TTL`` constant where upstream calls
  ``get_management_object_ttl()``. Same table, same default TTL.
"""

import functools

from _patchlib import arg_at, log

# Team-name prefixes whose membership the JWT `team_ids` claim OWNS: an in-scope
# team drops a user as soon as its value leaves their claim. Teams outside the
# scope are untouched by sync, so manually/SCIM-managed teams survive.
# app-datadog-* are the per-Datadog-org MCP teams, entitled via an Okta group.
MANAGED_TEAM_NAME_PREFIXES = ("app-LiteLLM-", "app-datadog-")

_applied = False
_signature_drift_logged = False


def _log_signature_drift_once(message):
    """Log an upstream signature drift once, not once per request.

    This fires from the auth path on every request while the drift lasts, and at
    20+ replicas an unconditional print would bury CloudWatch in duplicates of a
    single fact.
    """
    global _signature_drift_logged
    if _signature_drift_logged:
        return
    _signature_drift_logged = True
    log(message)


def _is_managed_litellm_team_name(value):
    return isinstance(value, str) and (
        value == "opus-user" or value.startswith(MANAGED_TEAM_NAME_PREFIXES)
    )


def _ordered_unique(values):
    seen = set()
    result = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


async def _managed_litellm_team_ids(team_ids, prisma_client):
    ids = {team_id for team_id in team_ids if isinstance(team_id, str) and team_id}
    managed = {team_id for team_id in ids if _is_managed_litellm_team_name(team_id)}
    unresolved = ids - managed
    if not unresolved or prisma_client is None:
        return managed

    try:
        rows = await prisma_client.db.litellm_teamtable.find_many(
            where={"team_id": {"in": list(unresolved)}}
        )
    except Exception as exc:
        log(f"Could not resolve LiteLLM team aliases for JWT sync scope: {exc}")
        return managed

    for row in rows or []:
        team_id = getattr(row, "team_id", None)
        team_alias = getattr(row, "team_alias", None)
        if team_id in unresolved and _is_managed_litellm_team_name(team_alias):
            managed.add(team_id)
    return managed


async def _cache_jwt_synced_user(user_api_key_cache, user_object):
    if user_api_key_cache is None or user_object is None:
        return

    try:
        from litellm.constants import DEFAULT_MANAGEMENT_OBJECT_IN_MEMORY_CACHE_TTL
        from litellm.proxy._types import LiteLLM_UserTable
    except Exception as exc:
        log(f"Could not import user cache types: {exc}")
        return

    try:
        await user_api_key_cache.async_set_cache(
            key=user_object.user_id,
            value=user_object,
            model_type=LiteLLM_UserTable,
            ttl=DEFAULT_MANAGEMENT_OBJECT_IN_MEMORY_CACHE_TTL,
        )
    except TypeError:
        await user_api_key_cache.async_set_cache(
            key=user_object.user_id,
            value=user_object,
            ttl=DEFAULT_MANAGEMENT_OBJECT_IN_MEMORY_CACHE_TTL,
        )


def apply():
    global _applied
    if _applied:
        return

    try:
        from litellm.proxy.auth.handle_jwt import JWTAuthManager
    except Exception as exc:
        log(f"Could not import JWTAuthManager: {exc}")
        return

    original = JWTAuthManager.sync_user_role_and_teams
    if getattr(original, "_okta_team_sync_scope_patch", False):
        _applied = True
        return

    @functools.wraps(original)
    async def _sync_user_role_and_managed_litellm_teams(*args, **kwargs):
        jwt_handler = arg_at(args, kwargs, 0, "jwt_handler")
        jwt_valid_token = arg_at(args, kwargs, 1, "jwt_valid_token")
        user_object = arg_at(args, kwargs, 2, "user_object")
        prisma_client = arg_at(args, kwargs, 3, "prisma_client")
        user_api_key_cache = arg_at(args, kwargs, 4, "user_api_key_cache")

        # arg_at returns None when upstream renames a parameter, and this runs in
        # the auth path, so an unguarded dereference below would surface as an
        # AttributeError on every request. Freeze sync rather than delegate to the
        # original: upstream's reconciliation is unscoped, which is the whole
        # reason this patch exists, so falling through would DROP the SCIM and
        # manually managed teams instead of merely failing to add one.
        if jwt_handler is None or jwt_valid_token is None:
            _log_signature_drift_once(
                "sync_user_role_and_teams got no jwt_handler/jwt_valid_token; team "
                "sync is frozen until this patch is updated (LiteLLM renamed a "
                "parameter)"
            )
            return None
        if not jwt_handler.litellm_jwtauth.sync_user_role_and_teams:
            return None
        if user_object is None or prisma_client is None:
            return None

        new_role = jwt_handler.map_jwt_role_to_litellm_role(jwt_valid_token)
        if new_role and user_object.user_role != new_role.value:
            await prisma_client.db.litellm_usertable.update(
                where={"user_id": user_object.user_id},
                data={"user_role": new_role.value},
            )
            user_object.user_role = new_role.value
            await _cache_jwt_synced_user(user_api_key_cache, user_object)

        jwt_team_ids_list = [
            team_id
            for team_id in jwt_handler.get_team_ids_from_jwt(jwt_valid_token)
            if isinstance(team_id, str) and team_id
        ]
        existing_team_ids_list = [
            team_id
            for team_id in (user_object.teams or [])
            if isinstance(team_id, str) and team_id
        ]

        jwt_managed_team_ids = await _managed_litellm_team_ids(
            jwt_team_ids_list, prisma_client
        )
        existing_managed_team_ids = await _managed_litellm_team_ids(
            existing_team_ids_list, prisma_client
        )

        teams_to_add = jwt_managed_team_ids - existing_managed_team_ids
        teams_to_remove = existing_managed_team_ids - jwt_managed_team_ids
        if not teams_to_add and not teams_to_remove:
            return None

        from litellm.proxy.management_endpoints.scim.scim_v2 import (
            patch_team_membership,
        )

        await patch_team_membership(
            user_id=user_object.user_id,
            teams_ids_to_add_user_to=list(teams_to_add),
            teams_ids_to_remove_user_from=list(teams_to_remove),
        )

        unmanaged_existing = [
            team_id
            for team_id in existing_team_ids_list
            if team_id not in existing_managed_team_ids
        ]
        managed_from_jwt = [
            team_id for team_id in jwt_team_ids_list if team_id in jwt_managed_team_ids
        ]
        user_object.teams = _ordered_unique(unmanaged_existing + managed_from_jwt)
        await _cache_jwt_synced_user(user_api_key_cache, user_object)
        return None

    _sync_user_role_and_managed_litellm_teams._okta_team_sync_scope_patch = True
    JWTAuthManager.sync_user_role_and_teams = staticmethod(
        _sync_user_role_and_managed_litellm_teams
    )
    _applied = True
    log(
        "Installed JWT team sync scope for opus-user and "
        + ", ".join(f"{prefix}*" for prefix in MANAGED_TEAM_NAME_PREFIXES)
        + " teams"
    )

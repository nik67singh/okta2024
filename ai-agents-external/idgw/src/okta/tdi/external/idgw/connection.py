import json
import secrets

from okta.tdi.external.common.cache.client import cache_get, cache_set
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.http import fetch_json

async def connect_app(ref_id, mrrt_access_token):
    link_data = {
        "connection": Env.current().salesforce_connection_name,
        "redirect_uri": Env.current().connected_accounts_redirect_url,
        "state": secrets.token_urlsafe(32),
        "authorization_params": {
            "prompt": "none"
        }
    }
    connect_app_auth_url = _connect_app_authorization(ref_id, link_data, mrrt_access_token)

    return await connect_app_auth_url


async def get_connected_apps(mrrt_access_token):
    endpoint = f"https://{Env.current().auth_domain}/me/v1/connected-accounts/accounts"
    response = await fetch_json(
        url = endpoint,
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {mrrt_access_token}",
        }
    )
    return response["accounts"] if response["accounts"] else []


async def _connect_app_authorization(ref_id, link_data, mrrt_access_token):
    response = await fetch_json(
        url = f"https://{Env.current().auth_domain}/me/v1/connected-accounts/connect",
        payload = link_data,
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {mrrt_access_token}"
        }
    )
    connect_uri = response["connect_uri"]
    ticket = response["connect_params"]["ticket"]
    auth_session = response["auth_session"]
    cache_item = await cache_get(ref_id)
    cache_item_json = json.loads(cache_item)
    cache_item_json["auth_session"] = auth_session
    await cache_set(ref_id, json.dumps(cache_item_json))
    return connect_uri + f"?ticket={ticket}"

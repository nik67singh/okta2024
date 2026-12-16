import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from urllib.parse import urlencode

import jwt
from fastapi import APIRouter, HTTPException, Request

from okta.tdi.external.common.cache.client import cache_get, cache_set
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.http import fetch_json
from okta.tdi.external.idgw.connection import connect_app, get_connected_apps
from okta.tdi.external.idgw.routes.v1.schema.auth import (
    AuthorizeRequest,
    AuthorizeResponse,
    Cookie,
    ExchangeRequest,
    ExchangeResponse,
    TokenRequest,
    TokenResponse,
    ValidateResponse,
)
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/authorize", response_model=AuthorizeResponse)
async def authorize(body: AuthorizeRequest):
    logger.info("Incoming authorize request")
    state = secrets.token_urlsafe(32)
    code_verifier, code_challenge = _generate_pkce_pair()

    now = int(time.time())
    signed_cookie = jwt.encode(
        {
            "state": state,
            "code_verifier": code_verifier,
            "redirect_uri": body.redirect_uri,
            "iat": now,
            "exp": now + int(Env.current().auth_cookie_max_age),
        },
        Env.current().cookie_secret,
        algorithm="HS256",
    )

    authorize_params = urlencode({
        "client_id": Env.current().client_id,
        "response_type": "code",
        "redirect_uri": body.redirect_uri,
        "scope": body.scopes,
        "audience": body.audience,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "connection": Env.current().salesforce_connection_name,
    })
    authorize_url = f"https://{Env.current().auth_domain}/authorize?{authorize_params}"

    return AuthorizeResponse(
        authorize_url=authorize_url,
        signed_state_cookie=Cookie(
            cookie_name=Env.current().auth_cookie_name,
            signed_cookie=signed_cookie,
            path="/",
            expires_in=str(int(Env.current().auth_cookie_max_age)),
            secure=True,
            http_only=True,
            same_site="None",
        ),
    )


@router.post("/token")#, response_model=TokenResponse)
async def token(request: Request, body: TokenRequest):
    logger.info("Incoming token request")
    # extract and verify the signed state cookie
    signed_cookie = request.cookies.get(Env.current().auth_cookie_name)
    if not signed_cookie:
        logger.error("Missing state cookie in token request")
        raise HTTPException(status_code=400, detail="missing_state_cookie")

    try:
        decoded_cookie = jwt.decode(
            signed_cookie, Env.current().cookie_secret, algorithms=["HS256"]
        )
    except jwt.PyJWTError:
        logger.error("Invalid state cookie in token request")
        raise HTTPException(status_code=400, detail="invalid_state_cookie")

    # verify state parameter matches cookie
    if not hmac.compare_digest(body.state, decoded_cookie.get("state", "")):
        logger.error("State mismatch in token request")
        raise HTTPException(status_code=400, detail="state_mismatch")

    # exchange the authorization code for tokens
    token_params = {
        "grant_type": "authorization_code",
        "client_id": Env.current().client_id,
        "code": body.code,
        "redirect_uri": decoded_cookie["redirect_uri"],
        "code_verifier": decoded_cookie["code_verifier"],
    }
    if Env.current().client_secret:
        token_params["client_secret"] = Env.current().client_secret

    token_url = f"https://{Env.current().auth_domain}/oauth/token"

    token_response = await fetch_json(
        url=token_url,
        payload=token_params,
        headers={"Content-Type": "application/json"},
    )

    access_token = token_response.get("access_token")
    id_token = token_response.get("id_token")
    if not access_token:
        logger.error("No access_token in token response")
        raise HTTPException(status_code=502, detail="no_access_token")

    # generate ref_id and build session cookie
    ref_id = await _generate_ref_id()
    expires_in = token_response.get("expires_in")
    now = int(time.time())
    session_jwt = jwt.encode(
        {
            "ref_id": ref_id,
            "iat": now,
            "exp": now + expires_in,
        },
        Env.current().cookie_secret,
        algorithm="HS256",
    )

    await cache_set(ref_id, json.dumps(token_response), ttl=900)

    logger.info(f"Token request successful for ref_id {ref_id}")
    return TokenResponse(
        id_token=id_token,
        ref_id=ref_id,
        signed_cookies=[
            Cookie(
                cookie_name=Env.current().session_cookie_name,
                signed_cookie=session_jwt,
                path="/",
                expires_in=str(expires_in),
                secure=True,
                http_only=True,
                same_site="None",
            ),
            Cookie(
                cookie_name=Env.current().auth_cookie_name,
                signed_cookie="",
                path="/",
                expires_in="0",
                secure=True,
                http_only=True,
                same_site="None",
            ),
        ],
    )


@router.get("/connect/start")
async def connect_start(request: Request):
    logger.info("Incoming connect start request")
    decoded = await _validate_session_cookie(request)
    ref_id = decoded["ref_id"]
    cache_item = await cache_get(ref_id)
    if cache_item is None:
        logger.warning(f"Missing ref_id in cache: {ref_id}")
        raise HTTPException(status_code=401, detail="invalid_ref_id")
    cache_item_json = json.loads(cache_item)
    refresh_token = cache_item_json["refresh_token"]
    mrrt_response = await _get_mrrt(refresh_token)
    cache_item_json["mrrt_access_token"] = mrrt_response["access_token"]
    await cache_set(ref_id, json.dumps(cache_item_json))
    connected_accounts = await get_connected_apps(mrrt_response["access_token"])

    redirect_uri = None
    is_account_connected = any(acct["connection"] == Env.current().salesforce_connection_name for acct in connected_accounts)
    if not is_account_connected:
        redirect_uri = await connect_app(ref_id, mrrt_response["access_token"])
    status = "connected" if is_account_connected else "not-connected"
    logger.info(f"Account {status} to salesforce connection {Env.current().salesforce_connection_name}")
    return {
        "status": status,
        "redirect_uri": redirect_uri
    }


@router.get("/connect/continue")
async def connect_callback(request: Request):
    logger.info("Incoming connect continue request")
    connect_code = request.query_params.get("connect_code")
    # state = request.query_params.get("state")
    decode = await _validate_session_cookie(request)
    cache_item = await cache_get(decode["ref_id"])
    cache_item_json = json.loads(cache_item)
    auth_session = cache_item_json["auth_session"]
    mrrt_token = cache_item_json["mrrt_access_token"]
    response = await fetch_json(
        url = f"https://{Env.current().auth_domain}/me/v1/connected-accounts/complete",
        payload = {
            "auth_session": auth_session,
            "connect_code": connect_code,
            "redirect_uri": Env.current().connected_accounts_redirect_url,
        },
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {mrrt_token}"
        }
    )
    return JSONResponse(status_code=200,
                        content= {
                            "connection": response["connection"],
                            "id": response["id"],
                        })


@router.post("/exchange", response_model=ExchangeResponse)
async def exchange(request: Request, body: ExchangeRequest):
    logger.info(f"Incoming exchange request: ref_id = {body.ref_id}, connection = {body.connection}")
    cache_key = f"{body.ref_id}-{body.connection}"
    cached_federated_token = await cache_get(cache_key)
    if cached_federated_token:
        data = json.loads(cached_federated_token)
        return ExchangeResponse(access_token=data["access_token"])

    session = await cache_get(body.ref_id)
    if session is None:
        raise HTTPException(status_code=401, detail="invalid_ref_id")

    cached_session = json.loads(session)
    access_token = cached_session.get("access_token")
    if not access_token:
        logger.error(f"Missing access_token: ref_id = {body.ref_id}, connection = {body.connection}")
        raise HTTPException(status_code=401, detail="invalid_ref_id")

    cte_token = await _custom_token_exchange(access_token)
    if cte_token is None:
        logger.error(f"Missing cte_token: ref_id = {body.ref_id}, connection = {body.connection}")
        raise HTTPException(status_code=401, detail="no valid CTE token")

    try:
        payload = {
            "grant_type": "urn:auth0:params:oauth:grant-type:token-exchange:federated-connection-access-token",
            "client_id": Env.current().agent_client_id,
            "client_secret": Env.current().agent_client_secret,
            "subject_token": cte_token["access_token"],
            "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
            "connection": body.connection,
            "requested_token_type": "http://auth0.com/oauth/token-type/federated-connection-access-token",
        }
        response = await fetch_json(
            url=f"https://{Env.current().auth_domain}/oauth/token",
            payload=payload,
            headers={"Content-Type": "application/json"},
        )
        ttl = int(Env.current().session_cookie_max_age)
        await cache_set(cache_key, json.dumps(response), ttl=ttl)
        return ExchangeResponse(access_token=response["access_token"])
    except Exception:
        logger.exception(f"Federated token exchange failed  ref_id={body.ref_id}  connection={body.connection}")
        raise HTTPException(status_code=502, detail="federated_exchange_failed")




@router.post("/validate", response_model=ValidateResponse)
async def validate(request: Request):
    logger.info("Incoming validate request")
    decoded = await _validate_session_cookie(request)

    return ValidateResponse(
        ref_id=decoded["ref_id"],
    )


@router.get("/userinfo")
async def userinfo(request: Request):
    logger.info("Incoming userinfo request")
    endpoint = f"https://{Env.current().auth_domain}/userinfo"
    ref_id = request.headers.get("x-identity-ref-id")
    if not ref_id:
        logger.error("Missing x-identity-ref-id")
        raise HTTPException(status_code=401, detail="Unauthorized")
    cached = await cache_get(ref_id)
    if cached is None:
        logger.error(f"Missing cached entry for the ref_id {ref_id}")
        raise HTTPException(status_code=401, detail="Unauthorized")
    cached = json.loads(cached)
    access_token = cached["access_token"]
    if not access_token:
        logger.error(f"Missing cached access token for the ref_id {ref_id}")
        raise HTTPException(status_code=401, detail="Unauthorized")
    res = await fetch_json(
        url = endpoint,
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {access_token}"
        }
    )

    return {
        "sub": res["sub"],
        "name": res["name"],
        "email": res["email"],
    }



### Helper functions ###
def _generate_pkce_pair() -> tuple[str, str]:
    code_verifier = secrets.token_urlsafe(32)
    code_challenge = (
        base64.urlsafe_b64encode(
            hashlib.sha256(code_verifier.encode("ascii")).digest()
        )
        .rstrip(b"=")
        .decode("ascii")
    )
    return code_verifier, code_challenge


async def _generate_ref_id() -> str:
    for _ in range(10):
        ref_id = secrets.token_urlsafe(32)
        if await cache_get(ref_id) is None:
            return ref_id
    raise RuntimeError("failed to generate unique ref_id")


async def _validate_session_cookie(request: Request) -> dict:
    signed_cookie = request.cookies.get(Env.current().session_cookie_name)
    if not signed_cookie:
        logger.warning("Session cookie not included in request.")
        raise HTTPException(status_code=401, detail="missing_session")

    try:
        decoded = jwt.decode(
            signed_cookie, Env.current().cookie_secret, algorithms=["HS256"]
        )
    except jwt.ExpiredSignatureError:
        logger.warning("Expired session cookie.")
        raise HTTPException(status_code=401, detail="expired_session")
    except jwt.PyJWTError:
        logger.warning("Error occurred while validating the session cookie.")
        raise HTTPException(status_code=401, detail="invalid_session")

    ref_id = decoded.get("ref_id")

    if ref_id:
        if await cache_get(ref_id) is None:
            logger.warning("ref_id does not exist in cache.")
            raise HTTPException(status_code=401, detail="invalid_session")

        return decoded

    raise HTTPException(status_code=401, detail="invalid_session")


async def _custom_token_exchange(access_token):
    url = f"https://{Env.current().auth_domain}/oauth/token"
    response = await fetch_json(
        url = url,
        payload = {
            "grant_type": Env.current().cte_grant_type,
            "client_id": Env.current().agent_client_id,
            "client_secret": Env.current().agent_client_secret,
            "subject_token": access_token,
            "subject_token_type": Env.current().cte_subject_token_type,
            "audience": Env.current().mcp_audience,
            "scope": Env.current().cte_scope,
        }
    )

    ret_object = {
        "access_token": response["access_token"],
        "scope": response["scope"],
        "expires_in": response["expires_in"],
        "token_type": response["issued_token_type"],
    }
    return ret_object


async def _get_mrrt(refresh_token):
    response = await fetch_json(
        url = f"https://{Env.current().auth_domain}/oauth/token",
        payload = {
            "grant_type": "refresh_token",
            "client_id": Env.current().client_id,
            "client_secret": Env.current().client_secret,
            "refresh_token": refresh_token,
            "audience": Env.current().myaccount_audience,
            "scope": Env.current().mrrt_scope,
        },
        headers = {
            "Content-Type": "application/json",
        }
    )

    return {
        "access_token": response["access_token"],
        "id_token": response["id_token"],
        "expires_in": response["expires_in"],
        "scope": response["scope"],
        "token_type": response["token_type"]
    }

import traceback
from dataclasses import dataclass
from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from typing import Optional

from okta.tdi.external.api.common import user_host
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.http import fetch_json
from okta.tdi.external.common.utils import logger, filter_none, safe_len

log = logger(__name__)

router = APIRouter()


@dataclass
class AuthStartRequest:
    redirect_uri: str
    scopes: str
    audience: str
    prompt: str


@dataclass
class SignedStateCookie:
    cookie_name: str
    signed_cookie: str
    path: str
    expires_in: str
    secure: bool
    http_only: bool
    same_site: str


@dataclass
class AuthStartResponse:
    authorize_url: str
    signed_state_cookie: SignedStateCookie


@dataclass
class AuthCallbackResponse:
    id_token: str
    ref_id: str


def auth_metadata(request: Request) -> dict:
    return filter_none({
        "user_host": user_host(request),
        "has_state_param": safe_len(request.query_params.get("state")) > 0,
        "has_connect_code_param": safe_len(request.query_params.get("connect_code")) > 0,
        "has_state_cookie": safe_len(request.cookies.get("state")) > 0,
        "has_session_cookie": safe_len(request.cookies.get("session_id")) > 0
    })


@router.get("/start", status_code=status.HTTP_302_FOUND)
async def auth_start(request: Request) -> RedirectResponse:
    try:
        log.info("Incoming auth start request {}".format(auth_metadata(request)))
        idgw_url = f"{Env.current().idgw_server_url}/v1/authorize"
        response = await fetch_json(
            url=idgw_url,
            payload={
                "redirect_uri": Env.current().auth_redirect_url,
                "scopes": "openid profile email offline_access",
                "audience": Env.current().auth_audience,
                # "prompt": "none"
            }
        )
        cookie = SignedStateCookie(**response["signed_state_cookie"])
        redirect = RedirectResponse(
            url=response["authorize_url"],
            status_code=status.HTTP_302_FOUND,
        )
        redirect.set_cookie(
            key=cookie.cookie_name,
            value=cookie.signed_cookie,
            path=cookie.path,
            max_age=int(cookie.expires_in),
            secure=cookie.secure,
            httponly=cookie.http_only,
            samesite=cookie.same_site,
        )
        log.info("Auth start successful, sending redirect")
        return redirect
    except:
        log.error(traceback.format_exc())
        raise


@router.get("/start/callback", status_code=status.HTTP_302_FOUND)
async def auth_start_callback(
    request: Request,
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    error_description: Optional[str] = Query(default=None),
) -> RedirectResponse:
    log.info("Incoming Auth0 callback request: {}".format(auth_metadata(request)))
    callback_url = Env.current().connected_account_redirect_url
    try:
        if error:
            log.error("Auth0 callback error: %s - %s", error, error_description)
            raise HTTPException(status_code=401, detail=f"error: {error}")

        if not code or not state:
            log.error("Auth0 callback error: missing code or state parameter")
            raise HTTPException(status_code=401, detail="missing code or state parameter")

        state_cookie = request.cookies.get("state")
        if not state_cookie:
            log.error("Auth0 callback error: missing state cookie")
            raise HTTPException(status_code=401, detail="missing state cookie")

        idgw_url = f"{Env.current().idgw_server_url}/v1/token"
        response = await fetch_json(
            url=idgw_url,
            payload={"code": code, "state": state},
            headers={"Cookie": f"state={state_cookie}"},
        )
        log.info(f"Auth0 callback got {safe_len(response.get('signed_cookies'))} signed cookies")
        redirect = RedirectResponse(
            url=callback_url,
            status_code=status.HTTP_302_FOUND,
        )
        for cookie_data in response.get("signed_cookies", []):
            cookie = SignedStateCookie(**cookie_data)
            redirect.set_cookie(
                key=cookie.cookie_name,
                value=cookie.signed_cookie,
                path=cookie.path,
                max_age=int(cookie.expires_in),
                secure=cookie.secure,
                httponly=cookie.http_only,
                samesite=cookie.same_site,
            )
        log.info(f"Auth0 callback successful, sending redirect: url = {callback_url}")
        return redirect
    except HTTPException:
        raise
    except Exception:
        log.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail="internal server error")


@router.get("/connected-accounts/connect")
async def connect_account(request: Request) -> RedirectResponse:
    log.info("Incoming start connect account request: {}".format(auth_metadata(request)))
    endpoint = f"{Env.current().idgw_server_url}/v1/connect/start"
    try:
        response = await fetch_json(url=endpoint, cookies=request.cookies)

        url = Env.current().support_site_url if response["status"] == "connected" \
            else response["redirect_uri"]

        redirect_response = RedirectResponse(
            url=url,
            status_code=status.HTTP_302_FOUND)
        log.info(f"Start connect account successful, status = {response['status']}, sending redirect: url = {url}")
        return redirect_response
    except Exception:
        raise HTTPException(status_code=500, detail="internal server error")


@router.get("/connected-accounts/connect/continue")
async def connect_account_continue(request: Request) -> RedirectResponse:
    log.info("Incoming continue connect account request: {}".format(auth_metadata(request)))
    endpoint = f"{Env.current().idgw_server_url}/v1/connect/continue"
    try:
        connect_code = request.query_params.get("connect_code", None)
        state = request.query_params.get("state", None)
        url = f"{endpoint}?connect_code={connect_code}&state={state}"
        await fetch_json(url=url, cookies=request.cookies)
        redirect_url = f"{Env.current().support_site_url}/s/"  # https://support.clouditude.com/help/s/
        log.info(f"Continue connect account successful, sending redirect: url = {redirect_url}")
        return RedirectResponse(
            url=redirect_url,
            status_code=status.HTTP_302_FOUND
        )
    except Exception:
        raise HTTPException(status_code=500, detail="internal server error")


@router.get("/sf-session")
async def set_sf_session(active: bool = True) -> JSONResponse:
    """
    Called by the widget to set or clear the Salesforce session flag cookie.
    The middleware reads this cookie: if absent or cleared, is_authenticated is forced False.
    """
    response = JSONResponse({"status": "ok"})
    if active:
        response.set_cookie(
            key="sf_session",
            value="1",
            path="/",
            max_age=365 * 24 * 3600,
            secure=True,
            httponly=False,
            samesite="none",
        )
    else:
        # Set blank value (do NOT delete) so the browser keeps sending the cookie.
        # delete_cookie removes it entirely; an absent cookie won't match the
        # middleware's blank-check, causing the logout guard to silently pass.
        response.set_cookie(
            key="sf_session",
            value="",
            path="/",
            max_age=365 * 24 * 3600,
            secure=True,
            httponly=False,
            samesite="none",
        )
    return response


@router.get("/userinfo")
async def userinfo(request: Request):
    try:
        if request.cookies.get("session-id"):
            endpoint = f"{Env.current().idgw_server_url}/v1/userinfo"
        res = await fetch_json(
            url=endpoint,
            headers = {
                "x-identity-ref-id": request.headers.get("x-identity-ref-id"),
            }
        )
        ret = {
            "logged_in": True,
            "sub": res["sub"],
            "name": res["name"],
            "email": res["email"],
        }
        return ret
    except Exception:
        raise HTTPException(status_code=401, detail="Unauthorized")



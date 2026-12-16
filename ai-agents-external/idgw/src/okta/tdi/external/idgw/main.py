import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI

from okta.tdi.external.common.aws.secrets import get_secret
from okta.tdi.external.common.cache.client import close_cache_client
from okta.tdi.external.common.env import Env
from okta.tdi.external.idgw.routes.v1.auth import router as auth_router

load_dotenv()


def init_env():
    Env.set_current(
        default_env={
            "service_name": "idgw",
            "auth_cookie_name": "state",
            "session_cookie_name": "session-id",
            "auth_cookie_max_age": 600,
            "session_cookie_max_age": 900,
            "cookie_secret": lambda: get_secret(os.getenv("COOKIE_SECRET_NAME")),
            "client_secret": lambda: get_secret(os.getenv("CLIENT_SECRET_NAME")),
            "agent_client_secret": lambda: get_secret(os.getenv("AGENT_CLIENT_SECRET_NAME")),
            "auth_issuer": "",
        },
        os_env={
            "auth_domain": "AUTH_DOMAIN",
            "aws_region": "AWS_REGION",
            "client_id": "CLIENT_ID",
            "agent_client_id": "AGENT_CLIENT_ID",
            "cache_uri": "CACHE_URI",
            "auth_cookie_name": "AUTH_COOKIE_NAME",
            "session_cookie_name": "SESSION_COOKIE_NAME",
            "auth_cookie_max_age": "AUTH_COOKIE_MAX_AGE",
            "session_cookie_max_age": "SESSION_COOKIE_MAX_AGE",
            "auth_audience": "AUTH_AUDIENCE",
            "mcp_audience": "MCP_AUDIENCE",
            "myaccount_audience": "MYACCOUNT_AUDIENCE",
            "cte_grant_type": "CTE_GRANT_TYPE",
            "cte_scope": "CTE_SCOPE",
            "cte_subject_token_type": "CTE_SUBJECT_TOKEN_TYPE",
            "mrrt_scope": "MRRT_SCOPE",
            "connected_accounts_redirect_url": "CONNECTED_ACCOUNTS_REDIRECT_URL",
            "salesforce_connection_name": "SF_CONNECTION_NAME",
        },
        ssm_env={
            "prefix": os.getenv("SSM_PREFIX"),
            "parameters": {
                "auth_domain": "AuthDomain",
                "client_id": "ClientId",
                "auth_audience": "AuthAudience",
                "auth_issuer": "AuthIssuer",
                "auth_cookie_name": "AuthCookieName",
                "session_cookie_name": "SessionCookieName",
                "auth_cookie_max_age": "AuthCookieMaxAge",
                "session_cookie_max_age": "SessionCookieMaxAge",
            }
        } if os.getenv("SSM_PREFIX") is not None else None,
        secrets_env={
            "secrets_name": os.getenv("APP_CONFIG_SECRET_NAME"),
            "parameters": {
                "cache_uri": "CACHE_URI",
            }
        } if os.getenv("APP_CONFIG_SECRET_NAME") is not None else None,
    )
    Env.current().print()


init_env()


@asynccontextmanager
async def lifespan(this: FastAPI):
    yield
    await close_cache_client()


app = FastAPI(
    lifespan=lifespan,
    docs_url=None,      # Disables Swagger UI
    redoc_url=None,     # Disables Redoc
    openapi_url=None
)

app.include_router(auth_router, prefix="/v1", tags=["Auth"])


@app.get("/healthz")
async def healthz():
    return {"status": "OK"}

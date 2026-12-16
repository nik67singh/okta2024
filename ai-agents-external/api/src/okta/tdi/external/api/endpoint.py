import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from prometheus_client import make_asgi_app

from okta.tdi.external.api.middleware.validation import SessionCookieMiddleware

from okta.tdi.external.api.routes.v1.chat import router as v1_chat_router
from okta.tdi.external.api.routes.v1.auth import router as v1_auth_router
from okta.tdi.external.api.routes.v1.status import router as v1_status_router
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.http import http_client
from okta.tdi.external.common.agent.client import agent_client, HTTPX_MAX_CONNECTIONS, READYZ_THRESHOLD
from okta.tdi.external.common.metrics import GaugeMetrics, get_gauge
from okta.tdi.external.common.utils import logger

log = logger(__name__)


def init_env():
    Env.set_current(
        default_env={
            "service_name": "api",
            "session_cookie_name": "session-id",
            "anon_rate_enabled": "true",
            "anon_rate": "0.00023,20"  # ~20 requests per day per host, if adjusting, adjust both numbers rps = burst / (24 * 3600)
        },
        os_env={
            "aws_region": "AWS_REGION",  # required by AWS SDK for some services
            "agent_graph_id": "AGENT_GRAPH_ID",
            "agent_server_url": "AGENT_SERVER_URL",
            "agent_api_key": "AGENT_API_KEY",
            "idgw_server_url": "IDGW_SERVER_URL",
            "session_cookie_name": "SESSION_COOKIE_NAME",
            "auth_redirect_url": "AUTH_REDIRECT_URL",
            "connected_account_redirect_url": "CONNECTED_ACCOUNT_REDIRECT_URL",
            "auth_audience": "AUTH_AUDIENCE",
            "anon_rate_enabled": "ANON_RATE_ENABLED",
            "anon_rate": "ANON_RATE",
            # the settings below are set through OS ENV in local runs but in deployed env either come from SSM or Secrets Manager
            "cache_uri": "CACHE_URI",
            "support_site_url": "SUPPORT_SITE_URL",
        },
        ssm_env={
            "prefix": os.getenv("SSM_PREFIX"),
            "parameters": {
                "feature_flag": "FeatureFlag"  # a placeholder
            }
        } if os.getenv("SSM_PREFIX") is not None else None,
        secrets_env={
            "secrets_name": os.getenv("APP_CONFIG_SECRET_NAME"),
            "parameters": {
                "cache_uri": "CACHE_URI"
            }
        } if os.getenv("APP_CONFIG_SECRET_NAME") is not None else None
    )
    Env.current().print()


@asynccontextmanager
async def lifespan(this: FastAPI):
    yield
    if http_client.cache_info().currsize > 0:
        if not http_client().closed:
            log.info("Closing cached http client")
            await http_client().close()
    if agent_client.cache_info().currsize > 0:
        log.info("Closing cached agent client")
        await agent_client().aclose()


init_env()


app = FastAPI(
    lifespan=lifespan,
    docs_url=None,      # Disables Swagger UI
    redoc_url=None,     # Disables Redoc
    openapi_url=None
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, e: RequestValidationError):
    log.error(e)
    return JSONResponse(
        status_code=422,
        content={"message": "Invalid request parameters provided."},
    )

CORS_ORIGIN_REGEX = r"https://.*\.(salesforce|force|okta|clouditude|trexcloud)\.com|https://okta--sit\.sandbox\.my\.site\.com|http://localhost(:[0-9]+)?"

app.add_middleware(SessionCookieMiddleware)

# CORSMiddleware must be added LAST so it becomes the outermost layer.
# Any middleware added before it (e.g. SessionCookieMiddleware) may return
# responses directly without calling call_next — those responses must still
# pass through CORS to get the Access-Control-Allow-Origin header.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=CORS_ORIGIN_REGEX,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_credentials=True,
    allow_headers=["*"],
    expose_headers=[],
)

app.mount("/metrics", make_asgi_app())
#from okta.tdi.external.api.middleware.validation import MockAuthenticatedUserMiddleware
#app.add_middleware(MockAuthenticatedUserMiddleware)


app.include_router(v1_chat_router, prefix="/v1/chat", tags=["Chat"])
app.include_router(v1_auth_router, prefix="/v1/auth", tags=["Auth"])
app.include_router(v1_status_router, prefix="/v1/status", tags=["Status"])


@app.get("/healthz", status_code=status.HTTP_200_OK)
async def healthz():
    """
    Health check endpoint, primarily for K8S readiness/liveness probes.
    TODO: DON'T EXPOSE IT OUTSIDE THE K8S CLUSTER
    """
    return {"status": "OK"}


@app.get("/readyz", status_code=status.HTTP_200_OK)
async def readyz():
    g = get_gauge(GaugeMetrics.active_backend_calls)
    current = int(g._value.get()) if g is not None else 0
    return {"status": "OK", "active": current, "capacity": HTTPX_MAX_CONNECTIONS, "threshold": READYZ_THRESHOLD}

import asyncio
import threading
import time

import structlog
import uvicorn
from fastmcp import FastMCP
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.auth.config import InboundAuthConfig
from app.auth.context import RequestAuth, request_auth
from app.auth.manager import AuthManager
from app.auth.middleware import OktaJwtConfig, OktaJwtValidator, extract_token
from app.services import ServiceNowClient
from app.tools.hr_cases import HrCaseTools
from app.tools.hr_forms import HrFormTools
from app.tools.prepare_case import PrepareCaseTools
from app.tools.incidents import IncidentTools
from app.tools.users import UserTools
from app.utils.config import load_config
from app.utils.logging import setup_logging

logger = structlog.get_logger(__name__)


# ── Auth middleware class ────────────────────────────────────────────────────

class InboundAuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, validator: OktaJwtValidator):
        super().__init__(app)
        self.validator = validator

    async def dispatch(self, request: Request, call_next):
        # Public paths — no auth required
        if request.url.path in ("/health", "/servicenow/health"):
            return await call_next(request)

        # Protected paths — validate Bearer token
        auth_header = request.headers.get("Authorization")
        token = extract_token(auth_header)

        if not token:
            return JSONResponse(
                content={"error": "unauthorized", "message": "Missing or invalid Authorization header."},
                status_code=401,
            )

        try:
            payload = self.validator.validate_token(token)
        except Exception as e:
            logger.error("Token validation failed", error=str(e))
            return JSONResponse(
                content={"error": "unauthorized", "message": "Invalid or expired token."},
                status_code=401,
            )

        # Require X-App-Token header (ServiceNow access token from IDGW)
        app_token = request.headers.get("X-App-Token", "").strip()
        if not app_token:
            return JSONResponse(
                content={"error": "bad_request", "message": "X-App-Token header is required."},
                status_code=400,
            )

        request.state.token_payload = payload
        user_email = payload.get("user_email") or payload.get("sub")
        logger.info("Auth OK", user=user_email, path=request.url.path)

        # Set request-scoped context with app token for ServiceNow calls
        token_reset = request_auth.set(RequestAuth(app_token=app_token, okta_token=token))
        try:
            return await call_next(request)
        finally:
            request_auth.reset(token_reset)


# ── Build inbound auth validator ─────────────────────────────────────────────

def _build_validator(cfg: InboundAuthConfig | None) -> OktaJwtValidator | None:
    if cfg is None or not cfg.enabled:
        return None

    if not cfg.domain:
        raise ValueError("INBOUND_AUTH_ENABLED=true but INBOUND_AUTH_DOMAIN is not set")

    okta_cfg = OktaJwtConfig(
        domain=cfg.domain,
        audience=cfg.audience,
        issuer=cfg.issuer or f"https://{cfg.domain}",
        enabled=True,
        jwks_uri=cfg.jwks_uri,
    )

    return OktaJwtValidator(okta_cfg)


# ── App factory ──────────────────────────────────────────────────────────────

def create_app():
    """Create and configure the MCP server and ASGI app."""
    config = load_config()

    mcp = FastMCP("servicenow")

    auth = AuthManager()
    client = ServiceNowClient(config, auth)

    IncidentTools(client).register(mcp)
    UserTools(client).register(mcp)
    HrCaseTools(client).register(mcp)
    HrFormTools.from_config(client, config.catalog, config.valkey, ticket_url_fn=config.hr_ticket_url).register(mcp)
    prepare_tools = PrepareCaseTools.from_config(config.bedrock, config.catalog, config.valkey)
    prepare_tools.register(mcp)

    # ── Bedrock cold-start mitigation ────────────────────────────────────────
    # Bedrock can be cold on the first call after deploy/idle (the ~60s symptom).
    # Warm it once at startup (non-blocking) and keep it warm by re-warming on the
    # health check, which ECS hits frequently. Self-throttled to once per 210s.
    _WARM_INTERVAL = 210  # seconds (3.5 min), matching the kendra-mcp pattern
    _warm_state = {"last": 0.0}

    threading.Thread(target=prepare_tools.warmup, name="bedrock-warmup", daemon=True).start()

    async def _keep_warm() -> None:
        now = time.monotonic()
        if now - _warm_state["last"] < _WARM_INTERVAL:
            return
        _warm_state["last"] = now  # claim the slot before awaiting to avoid pile-up
        # invoke() is synchronous (boto3) — run off the event loop.
        await asyncio.to_thread(prepare_tools.warmup)

    @mcp.custom_route("/health", methods=["GET"])
    async def health_check(request: Request):
        await _keep_warm()
        return JSONResponse({"status": "ok", "service": "servicenow-mcp"})

    @mcp.custom_route("/servicenow/health", methods=["GET"])
    async def health_check_prefixed(request: Request):
        await _keep_warm()
        return JSONResponse({"status": "ok", "service": "servicenow-mcp"})

    @mcp.custom_route("/servicenow/tools/inspect", methods=["GET"])
    async def tools_inspect(request: Request):
        """Endpoint to inspect available tools."""
        tools_info = []
        tool_list = await mcp.list_tools()
        for tool in tool_list:
            tools_info.append({
                'name': tool.name,
                'description': tool.description,
                'parameters': tool.parameters
            })
        return JSONResponse({"tools": tools_info})

    # Build inbound auth middleware
    validator = _build_validator(config.inbound_auth)
    middleware = []
    if validator:
        logger.info("Inbound auth enabled — adding JWT validation middleware")
        middleware.append(Middleware(
            InboundAuthMiddleware,
            validator=validator,
        ))
    else:
        logger.warning("Inbound auth DISABLED — all endpoints are publicly accessible")

    asgi_app = mcp.http_app(path="/servicenow/mcp", middleware=middleware, stateless_http=True)

    return config, mcp, asgi_app


# ── Module-level app (created lazily by uvicorn string import) ───────────────

_config, _mcp, app = create_app()


# ── Entrypoint ───────────────────────────────────────────────────────────────

def main() -> None:
    setup_logging()
    if _config.transport_host:
        uvicorn.run(
            "app.server:app",
            host=_config.transport_host,
            port=_config.transport_port,
            log_level="info",
        )
    else:
        _mcp.run()


if __name__ == "__main__":
    main()

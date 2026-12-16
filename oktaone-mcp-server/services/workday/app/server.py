from __future__ import annotations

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
from app.services import WorkdayClient
from app.tools.adjust_time_off import AdjustTimeOffTool
from app.tools.change_business_title import ChangeBusinessTitleTool
from app.tools.change_home_address import ChangeHomeAddressTool
from app.tools.change_preferred_name import ChangePreferredNameTool
from app.tools.enter_time_off import EnterTimeOffTool
from app.tools.get_employment_verification_letter import GetEmploymentVerificationLetterTool
from app.tools.get_expense_status import GetExpenseStatusTool
from app.tools.get_leave_balance import GetLeaveBalanceTool
from app.utils.config import load_config
from app.utils.logging import setup_logging

logger = structlog.get_logger(__name__)


# ── Auth middleware ───────────────────────────────────────────────────────────

class InboundAuthMiddleware(BaseHTTPMiddleware):
    """Auth middleware for the Workday MCP.

    validator=<OktaJwtValidator>  — production: JWT signature verified,
                                    X-Employee-ID ignored (impersonation blocked).
    validator=None                — dev (INBOUND_AUTH_ENABLED=false): JWT accepted
                                    without signature check, X-Employee-ID honored.
    """

    def __init__(self, app, validator: OktaJwtValidator | None):
        super().__init__(app)
        self.validator = validator

    async def dispatch(self, request: Request, call_next):
        if request.url.path in ("/health", "/workday/health"):
            return await call_next(request)

        token = extract_token(request.headers.get("Authorization"))
        if not token:
            return JSONResponse(
                content={"error": "unauthorized", "message": "Missing or invalid Authorization header."},
                status_code=401,
            )

        employee_id_override = None
        if self.validator:
            try:
                payload = self.validator.validate_token(token)
            except Exception as e:
                logger.error("Token validation failed", error=str(e))
                return JSONResponse(
                    content={"error": "unauthorized", "message": "Invalid or expired token."},
                    status_code=401,
                )
            user_email = payload.get("user_email") or payload.get("sub")
            logger.info("Auth OK", user=user_email, path=request.url.path)
        else:
            employee_id_override = request.headers.get("X-Employee-ID", "").strip() or None
            logger.debug("Dev auth — JWT not validated", employee_id_override=employee_id_override)

        # Require X-App-Token header (Workday access token from upstream
        # orchestrator's OAuth STS Token Exchange)
        app_token = request.headers.get("X-App-Token", "").strip()
        if not app_token:
            return JSONResponse(
                content={"error": "bad_request", "message": "X-App-Token header is required."},
                status_code=400,
            )

        token_reset = request_auth.set(RequestAuth(
            app_token=app_token,
            okta_token=token,
            employee_id_override=employee_id_override,
        ))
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

    mcp = FastMCP("workday")

    auth = AuthManager()
    client = WorkdayClient(config, auth)

    AdjustTimeOffTool(client).register(mcp)
    ChangeBusinessTitleTool(client).register(mcp)
    ChangeHomeAddressTool(client).register(mcp)
    ChangePreferredNameTool(client).register(mcp)
    EnterTimeOffTool(client).register(mcp)
    GetEmploymentVerificationLetterTool(client).register(mcp)
    GetExpenseStatusTool(client).register(mcp)
    GetLeaveBalanceTool(client).register(mcp)

    @mcp.custom_route("/health", methods=["GET"])
    async def health_check(request: Request):
        return JSONResponse({"status": "ok", "service": "workday-mcp"})

    @mcp.custom_route("/workday/health", methods=["GET"])
    async def health_check_prefixed(request: Request):
        return JSONResponse({"status": "ok", "service": "workday-mcp"})

    @mcp.custom_route("/workday/tools/inspect", methods=["GET"])
    async def tools_inspect(request: Request):
        tools_info = []
        tool_list = await mcp.list_tools()
        for tool in tool_list:
            tools_info.append({
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            })
        return JSONResponse({"tools": tools_info})

    validator = _build_validator(config.inbound_auth)
    if validator:
        logger.info("Inbound auth enabled — JWT validation active, X-Employee-ID ignored")
    else:
        logger.warning("Inbound auth DISABLED — JWT not validated, X-Employee-ID accepted")
    middleware = [Middleware(InboundAuthMiddleware, validator=validator)]

    asgi_app = mcp.http_app(path="/workday/mcp", middleware=middleware, stateless_http=True)

    return config, mcp, asgi_app


# ── Module-level app (created lazily by uvicorn string import) ───────────────

_config, _mcp, app = create_app()


# ── Entrypoint ───────────────────────────────────────────────────────────────

def main() -> None:
    setup_logging()
    uvicorn.run(
        "app.server:app",
        host=_config.transport_host,
        port=_config.transport_port,
        log_level="info",
    )


if __name__ == "__main__":
    main()

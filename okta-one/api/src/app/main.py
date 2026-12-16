from __future__ import annotations

from contextlib import AsyncExitStack, asynccontextmanager
from typing import TYPE_CHECKING

from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from observability import get_logger

from app.api.v1.routers import auth as auth_router
from app.api.v1.routers import agent_auth as agent_auth_router
from app.api.v1.routers import connectors as connectors_router
from app.api.v1.routers import health as health_router
from app.api.v1.routers import langgraph as langgraph_router
from app.api.v1.routers import servicenow as servicenow_router
from app.api.v2.routers import langgraph as langgraph_v2_router
from app.connectors import build_registry
from app.core.async_redis import create_async_redis_client
from app.core.config import settings
from app.core.exceptions import add_exception_handlers
from app.core.logging import RequestContextMiddleware, configure_logging
from app.core.redis import create_redis_client
from app.mcp.auth import missing_mcp_auth_settings
from app.mcp.mount import McpMount
from app.mcp.services import McpServices
from app.middleware.auth import AuthMiddleware
from app.middleware.auth_hydration import AuthHydrationMiddleware
from app.middleware.metrics import MetricsMiddleware
from app.services.auth_store import build_auth_store
from app.services.feedback_repository import FeedbackRepository
from app.services.hitl_thread_lock import HitlThreadLock
from app.services.langgraph_client import LangGraphClient
from app.services.okta_agent_delegation import OktaAgentDelegation
from app.services.okta_auth import OktaAuth
from app.services.slack_agent import SlackAgentRunner, make_slack_turn_listener
from app.services.slack_client import SlackClient
from app.services.slack_feedback import SlackFeedbackHandler
from app.services.slack_hitl import SlackHitlHandler
from app.services.slack_home import SlackHomeHandler
from app.services.slack_repository import SlackRepository
from app.services.slack_socket import SlackSocketRunner
from app.services.turn_listeners import ORIGIN_SLACK, TurnListeners

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from starlette.responses import Response


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and shutdown lifecycle.

    Initializes Redis, auth services, token store, and connector registry.
    """
    configure_logging(settings)
    log = get_logger()

    # Validate required auth configuration
    missing = settings.validate_required_for_auth()
    if missing:
        log.error("Missing required configuration at startup", keys=missing)
        raise RuntimeError(f"Missing configuration: {', '.join(missing)}")
    # MCP is optional: incomplete MCP settings turn the feature off, not the api.
    if settings.mcp_enabled and (mcp_missing := missing_mcp_auth_settings(settings)):
        log.error("MCP endpoint is off: configuration is incomplete", keys=mcp_missing)
    if settings.mcp_xaa_delegation_enabled and (delegation_missing := settings.missing_mcp_xaa_delegation_settings()):
        log.error("MCP XAA delegation is off: configuration is incomplete", keys=delegation_missing)

    # Initialize Redis (sync for services, async for middleware)
    redis_client = create_redis_client(settings)
    async_redis = await create_async_redis_client(settings)

    # Wire up services on app.state so dependencies can access them
    app.state.settings = settings
    app.state.redis = redis_client
    app.state.async_redis = async_redis
    app.state.okta_auth = OktaAuth(settings)
    app.state.okta_agent_delegation = OktaAgentDelegation(settings)
    app.state.auth_store = build_auth_store(redis_client, async_redis, settings)
    app.state.langgraph = LangGraphClient(settings)
    app.state.hitl_thread_lock = HitlThreadLock(redis_client)
    # Surfaces that need to hear about a completed web turn register below. Empty
    # unless something does, which is what keeps the streaming router free of any
    # per-surface knowledge.
    app.state.turn_listeners = TurnListeners()
    app.state.registry = build_registry(settings)

    # The middleware DB is optional — when DATABASE_URI is unset (e.g.
    # running the api without docker-compose, or test env) the api still
    # boots and feedback endpoints just no-op the persistence. Failures
    # opening the pool are logged but do not block startup.
    app.state.feedback_repo = None
    if settings.database_uri:
        try:
            feedback_repo = FeedbackRepository(settings.database_uri)
            await feedback_repo.open()
            app.state.feedback_repo = feedback_repo
        except Exception as exc:
            log.warning(
                "Middleware DB unavailable; feedback persistence disabled",
                error=str(exc),
            )

    # Slack surface — opt-in via SLACK_ENABLED. Failures are logged, not fatal:
    # the web UI and CLI must keep working if Slack is misconfigured.
    app.state.slack_client = None
    app.state.slack_socket = None
    app.state.slack_repo = None
    app.state.slack_home = None
    if settings.slack_enabled:
        if not settings.slack_bot_token:
            log.error("SLACK_ENABLED is true but SLACK_BOT_TOKEN is empty — Slack disabled")
        else:
            slack_client = SlackClient(settings)
            try:
                identity = await slack_client.auth_test()
                app.state.slack_client = slack_client
                log.info(
                    "Slack bot token verified",
                    slack_bot_user=identity.get("user"),
                    slack_team=identity.get("team"),
                )
            except Exception as exc:
                log.error("Slack bot token verification failed — Slack disabled", error=str(exc))

        # Identity + thread mapping live in the middleware DB. Without it Slack
        # cannot resolve users, so the surface stays disabled rather than serving
        # unauthenticated runs.
        if app.state.slack_client is not None:
            if not settings.database_uri:
                log.error("Slack enabled but DATABASE_URI is unset — Slack disabled")
                app.state.slack_client = None
            else:
                try:
                    slack_repo = SlackRepository(
                        settings.database_uri,
                        link_ttl_seconds=settings.slack_link_ttl_seconds,
                    )
                    await slack_repo.open()
                    app.state.slack_repo = slack_repo
                except Exception as exc:
                    log.error("Slack repository unavailable — Slack disabled", error=str(exc))
                    app.state.slack_client = None

        agent_runner = None
        hitl_handler = None
        feedback_handler = None
        if app.state.slack_client is not None and app.state.slack_repo is not None:
            # Same HitlThreadLock instance the message path and the web routers
            # use — a resume triggered from a Slack click and a plain message on
            # the same LGP thread must contend for one lock, not two.
            hitl_handler = SlackHitlHandler(
                slack_client=app.state.slack_client,
                slack_repo=app.state.slack_repo,
                langgraph=app.state.langgraph,
                auth_store=app.state.auth_store,
                okta_auth=app.state.okta_auth,
                delegation=app.state.okta_agent_delegation,
                registry=app.state.registry,
                settings=settings,
                redis_client=redis_client,
                thread_lock=app.state.hitl_thread_lock,
            )
            # hitl_handler lets a second stray typed message during an active
            # form-modal pause cancel it the same way an explicit Cancel
            # click does (SlackHitlHandler.cancel_ask_user_pause) — see the
            # two-strike check in SlackAgentRunner.handle_message.
            agent_runner = SlackAgentRunner(
                slack_client=app.state.slack_client,
                slack_repo=app.state.slack_repo,
                langgraph=app.state.langgraph,
                auth_store=app.state.auth_store,
                okta_auth=app.state.okta_auth,
                delegation=app.state.okta_agent_delegation,
                registry=app.state.registry,
                settings=settings,
                redis_client=redis_client,
                thread_lock=app.state.hitl_thread_lock,
                turn_listeners=app.state.turn_listeners,
                hitl_handler=hitl_handler,
            )
            # A thread started in Slack must stay in step when the same
            # conversation continues in the web UI. Registered here, inside the
            # SLACK_ENABLED block, so the router never learns Slack exists.
            app.state.turn_listeners.register(
                ORIGIN_SLACK,
                make_slack_turn_listener(
                    slack_repo=app.state.slack_repo,
                    slack_client=app.state.slack_client,
                ),
            )
            # Kept on app.state as well as handed to the transport: the login
            # callback republishes the Home tab once an account link lands, so
            # the tab flips to its signed-in state without the user reopening it.
            app.state.slack_home = SlackHomeHandler(
                slack_client=app.state.slack_client,
                slack_repo=app.state.slack_repo,
                auth_store=app.state.auth_store,
                settings=settings,
                agent_runner=agent_runner,
                registry=app.state.registry,
                # Both only for forcing a connector STS re-exchange when
                # ServiceNow rejects a stored token, same as the web router does.
                redis_client=redis_client,
                delegation=app.state.okta_agent_delegation,
            )
            feedback_handler = SlackFeedbackHandler(
                slack_client=app.state.slack_client,
                slack_repo=app.state.slack_repo,
                langgraph=app.state.langgraph,
                auth_store=app.state.auth_store,
                okta_auth=app.state.okta_auth,
                delegation=app.state.okta_agent_delegation,
                registry=app.state.registry,
                settings=settings,
                redis_client=redis_client,
                feedback_repo=app.state.feedback_repo,
            )

        # Socket Mode is the transport for go-live (the cluster is behind the VPN
        # so Slack cannot reach a request URL). Slack caps an app at 10 concurrent
        # connections and each replica opens one — keep maxReplicas below that.
        if agent_runner is not None and settings.slack_app_token:
            socket_runner = SlackSocketRunner(
                app_token=settings.slack_app_token,
                slack_client=app.state.slack_client,
                redis_client=redis_client,
                agent_runner=agent_runner,
                hitl_handler=hitl_handler,
                home_handler=app.state.slack_home,
                feedback_handler=feedback_handler,
            )
            # Registered even when the first connect fails: start() then keeps
            # retrying in the background, and shutdown must reach close() to stop it.
            await socket_runner.start()
            app.state.slack_socket = socket_runner
        elif agent_runner is not None:
            log.error("Slack enabled but SLACK_APP_TOKEN is empty — no transport, Slack disabled")

    log.info(
        "Application started",
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        connectors=app.state.registry.ids(),
        slack_enabled=settings.slack_enabled,
        mcp_enabled=getattr(app.state, "mcp_mount", None) is not None,
    )
    async with AsyncExitStack() as mcp_stack:
        mcp_mount: McpMount | None = getattr(app.state, "mcp_mount", None)
        if mcp_mount is not None:
            await mcp_stack.enter_async_context(
                mcp_mount.run(
                    McpServices(
                        settings=settings,
                        redis=redis_client,
                        async_redis=async_redis,
                        okta_auth=app.state.okta_auth,
                        delegation=app.state.okta_agent_delegation,
                        auth_store=app.state.auth_store,
                        langgraph=app.state.langgraph,
                        hitl_thread_lock=app.state.hitl_thread_lock,
                        registry=app.state.registry,
                    )
                )
            )
        yield
    if app.state.slack_socket is not None:
        await app.state.slack_socket.close()
    if app.state.slack_repo is not None:
        await app.state.slack_repo.close()
    await async_redis.aclose()
    redis_client.close()
    if app.state.feedback_repo is not None:
        await app.state.feedback_repo.close()
    log.info("Application shutting down", app=settings.app_name)


def create_app() -> FastAPI:
    """Application factory.

    Returns a fully configured FastAPI instance. Using a factory makes it
    trivial to create fresh app instances in tests without side-effects.
    """
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Okta One API — enterprise-grade FastAPI backend for the "
            "Okta One AI Agent Hub.\n\n"
            "Handles Okta OIDC login (PKCE), OAuth STS token exchange "
            "for connector account linking, and proxies chat to LangGraph.\n\n"
            "## Auth flow\n"
            "1. `GET /api/v1/auth/login` — get Okta redirect URL\n"
            "2. User logs in at Okta — redirected to `/api/v1/auth/callback`\n"
            "3. Callback exchanges code, runs token exchange, sets session cookie\n"
            "4. All subsequent calls use the session cookie automatically\n\n"
            "## Testing in Swagger\n"
            "Public endpoints (health, login, callback) work without auth. "
            "For protected endpoints, complete the login flow first to get a "
            "session cookie, then Swagger will send it automatically."
        ),
        docs_url="/docs" if (settings.debug or settings.enable_docs) else None,
        redoc_url="/redoc" if (settings.debug or settings.enable_docs) else None,
        openapi_url="/openapi.json" if (settings.debug or settings.enable_docs) else None,
        lifespan=lifespan,
        openapi_tags=[
            {"name": "health", "description": "Service health checks"},
            {"name": "auth", "description": "Okta OIDC login, session management"},
            {
                "name": "connectors",
                "description": "Account linking for third-party apps (ServiceNow, Google, Jira)",
            },
            {"name": "servicenow", "description": "ServiceNow data endpoints (tickets)"},
            {"name": "chat", "description": "Chat proxy to LangGraph agent"},
            {"name": "langgraph", "description": "LangGraph thread + run proxy (Phase 1 stubs)"},
            {
                "name": "langgraph-v2",
                "description": "LangGraph HITL form endpoints (v2): structured interrupt form + form_values resume",
            },
        ],
    )

    # -----------------------------------------------------------------------
    # Middleware — registered last-to-first (last added = outermost/first to run)
    # -----------------------------------------------------------------------
    # Absolute innermost (runs last): auth hydration. This assumes the request
    # has already been authenticated and only hydrates path-scoped auth state
    # for route families such as chat and langgraph.
    app.add_middleware(AuthHydrationMiddleware)

    # Next innermost: Auth — session cookie / Bearer guard. Registered after
    # hydration so it runs before hydration and can bind AuthContext first.
    # It still runs AFTER CORS, meaning OPTIONS preflight requests are handled
    # by CORS before Auth ever sees them.
    app.add_middleware(AuthMiddleware)

    # Middle: CORS — handles preflight OPTIONS requests and adds CORS headers.
    # Must run before Auth so browsers can complete the preflight handshake.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=settings.cors_allow_methods,
        allow_headers=settings.cors_allow_headers,
    )

    # Second: RequestContext — clears stale structlog contextvars and binds
    # request_id (from CorrelationId), method, and path so every log line
    # carries them automatically. Registered before CorrelationId so it
    # executes after it (last-added = outermost = first to run).
    app.add_middleware(RequestContextMiddleware)

    # Outermost (runs first): CorrelationId — stamps every request with a
    # trace ID before any other middleware or handler sees it.
    app.add_middleware(CorrelationIdMiddleware)

    # Absolute outermost: Metrics — captures total request latency and emits
    # CloudWatch EMF metrics. Registered last so it wraps everything.
    app.add_middleware(MetricsMiddleware)

    # -----------------------------------------------------------------------
    # Exception handlers
    # -----------------------------------------------------------------------
    add_exception_handlers(app)

    # -----------------------------------------------------------------------
    # Routers
    # -----------------------------------------------------------------------
    app.include_router(health_router.router, prefix="/api/v1", tags=["health"])
    app.include_router(auth_router.router, prefix="/api/v1", tags=["auth"])
    app.include_router(agent_auth_router.router, prefix="/api/v1", tags=["auth"])
    app.include_router(connectors_router.router, prefix="/api/v1", tags=["connectors"])
    app.include_router(servicenow_router.router, prefix="/api/v1", tags=["servicenow"])
    app.include_router(langgraph_router.router, prefix="/api/v1", tags=["langgraph"])
    app.include_router(langgraph_v2_router.router, prefix="/api/v2", tags=["langgraph-v2"])

    # Dex's MCP endpoint at /mcp, with its own OAuth check. Built here, not in
    # the lifespan, because routes must exist before the app starts.
    # Incomplete MCP settings leave /mcp off; the lifespan logs the error.
    if settings.mcp_enabled and not missing_mcp_auth_settings(settings):
        app.state.mcp_mount = McpMount(settings)
        app.state.mcp_mount.add_routes(app)

    # Root — redirect to interactive docs in debug mode, or return basic info
    @app.get("/", include_in_schema=False, response_model=None)
    async def root() -> Response:
        if settings.debug:
            return RedirectResponse(url="/docs")
        return JSONResponse({"name": settings.app_name, "version": settings.app_version})

    # Kubelet probe path — the platform's ai-agent chart defaults
    # `probes.healthPath: /healthz` for liveness, readiness, and startup
    # probes. Kept deliberately minimal: no Redis ping, no settings check,
    # no DB lookup.
    @app.get("/healthz", include_in_schema=False, response_model=None)
    async def healthz() -> Response:
        return JSONResponse({"status": "ok"})

    return app


app = create_app()

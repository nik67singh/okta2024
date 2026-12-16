"""OpenAPI / Swagger UI wiring for the Studio API.

FastAPI serves `/docs` for free, so this module is not what turns the docs on — it is what
makes the generated document usable. Three things were missing:

1. **An Authorize button.** Nothing set `securitySchemes`, and every non-health route needs an
   Okta bearer token, so Swagger UI offered no way to supply one and "Try it out" could not
   succeed without hand-pasting the token into each route's `authorization` box.
2. **Grouping.** main.py registers ~74 routes with bare `@app.<verb>` decorators and no
   `tags=`, so Swagger rendered every one of them into a single flat `default` section.
3. **Orientation.** No app-level description explained which token to present, or that
   authoring routes are governed by RBAC.

Grouping is centralised into TAG_RULES rather than written onto each decorator on purpose.
Tagging at the decorator would be 74 edits scattered through a 4,881-line module, and every
route added afterwards would have to remember to do it; here the mapping is one table applied
once at startup, and a new route is grouped by its path prefix for free. The cost is that a
route on a brand-new prefix falls through to the `misc` tag — which is why
tests/test_openapi_docs.py asserts `misc` is empty, turning the fallback into a build error
instead of a silently mis-grouped route.

Everything here is a SCHEMA-ONLY transform. `configure_openapi` reads `app.routes` and
rewrites the OpenAPI document; it never attaches a dependency to a route, so no request path,
auth check or response changes. That is the whole reason it is safe to apply across an API
this size in one commit.
"""
from typing import Any, Dict, List, Set, Tuple

from fastapi import FastAPI
from fastapi.routing import APIRoute

# Name of the injected security scheme. Also the label on the Authorize dialog.
SECURITY_SCHEME_NAME = "OktaBearer"

# Paths that genuinely take no credential. Everything else inherits the document-level
# security requirement, so these are listed as the exception and cleared afterwards.
# `/healthz` is registered with include_in_schema=False and so never reaches the document,
# but it is listed anyway so this set reads as "the unauthenticated surface", not "the
# unauthenticated surface that happens to be documented".
PUBLIC_PATHS: Set[str] = {"/health", "/healthz", "/api/rag/access"}

# Path-prefix -> tag. Ordered, first match wins, so a more specific prefix must precede the
# prefix it extends. Only routes that declare no tags of their own are touched, which is why
# `/api/rag` here does not fight rag/routes.py: that router already sets tags=["rag"].
TAG_RULES: List[Tuple[str, str]] = [
    ("/health", "health"),
    ("/api/expert-agents", "agents"),
    ("/api/skills", "skills"),
    ("/api/tools", "tools"),
    ("/api/collections", "collections"),
    # Must precede nothing in particular — /api/rbac and /api/rag do not share a prefix — but
    # keep them adjacent so the near-miss is obvious to the next reader.
    ("/api/rbac", "rbac"),
    ("/api/rag", "rag-proxy"),
    ("/api/langgraph", "langgraph-proxy"),
    ("/api/datatypemappings", "config"),
    ("/api/config", "config"),
]

# Tag applied when no rule matches. Asserted empty by the test suite.
FALLBACK_TAG = "misc"

# Controls both the sidebar order and the blurb under each group heading. `eval`, `rag` and
# `users` are tagged by their own routers (eval_routes.py, rag/routes.py, user_routes.py);
# they are described here so every group in the UI has a one-liner.
TAG_METADATA: List[Dict[str, str]] = [
    {
        "name": "health",
        "description": "Liveness and database-connectivity probes. No credential required.",
    },
    {
        "name": "dashboard",
        "description": "Owner-scoped status summaries for the Studio landing dashboard.",
    },
    {
        "name": "reviewer-chat",
        "description": "Backend-owned lifecycle routing for the restricted Reviewer chat.",
    },
    {
        "name": "agents",
        "description": "The expert-agent escalation-rule converters.",
    },
    {
        "name": "skills",
        "description": (
            "Skill CRUD plus the LLM-backed authoring helpers — prompt, utterance and "
            "document generation. Mutating routes are guarded by middleware/rbac.py."
        ),
    },
    {
        "name": "tools",
        "description": "Tool registry, MCP tool discovery, and tool health checks.",
    },
    {
        "name": "collections",
        "description": "Kendra-backed document collections.",
    },
    {
        "name": "rag-proxy",
        "description": (
            "Studio's 'Test RAG' tab. Proxies the RAG platform's MCP server (see "
            "rag_proxy.py). Admin-only: every route requires UDP_RAG_ADMIN_GROUP "
            "membership. Distinct from **rag** below."
        ),
    },
    {
        "name": "langgraph-proxy",
        "description": (
            "Allowlisted pass-through to the configured LangGraph deployment "
            "(langgraph_proxy.py). For the thread, run and assistant operations Studio uses, the "
            "path after `/api/langgraph/` is forwarded verbatim, so the request and response "
            "shapes are LangGraph's, not Studio's; any other operation returns 403."
        ),
    },
    {
        "name": "rag",
        "description": (
            "RAG configuration owned by Studio and stored in the RAG Postgres database — "
            "collections, prompts and skill bindings (rag/routes.py)."
        ),
    },
    {
        "name": "eval",
        "description": (
            "LangSmith datasets, experiments and evaluation runs, plus the skill-chat "
            "harness (eval_routes.py)."
        ),
    },
    {
        "name": "users",
        "description": (
            "Studio identity provisioning — turns a verified Okta token into a "
            "`studio_user` row. Nothing in RBAC works until this has run for a user. Also "
            "GET /api/users/search — a people-directory lookup against Okta's own Users "
            "Management API (distinct from `studio_user`), open to any authenticated user."
        ),
    },
    {
        "name": "rbac",
        "description": (
            "Super Admin management for the admin UI, plus `GET /api/rbac/access` for the "
            "caller's own capabilities — their role, and one map from entity type to the ids "
            "they hold a live `owner` grant on. Grants only: an eval run has no owner of its "
            "own, so eval ids never appear there and their absence says nothing — the right to "
            "start or cancel a run follows from the Expert Agents it covers and is checked per "
            "request, reported by the `permissions` block on `GET /api/eval/status/{eval_id}`. "
            "The entity types that map can "
            "be keyed by are published on the `AccessResponse.ownership` schema as "
            "`propertyNames`, so a client can generate a keyed type instead of copying the "
            "labels by hand — but they are documented, not enforced, so an unlisted key is "
            "possible when the database is a migration ahead of this build. That payload is "
            "presentation only: it exists so the UI can pick which controls to render, and "
            "every write is still decided server-side by the route guards. Who may call what: "
            "`/access` and `/owned-skills` need any authenticated user; `/role-assumption` "
            "needs the real caller to be a Super Admin and answers 404 when role assumption is "
            "disabled; `/entities/{entity_type}/{entity_id}/owners` needs the entity's Owner or "
            "a Super Admin; `/super-admins`, `/users` and `PUT /policies/{resource}/{action}` "
            "need a Super Admin. See `rbac_routes.py` for the SQL that appoints the first "
            "Super Admin on a fresh database."
        ),
    },
    {
        "name": "config",
        "description": (
            "Read-only reference data the UI needs to render its forms: data-type "
            "mappings and deployments."
        ),
    },
    {
        "name": FALLBACK_TAG,
        "description": (
            "Routes on a path prefix that openapi_docs.TAG_RULES does not know about. This "
            "group should always be empty — add a rule instead."
        ),
    },
]

API_DESCRIPTION = """
Backend for **AI Studio** — the authoring surface for agents, skills, tools and RAG
collections.

## Authenticating

Every route except **health** and `GET /api/rag/access` requires an Okta bearer token (the
Okta ID token). Click **Authorize**, paste the
token *without* the `Bearer ` prefix, and it is attached to every request you send from this
page (it also survives a page reload).

## Authorization

Authoring routes are additionally governed by Studio RBAC (`middleware/rbac.py`): a caller is
allowed through as the entity's **Owner** or as a **Super Admin**. Denials are shaped as
`{"code": ..., "message": ...}`.

The **rag-proxy** routes are admin-only and require membership of the `UDP_RAG_ADMIN_GROUP`
Okta group. The only exception is
`GET /api/rag/access`, the UI's capability probe, which answers unauthenticated callers with
booleans only.

"""

# Path-item keys that are operations rather than metadata (`parameters`, `servers`, …).
_HTTP_METHODS = frozenset(
    {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
)


def _tag_for(path: str) -> str:
    """First matching TAG_RULES prefix, or FALLBACK_TAG."""
    for prefix, tag in TAG_RULES:
        if path.startswith(prefix):
            return tag
    return FALLBACK_TAG


def _assign_tags(app: FastAPI) -> None:
    """Give every untagged route a tag derived from its path.

    Routes that carry their own tags are left alone, so a router's deliberate choice always
    wins over the prefix table.
    """
    for route in app.routes:
        if isinstance(route, APIRoute) and not route.tags:
            route.tags = [_tag_for(route.path)]


def _operations(schema: Dict[str, Any]):
    """Yield (path, operation) for every real operation in the document."""
    for path, path_item in schema.get("paths", {}).items():
        for method, operation in path_item.items():
            if method.lower() in _HTTP_METHODS and isinstance(operation, dict):
                yield path, operation


def _inject_security(schema: Dict[str, Any]) -> None:
    """Add the bearer scheme, require it document-wide, then exempt the public paths.

    This is what puts the **Authorize** button in the Swagger UI: the button appears when the
    document declares at least one entry under `components.securitySchemes`.

    Applied document-wide rather than per-route on purpose. eval_routes.py and user_routes.py
    read the token straight off `request.headers` instead of declaring an `authorization`
    parameter, so anything that decided per-route by inspecting route signatures would miss
    them and Swagger would silently not send their token. A document-level requirement cannot
    miss a route; the handful of genuinely public paths are cleared explicitly below.
    """
    schema.setdefault("components", {})["securitySchemes"] = {
        SECURITY_SCHEME_NAME: {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": (
                "Okta id_token. Paste the raw token — Swagger adds the `Bearer ` prefix."
            ),
        }
    }
    schema["security"] = [{SECURITY_SCHEME_NAME: []}]

    for path, operation in _operations(schema):
        if path in PUBLIC_PATHS:
            operation["security"] = []


def _strip_authorization_params(schema: Dict[str, Any]) -> None:
    """Remove documented `authorization` header params, now that Authorize supplies it.

    ~22 routes declare `authorization: Optional[str] = Header(None)`, either directly or via
    an RBAC guard factory, and each one rendered as a second place to put the same token.
    Removing them from the document is cosmetic and schema-only: the handlers and guards still
    read the real header off the request at runtime.
    """
    for _path, operation in _operations(schema):
        params = operation.get("parameters")
        if not params:
            continue
        kept = [
            p
            for p in params
            if not (p.get("in") == "header" and p.get("name", "").lower() == "authorization")
        ]
        if kept:
            operation["parameters"] = kept
        else:
            operation.pop("parameters")


def _dedupe_operation_ids(schema: Dict[str, Any]) -> None:
    """Make `operationId` unique, which OpenAPI requires and FastAPI does not guarantee.

    A route registered with `@app.api_route(..., methods=[...])` is ONE route object with one
    `unique_id`, and FastAPI reuses that id for every method it serves. The LangGraph
    catch-all at main.py's `/api/langgraph/{path:path}` covers five methods, so five
    operations shipped with the identical id `..._path__delete` — which makes the document
    invalid and makes generated clients collide on the method name.

    The rewrite matches FastAPI's own naming (`<base>_<method>`), so the ids stay predictable
    for anyone generating a client off this document.

    FastAPI emits its own "Duplicate Operation ID" UserWarning while building the document,
    i.e. before this runs. That warning is expected and the document it warns about never
    leaves this function — do not go looking for a second bug because of it.
    """
    counts: Dict[str, int] = {}
    for _path, operation in _operations(schema):
        op_id = operation.get("operationId")
        if op_id:
            counts[op_id] = counts.get(op_id, 0) + 1

    duplicated = {op_id for op_id, n in counts.items() if n > 1}
    if not duplicated:
        return

    for path, path_item in schema.get("paths", {}).items():
        for method, operation in path_item.items():
            if method.lower() not in _HTTP_METHODS or not isinstance(operation, dict):
                continue
            op_id = operation.get("operationId")
            if op_id not in duplicated:
                continue
            # Strip the method FastAPI already appended, then append the real one.
            base = op_id
            for suffix in _HTTP_METHODS:
                if base.endswith(f"_{suffix}"):
                    base = base[: -len(suffix) - 1]
                    break
            operation["operationId"] = f"{base}_{method.lower()}"


def configure_openapi(app: FastAPI) -> None:
    """Tag the app's routes and wrap `app.openapi` to post-process the document.

    Must be called AFTER every `include_router`, otherwise the router routes are not yet in
    `app.routes` and would go untagged.

    The wrapper delegates to the original `app.openapi` rather than calling `get_openapi`
    itself, so `title`, `version`, `description` and `openapi_tags` stay declared in exactly
    one place — the `FastAPI(...)` constructor in main.py.
    """
    _assign_tags(app)

    original_openapi = app.openapi

    def _openapi() -> Dict[str, Any]:
        # FastAPI caches into app.openapi_schema; this guard keeps the mutations below
        # from being applied twice to the same dict.
        if app.openapi_schema:
            return app.openapi_schema

        schema = original_openapi()
        _inject_security(schema)
        _strip_authorization_params(schema)
        _dedupe_operation_ids(schema)

        app.openapi_schema = schema
        return schema

    app.openapi = _openapi

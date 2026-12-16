import os
import threading
import boto3
import json
from typing import Any, Dict, Optional
from urllib.parse import parse_qsl, unquote, urlencode, urlparse, urlunparse
from dotenv import load_dotenv
from observability import get_logger

load_dotenv()

logger = get_logger(__name__)

# Environment variables
AWS_REGION = os.getenv("AWS_REGION", "us-west-2")
AWS_PROFILE = os.getenv("AWS_PROFILE")

# Deploy-time environment. Studio/cicd/ci.yaml sets this to dev | uat | prod on the API
# tier.
ENVIRONMENT = os.getenv("ENVIRONMENT", "dev")

# Local-dev escape hatch for role assumption (middleware/rbac.assume_role_enabled). Deployed
# tiers gate it on the `studio_assume_role_enabled` AppConfig flag, but no AppConfig agent runs
# locally, so the flag always reads as off. Honoured ONLY when ENVIRONMENT is not a deployed
# tier (dev/uat/prod) — setting it on a deployed pod has no effect.
STUDIO_ASSUME_ROLE_LOCAL = os.getenv("STUDIO_ASSUME_ROLE_LOCAL", "").strip().lower() in {
    "1",
    "true",
    "yes",
}

def get_secret(secret_name: str, region_name: str = AWS_REGION) -> Dict[str, Any]:
    """
    Retrieve a secret from AWS Secrets Manager
    """
    try:
        session = boto3.session.Session(profile_name=AWS_PROFILE)
        client = session.client(
            service_name='secretsmanager',
            region_name=region_name
        )
        
        get_secret_value_response = client.get_secret_value(
            SecretId=secret_name
        )
        
        # Parse the secret string
        secret = json.loads(get_secret_value_response['SecretString'])
        return secret
    except Exception as e:
        # Secret name and exception text are intentionally omitted (both can
        # carry sensitive detail) — only the exception class is logged.
        logger.error("secrets_manager_fetch_failed", error_type=type(e).__name__)
        return {}

# libpq/psycopg2 URL query params that asyncpg rejects when SQLAlchemy
# forwards them from the connection URL (e.g. platform IAM init container
# appends ?sslmode=require). SSL is configured via connect_args in database.py.
_LIBPQ_QUERY_PARAMS = frozenset({
    "sslmode",
    "sslcert",
    "sslkey",
    "sslrootcert",
    "sslcrl",
    "sslcompression",
    "sslnegotiation",
    "channel_binding",
    "connect_timeout",
    "target_session_attrs",
    "options",
})


def _postgres_uri_to_asyncpg_url(uri: str) -> str:
    """Translate a platform postgres URI into a SQLAlchemy asyncpg URL."""
    if uri.startswith("postgresql://"):
        uri = "postgresql+asyncpg://" + uri[len("postgresql://"):]
    elif uri.startswith("postgres://"):
        uri = "postgresql+asyncpg://" + uri[len("postgres://"):]
    elif not uri.startswith("postgresql+asyncpg://"):
        return uri

    parsed = urlparse(uri)
    if not parsed.query:
        return uri

    kept = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=False)
        if key.lower() not in _LIBPQ_QUERY_PARAMS
    ]
    return urlunparse(parsed._replace(query=urlencode(kept)))


# Database configuration
#
# Resolution order:
#   1. DATABASE_URI — preferred. Set by the platform's IAM init container
#      (bt-devprod-ai-platform-internal/k8s/charts/ai-agent) as a fresh
#      RDS IAM auth URI on every pod start. Format:
#        postgresql://<user>:<URL_ENCODED_TOKEN>@<host>:5432/<db>?sslmode=require
#      We translate `postgresql://` → `postgresql+asyncpg://` for SQLAlchemy.
#   2. USE_LOCAL_DB=1 — local docker-compose path (LOCAL_DB_* env vars).
#   3. DB_HOST + DB_SECRET_NAME (legacy stopgap path) — static creds via
#      Secrets Manager. No longer used by any live deploy path; kept only
#      for local/manual use until removed outright.
USE_LOCAL_DB = os.getenv("USE_LOCAL_DB", "0") == "1"
DATABASE_URI_ENV = os.getenv("DATABASE_URI", "").strip()
USE_RAG_LOCAL_DB = os.getenv("USE_RAG_LOCAL_DB", "0") == "1"
if DATABASE_URI_ENV:
    # Preferred: platform-injected IAM URI. Rewrite scheme so SQLAlchemy
    # picks the asyncpg driver. Strip libpq-only query params (sslmode=…)
    # — asyncpg rejects them; database.py sets SSL via connect_args instead.
    DATABASE_URL = _postgres_uri_to_asyncpg_url(DATABASE_URI_ENV)
    # Surface non-credential info only — never echo the token.
    _u = urlparse(DATABASE_URI_ENV)
    DB_HOST = _u.hostname or ""
    DB_PORT = str(_u.port or 5432)
    DB_NAME = (_u.path or "/").lstrip("/") or "postgres"
    DB_USERNAME = _u.username or ""
    DB_PASSWORD = ""   # not needed — asyncpg parses from URL
    logger.info("database_configured")
elif USE_LOCAL_DB:
    # Local PostgreSQL — no Secrets Manager needed
    DB_HOST = os.getenv("LOCAL_DB_HOST", "localhost")
    DB_PORT = os.getenv("LOCAL_DB_PORT", "5433")
    DB_NAME = os.getenv("LOCAL_DB_NAME", "agent")
    DB_USERNAME = os.getenv("LOCAL_DB_USERNAME", "agent")
    DB_PASSWORD = os.getenv("LOCAL_DB_PASSWORD", "localdev")
    DATABASE_URL = f"postgresql+asyncpg://{DB_USERNAME}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    logger.info("database_configured")
else:
    # Production/Dev — AWS RDS + Secrets Manager
    DB_HOST = os.getenv("DB_HOST", "")
    DB_PORT = os.getenv("DB_PORT", "5432")
    DB_NAME = os.getenv("DB_NAME", "postgres")
    DB_SECRET_NAME = os.getenv("DB_SECRET_NAME", "")
    db_credentials = get_secret(DB_SECRET_NAME) if DB_SECRET_NAME else {}
    DB_USERNAME = db_credentials.get("username", os.getenv("DB_USERNAME", "postgres"))
    DB_PASSWORD = db_credentials.get("password", os.getenv("DB_PASSWORD", ""))
    DATABASE_URL = f"postgresql+asyncpg://{DB_USERNAME}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    logger.info("database_configured")

# Feedback rows live in the `middleware` database, which the okta-one chat BFF owns. Studio
# does NOT connect to it: the Observability tab's browser calls the BFF's
# GET /api/v1/langgraph/feedback through the okta-one proxy (cookie relay), and Studio's own
# POST /api/eval/feedback/parse only shapes/redacts the returned payload. Skill *ownership*
# for that scoping is resolved from this Studio instance's own `agent` DB (the `engine` above)
# via /api/rbac/owned-skills. See Studio/CLAUDE.md — Studio can never mint a bearer the BFF
# accepts, so the okta-one hop must stay in the browser.

# RAG database configuration (independent Postgres for the new RAG module)
if USE_RAG_LOCAL_DB:
    RAG_DB_HOST = os.getenv("LOCAL_RAG_DB_HOST", "localhost")
    RAG_DB_PORT = os.getenv("LOCAL_RAG_DB_PORT", "5432")
    RAG_DB_NAME = os.getenv("LOCAL_RAG_DB_NAME", "dev_rag_poc")
    RAG_DB_USERNAME = os.getenv("LOCAL_RAG_DB_USERNAME", "agent")
    RAG_DB_PASSWORD = os.getenv("LOCAL_RAG_DB_PASSWORD", "localdev")
    logger.info("rag_database_configured")
else:
    RAG_DB_HOST = os.getenv("RAG_DB_HOST", "")
    RAG_DB_PORT = os.getenv("RAG_DB_PORT", "5432")
    RAG_DB_NAME = os.getenv("RAG_DB_NAME", "")
    RAG_DB_SECRET_NAME = os.getenv("RAG_DB_SECRET_NAME", "")
    rag_credentials = get_secret(RAG_DB_SECRET_NAME) if RAG_DB_SECRET_NAME else {}
    # Secret may be a {username, password} dict OR a {pg_conn: "postgresql://..."} URL.
    if "pg_conn" in rag_credentials:
        _u = urlparse(rag_credentials["pg_conn"])
        RAG_DB_USERNAME = _u.username or os.getenv("RAG_DB_USERNAME", "")
        RAG_DB_PASSWORD = unquote(_u.password or "") or os.getenv("RAG_DB_PASSWORD", "")
    else:
        RAG_DB_USERNAME = rag_credentials.get("username", os.getenv("RAG_DB_USERNAME", ""))
        RAG_DB_PASSWORD = rag_credentials.get("password", os.getenv("RAG_DB_PASSWORD", ""))
    logger.info("rag_database_configured")
RAG_DATABASE_URL = f"postgresql+asyncpg://{RAG_DB_USERNAME}:{RAG_DB_PASSWORD}@{RAG_DB_HOST}:{RAG_DB_PORT}/{RAG_DB_NAME}"

# Slack notifications for the RAG review queue. Empty webhook = notifications
# disabled (local dev / CI). STUDIO_BASE_URL is used to deep-link from Slack
# messages back to the data source row in the web app.
SLACK_REVIEW_WEBHOOK_URL = os.getenv("SLACK_REVIEW_WEBHOOK_URL", "")
STUDIO_BASE_URL = os.getenv("STUDIO_BASE_URL", "http://localhost:3000")

# SSRF guard: internal host:port pairs that are exempt from the private/internal-IP check
# (ssrf_guard.py) — e.g. the Kendra MCP ALB and this API's own local healthcheck target.
# Host AND port together, never host alone: a bare-hostname allowlist would still permit
# every other port on that same IP (e.g. an Envoy/Istio sidecar's unauthenticated admin API
# on 127.0.0.1:15000). Env-overridable so a new internal target can be allowlisted per
# environment without a code change; format is comma-separated "host:port" pairs.
_SSRF_ALLOWLIST_DEFAULT = (
    "internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com:443,"
    "internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com:80,"
    "udp-rag-retrieval.udp-rag.svc.cluster.local:8080,"
    "localhost:8000,"
    "127.0.0.1:8000"
)


def _parse_host_ports(raw: str) -> set[tuple[str, int]]:
    pairs = set()
    for entry in raw.split(","):
        entry = entry.strip()
        if not entry:
            continue
        host, _, port_str = entry.rpartition(":")
        pairs.add((host.lower(), int(port_str)))
    return pairs


SSRF_ALLOWLISTED_HOST_PORTS: set[tuple[str, int]] = _parse_host_ports(
    os.getenv("SSRF_ALLOWLISTED_HOST_PORTS", _SSRF_ALLOWLIST_DEFAULT)
)

# API settings
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8000"))
DEBUG = os.getenv("DEBUG", "true").lower() == "true"

# CORS
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")

# Feature flags
FGA_ENABLED = os.getenv("FGA_ENABLED", "false").lower() == "true"

# Okta JWT verification
# Stripped of a trailing slash — Okta's JWT `iss` claim never has one, but the
# org authorization server's base URL (unlike a custom AS's /oauth2/<id> form)
# is commonly stored/copied with one, and jwt.decode()'s issuer check is an
# exact string match. Mirrors the same strip in apps/web/src/lib/auth.ts.
OKTA_ISSUER = os.getenv("OKTA_ISSUER", "").strip().rstrip("/")
OKTA_CLIENT_ID = os.getenv("OKTA_CLIENT_ID", "").strip()
# For ID tokens the audience is the Client ID; for access tokens it may be
# a custom value like "api://default". Override with OKTA_AUDIENCE if needed.
OKTA_AUDIENCE = os.getenv("OKTA_AUDIENCE", OKTA_CLIENT_ID).strip()

_DEPLOYED_ENVIRONMENTS = frozenset({"dev", "uat", "prod"})


def validate_authentication_configuration(
    *,
    environment: str = ENVIRONMENT,
    use_local_db: bool = USE_LOCAL_DB,
    issuer: str = OKTA_ISSUER,
    audience: str = OKTA_AUDIENCE,
) -> None:
    """Fail startup when a deployed API has incomplete JWT verification settings."""
    normalized_environment = environment.strip().lower()
    if use_local_db or normalized_environment not in _DEPLOYED_ENVIRONMENTS:
        return

    issuer = issuer.strip()
    audience = audience.strip()

    errors = []
    if not issuer:
        errors.append("OKTA_ISSUER is required")
    if not audience:
        errors.append("OKTA_AUDIENCE is required")

    def validate_issuer(name: str, value: str) -> None:
        if not value:
            return
        parsed = urlparse(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.query
            or parsed.fragment
        ):
            errors.append(f"{name} must be a valid HTTPS URL")

    validate_issuer("OKTA_ISSUER", issuer)

    if errors:
        raise RuntimeError(
            f"Invalid authentication configuration for {normalized_environment}: "
            + "; ".join(errors)
        )

def _derive_org_url(issuer: str) -> str:
    """Org root (scheme+host, no path) derived from an authorization-server issuer URL."""
    if not issuer:
        return ""
    parsed = urlparse(issuer)
    return f"{parsed.scheme}://{parsed.netloc}"

# Okta Users Directory lookup — OAuth 2.0 client_credentials service app, Users API read-only.
# Separate app/credential from OKTA_CLIENT_ID (that one is Studio's own OIDC login app and has
# no Management API scopes). Defaults OKTA_ORG_URL off OKTA_ISSUER's origin since they're
# normally the same org; override only if this Studio instance's org AS differs from its org root.
#
# The Org Authorization Server refuses client_secret auth for client_credentials grants
# ("Client Credentials requests to the Org Authorization Server must use the
# private_key_jwt token_endpoint_auth_method") — so this app authenticates with a signed JWT
# assertion (RFC 7523) instead of a shared secret. OKTA_DIRECTORY_PRIVATE_KEY_JWK holds that
# key as a JWK JSON string, read via plain os.getenv — same convention as OKTA_CLIENT_SECRET
# above (env var, no AWS Secrets Manager call), just holding a signing key instead of a
# shared secret. Empty OKTA_DIRECTORY_CLIENT_ID means "not configured" — the route 503s
# rather than erroring, same convention as UDP_RAG_SERVICE_URL below.
OKTA_ORG_URL = os.getenv("OKTA_ORG_URL", "").rstrip("/") or _derive_org_url(OKTA_ISSUER)
OKTA_DIRECTORY_CLIENT_ID = os.getenv("OKTA_DIRECTORY_CLIENT_ID", "")
OKTA_DIRECTORY_PRIVATE_KEY_JWK = os.getenv("OKTA_DIRECTORY_PRIVATE_KEY_JWK", "")
OKTA_DIRECTORY_SCOPE = os.getenv("OKTA_DIRECTORY_SCOPE", "okta.users.read")
OKTA_DIRECTORY_TOKEN_URL = os.getenv(
    "OKTA_DIRECTORY_TOKEN_URL",
    f"{OKTA_ORG_URL}/oauth2/v1/token" if OKTA_ORG_URL else "",
)

# LangSmith
LANGCHAIN_API_KEY      = os.getenv("LANGCHAIN_API_KEY", "")
LANGSMITH_WORKSPACE    = os.getenv("LANGSMITH_WORKSPACE", "")
LANGSMITH_WORKSPACE_ID = os.getenv("LANGSMITH_WORKSPACE_ID", "")
# Self-hosted LangSmith endpoint. Defaults to Anthropic's public hub if not set.
LANGSMITH_ENDPOINT     = os.getenv("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com").strip()

# Bedrock model for prompt generation
BEDROCK_PROMPT_MODEL_ID = os.getenv("BEDROCK_PROMPT_MODEL_ID", "us.anthropic.claude-haiku-5-5")

# Bedrock model for skills generation (topic extraction, utterance generation).
# Was claude-3-5-sonnet-20240620-v1:0, which Bedrock has RETIRED — every
# invoke_model raised ResourceNotFoundException ("This model version has reached the
# end of its life"). Both callers swallow that: _generate_topics_via_bedrock returned
# [] and _generate_utterances_via_bedrock logged a warning, so skill topics and
# auto-generated utterances silently stopped being produced. Now matches
# BEDROCK_PROMPT_MODEL_ID — both generators track one supported model, and this task
# does not need a stronger model than prompt gen — but this default is only reached
# when BEDROCK_SKILLS_MODEL_ID is unset. Terraform (infra/terraform/modules/secrets)
# and the local-dev instructions in README.md set it explicitly and must be kept on a
# supported model too; check both if this ever needs to move off Haiku again.
BEDROCK_SKILLS_MODEL_ID = os.getenv("BEDROCK_SKILLS_MODEL_ID", "us.anthropic.claude-haiku-5-5")

# Bedrock model for eval correctness/hallucination judging (G-Eval CoT scoring
# needs stronger reasoning than prompt gen; matches backend/agent/evals judge).
EVAL_JUDGE_MODEL_ID = os.getenv("EVAL_JUDGE_MODEL_ID", "us.anthropic.claude-opus-4-8")

# Bedrock model that turns a judge's free-text reasoning into a checklist (BTGAI-3335). It only
# restructures text the judge already wrote, so it does not need the judge's reasoning strength.
# It never sees or changes a score.
EVAL_STRUCTURE_MODEL_ID = os.getenv("EVAL_STRUCTURE_MODEL_ID", "us.anthropic.claude-haiku-5-5")


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    """An integer setting from the environment. A missing, blank or malformed value, or one below
    ``minimum``, falls back to the default instead of taking the service down or silently running
    with a nonsense limit."""
    raw = os.getenv(name, "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError:
        return default
    return value if value >= minimum else default


# Eval judge concurrency (BTGAI-3366): how many judge model calls one API pod keeps in flight. It was a
# hard-coded 6 shared by 10 questions. It is tuned by a dev load test, not by guessing, so it is a
# setting. A throttle governor lowers it temporarily when Bedrock pushes back.
EVAL_JUDGE_CONCURRENCY = _int_env("EVAL_JUDGE_CONCURRENCY", 24)
# Connections the shared Bedrock client may hold open. botocore's default is 10, which would quietly
# serialize judge calls above that, so it follows the judge limit with headroom for the checklist calls.
EVAL_BEDROCK_POOL_CONNECTIONS = _int_env(
    "EVAL_BEDROCK_POOL_CONNECTIONS", max(50, EVAL_JUDGE_CONCURRENCY * 2)
)

# Queue-based eval pipeline (BTGAI-3366). The queue, bucket and the role that may use them come from
# BTI-2131 and exist in dev only. Nothing reads the queue until EVAL_QUEUE_ENABLED is on; the bucket and
# key are used earlier, only to store and read results.
EVAL_QUEUE_ENABLED = os.getenv("EVAL_QUEUE_ENABLED", "").strip().lower() in {"1", "true", "yes"}
EVAL_QUEUE_URL = os.getenv("EVAL_QUEUE_URL", "").strip()
EVAL_BUCKET = os.getenv("EVAL_BUCKET", "").strip()
# The role may write only under this prefix; every eval object lives below it.
EVAL_S3_PREFIX = os.getenv("EVAL_S3_PREFIX", "eval-answers").strip().strip("/")
# AES-256 key (base64) that protects the session cookie held for a queued run. Without it the
# queue stays off: a run that waits cannot be given a credential safely.
EVAL_SESSION_KEY = os.getenv("EVAL_SESSION_KEY", "").strip()
# A run that makes no progress for this long, with nothing left to resume it, is closed as failed.
EVAL_STALL_MINUTES = _int_env("EVAL_STALL_MINUTES", 20)
# How often each pod looks for runs whose worker is gone, and how long a run's lease lasts between
# its owner's heartbeats (the heartbeat renews it well inside the lease).
EVAL_SWEEP_INTERVAL_SECONDS = _int_env("EVAL_SWEEP_INTERVAL_SECONDS", 60)
EVAL_LEASE_SECONDS = _int_env("EVAL_LEASE_SECONDS", 120)
# The queue consumer in each API pod. Agent calls are the slow, scarce part (about 50 across two pods
# is the target), judge calls are bounded by EVAL_JUDGE_CONCURRENCY, and EVAL_MAX_INFLIGHT bounds how
# many questions one pod holds in either step; it only receives a message when it has room.
EVAL_AGENT_CONCURRENCY = _int_env("EVAL_AGENT_CONCURRENCY", 25)
EVAL_MAX_INFLIGHT = _int_env("EVAL_MAX_INFLIGHT", 40)
# How long a received message stays hidden; a running question extends it well inside this window.
# The dev queue's own default is 900 seconds.
EVAL_QUEUE_VISIBILITY_SECONDS = _int_env("EVAL_QUEUE_VISIBILITY_SECONDS", 300, minimum=30)
# Deliveries of one message before the consumer stops retrying it and records an error result. Kept
# below the queue's DLQ maxReceiveCount (3) so a question is recorded before it moves to the DLQ.
EVAL_QUEUE_MAX_ATTEMPTS = _int_env("EVAL_QUEUE_MAX_ATTEMPTS", 3)
# One question (agent turns plus judges) is abandoned after this long and recorded as an error.
EVAL_QUESTION_TIMEOUT_SECONDS = _int_env("EVAL_QUESTION_TIMEOUT_SECONDS", 900)
# Send messages with MessageGroupId = eval_id, so SQS fair queues share the consumers between runs.
# Turn off if the queue rejects the attribute.
EVAL_QUEUE_FAIR = os.getenv("EVAL_QUEUE_FAIR", "true").strip().lower() in {"1", "true", "yes"}
# Local development only: send the eval queue and bucket calls to an emulator (LocalStack) instead of
# AWS. Unset everywhere else.
EVAL_AWS_ENDPOINT_URL = os.getenv("EVAL_AWS_ENDPOINT_URL", "").strip() or None

# Bedrock model for streaming generation with extended thinking (Claude Sonnet 4.5+)
BEDROCK_THINKING_MODEL_ID = os.getenv(
    "BEDROCK_THINKING_MODEL_ID",
    "us.anthropic.claude-sonnet-4-5-20250929-v1:0",
)

# LangGraph deployment configuration
# JSON array: [{"id": "okta-one", "url": "https://...", "tenantId": "...", "graphId": "...", "requiresApiKeys": true, "name": "Okta One"}]
LANGGRAPH_DEPLOYMENTS_RAW = os.getenv("LANGGRAPH_DEPLOYMENTS", "[]")
try:
    LANGGRAPH_DEPLOYMENTS = json.loads(LANGGRAPH_DEPLOYMENTS_RAW)
except json.JSONDecodeError:
    logger.error("langgraph_deployments_parse_failed")
    LANGGRAPH_DEPLOYMENTS = []

def get_langgraph_deployment(deployment_id: str) -> Optional[Dict[str, Any]]:
    for d in LANGGRAPH_DEPLOYMENTS:
        if d.get("id") == deployment_id:
            return d
    return None

logger.info("langgraph_deployments_configured", count=len(LANGGRAPH_DEPLOYMENTS))
for d in LANGGRAPH_DEPLOYMENTS:
    logger.info("langgraph_deployment", deployment_id=d.get("id"), name=d.get("name", "unnamed"))

# LangGraph agent URL for server-side eval (reads from dedicated var or falls back to OKTA_ONE deployment)
LANGGRAPH_EVAL_URL = os.getenv(
    "LANGGRAPH_EVAL_URL",
    os.getenv("NEXT_PUBLIC_OKTA_ONE_DEPLOYMENT_URL", ""),
).strip()

# Okta credentials for obtaining LangGraph auth tokens (agent's Okta app, NOT Studio's)
LANGGRAPH_EVAL_OKTA_CLIENT_ID = os.getenv("LANGGRAPH_EVAL_OKTA_CLIENT_ID", "")
LANGGRAPH_EVAL_OKTA_CLIENT_SECRET = os.getenv("LANGGRAPH_EVAL_OKTA_CLIENT_SECRET", "")
LANGGRAPH_EVAL_OKTA_ISSUER = os.getenv("LANGGRAPH_EVAL_OKTA_ISSUER", os.getenv("OKTA_ISSUER", ""))
if LANGGRAPH_EVAL_URL:
    logger.info("langgraph_eval_url_configured", url=LANGGRAPH_EVAL_URL)
else:
    logger.warning("langgraph_eval_url_missing")

# ── RAG "Test RAG" integration ────────────────────────────────────────────────
# Base URL of the RAG retrieval service this Studio instance proxies to. The
# /api/rag/* proxy (rag_proxy.py) forwards calls here, injecting the end-user
# identity so the RAG service's per-user FGA gates apply. Point this at either
# the rag REST API or the rag MCP gateway path, whichever this cluster can reach.
# Defaults to the in-cluster Kubernetes service (udp-rag-retrieval.udp-rag.svc.cluster.local),
# which is only reachable from pods running in the same EKS cluster. For local dev,
# override this to a reachable endpoint (e.g., a load balancer URL or localhost)
# or set to "" for a clean 503 instead of connection timeouts.
UDP_RAG_SERVICE_URL = os.getenv(
    "UDP_RAG_SERVICE_URL",
    "http://udp-rag-retrieval.udp-rag.svc.cluster.local:8080/udp/rag/mcp",
).rstrip("/")

# Okta groups for the UDP RAG features. UDP_RAG_TEST_GROUP gates the UDP Data tab;
# Test UDP RAG is admin-only (UDP_RAG_ADMIN_GROUP, enforced by
# rag_proxy.require_rag_admin).
UDP_RAG_TEST_GROUP = os.getenv("UDP_RAG_TEST_GROUP", "udp-rag-test-users")
UDP_RAG_ADMIN_GROUP = os.getenv("UDP_RAG_ADMIN_GROUP") or "udp-rag-test-admins"

# Agent workload identity — SM secret name for the AI agent's private key.
# Secret contains {private_key_jwk, client_id} for workload principal wlpwd56cktxRfQHRi1d7.
# Per-MCP config (token_endpoint, audience, scope) is registered per-tool in /tools.
OKTA_AGENT_WORKLOAD_SECRET = os.getenv(
    "OKTA_AGENT_WORKLOAD_SECRET", "okta-one/dev/studio-agent-workload-key"
)

if UDP_RAG_SERVICE_URL:
    logger.info("udp_rag_service_url_configured", url=UDP_RAG_SERVICE_URL)
else:
    logger.warning("udp_rag_service_url_missing")


# Bedrock helper
_shared_bedrock_client: Any = None
_shared_bedrock_lock = threading.Lock()


def get_bedrock_client(shared: bool = False):
    """A Bedrock runtime client.

    By default a fresh client each call, as before. ``shared=True`` returns one per-process client
    with a larger connection pool, for callers that issue many concurrent requests (the eval judges):
    building a session and client per call is slow, and botocore's default pool of 10 connections
    would serialize concurrent calls above that. boto3 clients are thread-safe, so one is shared.
    """
    from botocore.config import Config

    def build(pool_connections: Optional[int] = None):
        session = boto3.session.Session(profile_name=AWS_PROFILE)
        options: Dict[str, Any] = {
            "read_timeout": 120,
            "connect_timeout": 10,
            "retries": {"max_attempts": 2},
        }
        if pool_connections:
            options["max_pool_connections"] = pool_connections
        return session.client(
            service_name="bedrock-runtime",
            region_name=AWS_REGION,
            config=Config(**options),
        )

    if not shared:
        return build()
    global _shared_bedrock_client
    with _shared_bedrock_lock:
        if _shared_bedrock_client is None:
            _shared_bedrock_client = build(EVAL_BEDROCK_POOL_CONNECTIONS)
        return _shared_bedrock_client

"""Shared pytest configuration for Studio API tests.

Two things happen here at module-level (i.e. before pytest collects any test
file):

1. Required env vars are set so config.py builds DATABASE_URL from local vars
   instead of calling AWS Secrets Manager (USE_LOCAL_DB=1).

2. sqlalchemy.ext.asyncio.create_async_engine is patched with a MagicMock so
   that database.py's module-level `engine = create_async_engine(...)` call
   never tries to import the asyncpg driver.  The real driver is only needed
   for live connections; all tests mock the session via get_db overrides.
"""
import atexit
import os
from unittest.mock import MagicMock, patch

# ── 1. Env vars ──────────────────────────────────────────────────────────────
# Must be set before any test_*.py import triggers config.py's module-level code.
_DEFAULTS: dict = {
    # Bypass Secrets Manager in config.py
    "USE_LOCAL_DB": "1",
    "LOCAL_DB_HOST": "localhost",
    "LOCAL_DB_PORT": "5433",
    "LOCAL_DB_NAME": "test",
    "LOCAL_DB_USERNAME": "test",
    "LOCAL_DB_PASSWORD": "test",
    "LOCAL_RAG_DB_HOST": "localhost",
    "LOCAL_RAG_DB_PORT": "5434",
    "LOCAL_RAG_DB_NAME": "testrag",
    "LOCAL_RAG_DB_USERNAME": "test",
    "LOCAL_RAG_DB_PASSWORD": "test",
    # LangGraph / LangSmith (test-only URLs — never contacted)
    "LANGGRAPH_EVAL_URL": "http://lg-test.internal",
    "LANGCHAIN_API_KEY": "test-ls-key",
    "LANGSMITH_ENDPOINT": "http://ls-test.internal",
    "LANGSMITH_WORKSPACE_ID": "test-workspace",
    "LANGSMITH_WORKSPACE": "test-ws",
    # Okta (test-only values — JWT is never verified in these tests)
    "OKTA_ISSUER": "https://test.okta.com/oauth2/test",
    "OKTA_AUDIENCE": "api://test",
    # AWS (never contacted)
    "AWS_REGION": "us-east-1",
    # App
    "CORS_ORIGINS": "http://localhost:3000",
    "DEBUG": "false",
    "LANGGRAPH_EVAL_OKTA_ISSUER": "",
    "LANGGRAPH_EVAL_OKTA_CLIENT_ID": "",
    "LANGGRAPH_EVAL_OKTA_CLIENT_SECRET": "",
    # observability.configure_logging requires these (see below)
    "SERVICE_NAME": "okta-one-studio-api-test",
    "ENVIRONMENT": "test",
}

for _k, _v in _DEFAULTS.items():
    os.environ.setdefault(_k, _v)

# Forced, not defaulted: config.py's load_dotenv() reads a developer's .env, and a local
# STUDIO_ASSUME_ROLE_LOCAL=1 there would switch role assumption on under every test
# (ENVIRONMENT=test is not a deployed tier) and make resolve_principal issue an
# assumption query the fakes don't expect. Tests that want it on patch config directly.
os.environ["STUDIO_ASSUME_ROLE_LOCAL"] = ""

# ── 1b. Structured logging ────────────────────────────────────────────────────
# Must run before pytest's logging plugin attaches its per-test capture handler
# to the root logger (i.e. here, at collection time) — configure_logging()
# replaces root.handlers wholesale, so calling it later (e.g. inside a test)
# would tear out caplog's handler instead of the other way around. Modules
# under test (e.g. middleware.rbac) use observability.get_logger(), so without
# this, their log calls stay on structlog's un-configured default printer and
# never reach the stdlib `logging` machinery caplog inspects.
from observability import configure_logging

configure_logging(product="okta-one", emf_namespace="OktaOne/StudioApi")

# ── 2. Patch create_async_engine before database.py is imported ──────────────
# database.py calls create_async_engine(DATABASE_URL) at module scope, which
# triggers an asyncpg driver import even with a fake URL.  The mock engine is
# enough for sessionmaker() to initialise AsyncSessionLocal without a driver.
_mock_engine = MagicMock()
_engine_patch = patch(
    "sqlalchemy.ext.asyncio.create_async_engine",
    return_value=_mock_engine,
)
_engine_patch.start()
atexit.register(_engine_patch.stop)

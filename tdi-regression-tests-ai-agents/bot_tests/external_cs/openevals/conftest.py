"""Pytest configuration for external_cs OpenEvals tests.

Provides:
  - Framework fixtures via create_agent_conftest() (test_config, bedrock_model, etc.)
  - call_agent fixture — async callable returning AgentResponse
  - eval_dataset fixture — golden dataset loaded from CSV
"""

import csv
import logging
import os
import sys
from pathlib import Path

import pytest
import pytest_asyncio

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from tdi_ai_testing.types import AgentResponse
from tdi_ai_testing.openevals.config import build_openevals_config
from tdi_ai_testing.openevals.conftest_shared import (
    create_agent_conftest,
    html_report,
    skip_if_no_api_key,
)
from main import call_external_cs, set_auth_cookies, _NO_ANSWER_PREFIX


def _get_test_config(env: str | None = None, agent_key: str | None = None):
    return build_openevals_config(agent_slug=(agent_key or "external_cs"), env=env)


_RESOLVED_CFG, test_config, bedrock_model, _exports = create_agent_conftest(
    "external_cs",
    _get_test_config,
)


# ── Dataset fixtures ─────────────────────────────────────────────────────────

_TESTDATA_DIR = Path(__file__).parent / "testdata" / "dev"
_GOLDEN_CSV = _TESTDATA_DIR / "golden_eval_result.csv"
_BUSINESS_CSV = _TESTDATA_DIR / "business_golden_cases.csv"
_BASELINE_CSV = _TESTDATA_DIR / "baseline_questions.csv"
_MIN_QUESTION_LEN = 20
_SKIP_PATTERNS = ["End User Digest", "TEST TICKET"]


def pytest_addoption(parser):
    try:
        parser.addoption(
            "--limit",
            action="store",
            default=None,
            type=int,
            help="Limit number of dataset rows to evaluate (default: 5)",
        )
    except ValueError:
        pass
    try:
        parser.addoption(
            "--dataset",
            action="store",
            default="baseline",
            help="Dataset: 'baseline' (default, 765 dev team questions), 'golden' (6k rows), or 'business' (44 TSE cases)",
        )
    except ValueError:
        pass


@pytest.fixture(scope="session")
def eval_row_limit(request) -> int:
    cli_limit = request.config.getoption("--limit", default=None)
    if cli_limit:
        return cli_limit
    return int(os.getenv("EVAL_ROW_LIMIT", "20"))


@pytest.fixture(scope="session")
def eval_dataset(request, eval_row_limit) -> list[dict]:
    """Load eval dataset from CSV.

    Supports --dataset=golden (default), --dataset=business, or --dataset=baseline.
    """
    dataset_choice = request.config.getoption("--dataset", default="baseline")

    if dataset_choice == "business":
        return _load_business_dataset(eval_row_limit)
    if dataset_choice == "baseline":
        return _load_baseline_dataset(eval_row_limit)
    return _load_golden_dataset(eval_row_limit)


def _load_golden_dataset(limit: int) -> list[dict]:
    if not _GOLDEN_CSV.exists():
        pytest.skip(f"Golden dataset not found at {_GOLDEN_CSV}")

    seen = set()
    examples = []
    with open(_GOLDEN_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            question = row.get("question", "").strip()

            if len(question) < _MIN_QUESTION_LEN:
                continue
            if any(p.lower() in question.lower() for p in _SKIP_PATTERNS):
                continue
            if question in seen:
                continue

            seen.add(question)
            examples.append({"input": question})

    return examples[:limit]


def _load_business_dataset(limit: int) -> list[dict]:
    if not _BUSINESS_CSV.exists():
        pytest.skip(f"Business dataset not found at {_BUSINESS_CSV}")

    examples = []
    with open(_BUSINESS_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            question = row.get("question", "").strip()

            if len(question) < _MIN_QUESTION_LEN:
                continue

            examples.append({
                "input": question,
                "case_id": row.get("case_id", ""),
                "product": row.get("product", ""),
            })

    return examples[:limit]


def _load_baseline_dataset(limit: int) -> list[dict]:
    if not _BASELINE_CSV.exists():
        pytest.skip(f"Baseline dataset not found at {_BASELINE_CSV}")

    examples = []
    with open(_BASELINE_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            question = row.get("question", "").strip()

            if len(question) < _MIN_QUESTION_LEN:
                continue

            examples.append({"input": question})

    return examples[:limit]


# ── Agent invocation fixture ─────────────────────────────────────────────────

@pytest.fixture(scope="session")
def call_agent():
    """Async callable that invokes the External CS bot.

    Returns AgentResponse with .text (bot reply), .status (HTTP code), .raw (full body).
    """
    async def _call(question: str) -> AgentResponse:
        return await call_external_cs(question)
    return _call


# ── LangSmith trace extractor fixture ────────────────────────────────────────

_ENV = os.getenv("TEST_ENV", "dev").upper()
_LANGSMITH_SECRET_NAME = f"External_CS_{_ENV}_Credentials"

logger = logging.getLogger(__name__)


@pytest.fixture(scope="session")
def trace_extractor():
    """LangSmith trace extractor — credentials loaded from AWS Secrets Manager."""
    from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
    from tdi_ai_testing.openevals.langsmith_trace import LangSmithTraceExtractor

    SecretManagerHelper.load_secrets_to_env([_LANGSMITH_SECRET_NAME])

    endpoint = os.getenv("LANGSMITH_ENDPOINT", "")
    api_key = os.getenv("LANGSMITH_API_KEY", "")
    project_name = os.getenv("LANGSMITH_PROJECT", "")

    if not api_key or not endpoint:
        pytest.skip(
            f"LangSmith credentials not found in '{_LANGSMITH_SECRET_NAME}'. "
            "Need LANGSMITH_ENDPOINT, LANGSMITH_API_KEY, LANGSMITH_PROJECT."
        )

    return LangSmithTraceExtractor(
        endpoint=endpoint,
        api_key=api_key,
        project_name=project_name,
    )


# ── Authenticated session fixture ───────────────────────────────────────────

# Escape hatch for running evals without auth when login is broken. Results are
# unreliable in that mode, so it must be opted into explicitly.
_ALLOW_UNAUTH_ENV = "ALLOW_UNAUTH_EVALS"


@pytest_asyncio.fixture(scope="session", loop_scope="session", autouse=True)
async def _authenticate_agent_session():
    """Login via community portal once — all eval calls use authenticated session.

    Bypasses the 100 req/day rate limit for unauthenticated users in DEV.

    Fails the run if no cookies are obtained: evals against the rate-limited
    unauthenticated endpoint produce misleading results rather than honest
    failures. Set ALLOW_UNAUTH_EVALS=1 to run unauthenticated anyway.
    """
    from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

    SecretManagerHelper.load_secrets_to_env([_LANGSMITH_SECRET_NAME])

    cookies: dict[str, str] = {}
    reason = ""
    try:
        from bot_tests.external_cs.utils.idgw_auth_helper import IdgwAuthHelper

        auth = await IdgwAuthHelper().run_community_login()
        cookies = auth.get("cookies", {})
        if not cookies:
            reason = "community login returned no cookies"
    except Exception as exc:
        logger.error("Community login failed", exc_info=True)
        reason = f"community login raised {type(exc).__name__}: {exc}"

    if cookies:
        set_auth_cookies(cookies)
        logger.info("Authenticated session established (%d cookies)", len(cookies))
    elif os.getenv(_ALLOW_UNAUTH_ENV) == "1":
        logger.warning(
            "Running UNAUTHENTICATED (%s=1) — %s. The 100 req/day limit applies "
            "and eval results may be unreliable.",
            _ALLOW_UNAUTH_ENV,
            reason,
        )
    else:
        pytest.fail(
            f"Authentication required for evals — {reason}. Evals against the "
            f"unauthenticated endpoint hit a 100 req/day limit and produce "
            f"misleading results. Set {_ALLOW_UNAUTH_ENV}=1 to override."
        )

    yield

    # Clear the module-global auth state so it cannot leak into a subsequent
    # session (xdist worker reuse, or an in-process rerun).
    set_auth_cookies({})


__all__ = [
    *_exports,
    "call_agent",
    "eval_dataset",
    "eval_row_limit",
    "trace_extractor",
]

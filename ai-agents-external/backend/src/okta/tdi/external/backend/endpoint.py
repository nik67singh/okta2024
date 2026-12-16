import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from okta.tdi.external.backend.data.db.client import close_agent_db_pool
from okta.tdi.external.backend.data.guard import init_pii_engine
from okta.tdi.external.backend.routes.v1.eval import router as v1_eval_router
from okta.tdi.external.backend.routes.v1.data import router as v1_data_router
from okta.tdi.external.backend.routes.v1.guard import router as v1_guard_router
from okta.tdi.external.common.aws.s3 import s3_download_unzip, bucket_and_key
from okta.tdi.external.common.cache.client import close_cache_client
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import logger, check_true

log = logger(__name__)


def init_env():
    Env.set_current(
        default_env={
            "service_name": "backend",
            # numeric vars set as strings because those are defaults for OS env vars which are strings, so keeping types consistent
            "db_port": "5432",
            "prompt_storage": "file",
            "snippet_storage": "file",
            "chat_history_runs": "10",  # in runs, each run is ~2 messages, 20-30 messages is good for most cases, 40-50 messages start to compete for attention with system prompt instructions
            "intent_detect": "enabled",  # enabled (embed + deep), embed, deep, disabled
            "intent_threshold": "0.7",
            "guardrails_enabled": "true",
            "bedrock_guardrail_version": "DRAFT",
            "pii_recognizer_score": "1.0",
            "pii_full_mask": "***sensitive***",
            "kb_threshold": "0.7",
            "kb_expansion_enabled": "true",
            "llm_rate_enabled": "true",
            "llm_rate": "1.0,5",  # global 1 RPS with burst of 5
            "postgres_uri": os.getenv("DATABASE_URI"),  # LG will change DATABASE_URI for in-memory backend, but in prod it will be actual URI
        },
        # langchain chat compatible model name, MUST be prefixed with model provider, e.g. "openai:gpt-4o"
        os_env={
            "aws_region": "AWS_REGION",  # required by AWS SDK for some services
            "app_bucket": "APP_BUCKET",
            "app_secrets_arn": "APP_SECRETS_ARN",
            "prompt_storage": "PROMPT_STORAGE",
            "snippet_storage": "SNIPPET_STORAGE",
            "sys_llm": "SYS_LLM",
            "chat_llm": "CHAT_LLM",
            "intent_llm": "INTENT_LLM",
            "llm_rate": "LLM_RATE",
            "llm_rate_enabled": "LLM_RATE_ENABLED",
            "intent_threshold": "INTENT_THRESHOLD",
            "intent_detect": "INTENT_DETECT",  # enabled (embed + deep), embed, deep, disabled
            "guardrails_enabled": "GUARDRAILS_ENABLED",
            "bedrock_guardrail_id": "BEDROCK_GUARDRAIL_ID",
            "bedrock_guardrail_version": "BEDROCK_GUARDRAIL_VERSION",
            "pii_recognizer_score": "PII_RECOGNIZER_SCORE",
            "pii_allow_list": "PII_ALLOW_LIST",
            "embedding_model": "EMBEDDING_MODEL",
            "embedding_model_bucket": "EMBEDDING_MODEL_BUCKET",
            "spacy_model": "SPACY_MODEL",
            "kb_threshold": "KB_THRESHOLD",
            "kb_expansion_enabled": "KB_EXPANSION_ENABLED",
            "mcp_url": "MCP_URL",
            "db_schema": "DB_SCHEMA",
            "db_secret_arn": "DB_SECRET_ARN",  # takes precedence over db_user and db_password
            "postgres_uri": "POSTGRES_URI",
            "jobs_per_worker": "N_JOBS_PER_WORKER",  # this also is recognized by the langgraph
            # the settings below are set through OS ENV in local runs but in deployed env either come from SSM or Secrets Manager
            "cache_uri": "CACHE_URI",
            "openai_api_key": "OPENAI_API_KEY",
        },
        ssm_env={
            "prefix": os.getenv("SSM_PREFIX"),
            "parameters": {
                "feature_flag": "FeatureFlag",  # a placeholder
                "bedrock_guardrail_id": "BedrockGuardrailId",
                "bedrock_guardrail_version": "BedrockGuardrailVersion",
            }
        } if os.getenv("SSM_PREFIX") is not None else None,
        secrets_env={
            "secrets_name": os.getenv("APP_CONFIG_SECRET_NAME"),
            "parameters": {
                "cache_uri": "CACHE_URI",
                "openai_api_key": "OPENAI_API_KEY",
            }
        } if os.getenv("APP_CONFIG_SECRET_NAME") is not None else None
    )
    Env.current().print()


def download_embedding_model():
    s3_url = f"s3://{Env.current().app_bucket}/models/{Env.current().embedding_model}.zip"
    log.info(f"Downloading embedding model from: {s3_url}")
    bucket, key = bucket_and_key(s3_url)
    st_cache_path = os.getenv("SENTENCE_TRANSFORMERS_HOME")
    s3_download_unzip(path=st_cache_path, bucket=bucket, key=key)
    check_true(os.path.isdir(st_cache_path), f"Directory {st_cache_path} does not exist")


@asynccontextmanager
async def lifespan(this: FastAPI):
    download_embedding_model()
    init_pii_engine()
    yield
    await close_cache_client()
    await close_agent_db_pool()


init_env()


app = FastAPI(
    lifespan=lifespan,
    docs_url=None,      # Disables Swagger UI
    redoc_url=None,     # Disables Redoc
    openapi_url=None
)

app.include_router(v1_data_router, prefix="/v1/data", tags=["Data"])

app.include_router(v1_eval_router, prefix="/v1/eval", tags=["Eval"])

app.include_router(v1_guard_router, prefix="/v1/guard", tags=["Guard"])

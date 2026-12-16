"""Hybrid RRF query: Gate 1 (ALB OIDC) → Gate 2 (Valkey space filter) →
   Gate 3 (FGA BatchCheck, explicit ACL only) → embed → OpenSearch → audit.

OpenSearch 3.x native RRF via hybrid query + normalization-processor pipeline.
One request replaces the previous two-request (BM25 + kNN) parallel pattern.
Pipeline setup (one-time):
    PUT /_search/pipeline/rrf-pipeline
    { "phase_results_processors": [{
        "normalization-processor": {
            "normalization": {"technique": "rrf", "parameters": {"rank_constant": 60}},
            "combination":   {"technique": "arithmetic_mean"}
        }
    }]}
Index-level default (one-time, avoids passing pipeline on every request):
    PUT /knowledge-en/_settings
    { "index.search.default_pipeline": "rrf-pipeline" }
"""
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

# ── FGA permission cache ────────────────────────────────────────────
# Key: (user_id, fga_object_id) → (allowed: bool, expires_at: float)
# TTL: 300s — permissions don't change faster than this
_FGA_CACHE: dict[tuple, tuple[bool, float]] = {}
_FGA_CACHE_TTL = int(os.environ.get("FGA_CACHE_TTL", "300"))


def _fga_cache_get(user_id: str, obj: str) -> bool | None:
    entry = _FGA_CACHE.get((user_id, obj))
    if entry and time.monotonic() < entry[1]:
        return entry[0]
    return None


def _fga_cache_set(user_id: str, results: dict[str, bool]) -> None:
    exp = time.monotonic() + _FGA_CACHE_TTL
    for obj, allowed in results.items():
        _FGA_CACHE[(user_id, obj)] = (allowed, exp)


import boto3
import concurrent.futures
import hashlib
import json
from botocore.config import Config as BotocoreConfig
from opensearchpy import OpenSearch, RequestsHttpConnection, AWSV4SignerAuth
from openfga_sdk import ClientConfiguration, OpenFgaClient
from openfga_sdk.client.models import ClientBatchCheckItem, ClientCheckRequest, ClientBatchCheckRequest
from openfga_sdk.credentials import Credentials, CredentialConfiguration
import asyncio
import psycopg2
import psycopg2.extras
from ..db import get_conn

from ..cache.space_cache import SpaceCache
from ..cache.agent_config_cache import AgentConfigCache
from ..cache.collection_resolver import CollectionResolver
from ..cache.query_result_cache import QueryResultCache
from .kg_manager import KGManager


# ── helpers ────────────────────────────────────────────────────────

def _is_local() -> bool:
    return bool(os.environ.get("OPENSEARCH_USER") and os.environ.get("OPENSEARCH_PASS"))


# Map source_system name → index name
SOURCE_INDEX_MAP = {
    "confluence":        "knowledge-confluence",
    "servicenow":        "knowledge-servicenow",
    "gdrive":            "knowledge-gdrive",
    "salesforce":        "knowledge-salesforce",
    "public-okta":       "knowledge-public-okta",
    "public-auth0":      "knowledge-public-auth0",
    "public-developer":  "knowledge-public-developer",
    "simpplr":           "knowledge-simpplr",
    "highspot":          "knowledge-highspot",
    "okta-kb":           "knowledge-okta-kb",
    "auth0-blog":        "knowledge-auth0-blog",
    "auth0-developer":   "knowledge-auth0-developer",
    "auth0-docs":        "knowledge-auth0-docs",
    "public-okta-www":   "knowledge-public-okta-www",
    "rewards-okta":      "knowledge-rewards-okta",
}

# Reverse map: _index → source_system slug. Used to derive source_system from
# the _index field when _source.metadata.source_system isn't populated (older
# chunks indexed before the nested-metadata schema landed).
_INDEX_TO_SOURCE: dict[str, str] = {v: k for k, v in SOURCE_INDEX_MAP.items()}


def _hit_source_system(hit: dict) -> str:
    """Derive a hit's source_system slug deterministically.

    Tries (in order):
      1. _source.metadata.source_system  (new nested schema)
      2. _source.source_system            (legacy flat schema)
      3. reverse-mapped _index            (fallback — _index is always present)
    Returns "" when none resolve.
    """
    src  = hit.get("_source") or {}
    meta = src.get("metadata") or {}
    return (
        meta.get("source_system")
        or src.get("source_system")
        or _INDEX_TO_SOURCE.get(hit.get("_index", ""), "")
        or ""
    )

# Explicit allowlist of indices confirmed populated (>0 docs).
# Add a source here once its connector has finished a full ingest run.
# Override via OPENSEARCH_INDEX env var for dev/migration runs.
POPULATED_SOURCES: set[str] = {
    "highspot",          # 17 991 chunks — Highspot sales content
    "confluence",        # 32 055 chunks — internal Confluence
    "simpplr",           #  6 163 chunks — Simpplr intranet
    "servicenow",        #  6 987 chunks — ServiceNow KB
    "gdrive",            #  4 347 chunks — Google Drive
    "auth0-blog",        #  1 824 chunks — Auth0 blog
    "auth0-developer",   #  2 192 chunks — Auth0 developer portal
    "auth0-docs",        #    188 chunks — Auth0 documentation
    "rewards-okta",      #    428 chunks — Okta rewards/benefits pages
    "salesforce",        # 47 163 chunks — Salesforce CRM records
    "public-okta",       # 21 538 chunks — help.okta.com
    "public-okta-www",   #  8 671 chunks — okta.com website
    "public-developer",  # 17 992 chunks — developer.okta.com
    # "public-auth0",    #      6 chunks — auth0.com (too sparse)
    # "okta-kb",         # not yet indexed — support.okta.com KBAs
}

# Human-readable display names for each source system (used in Streamlit UI).
SOURCE_DISPLAY_NAMES: dict[str, str] = {
    "confluence":       "Confluence",
    "servicenow":       "ServiceNow",
    "gdrive":           "Google Drive",
    "salesforce":       "Salesforce",
    "public-okta":      "Okta Docs",
    "public-auth0":     "Auth0 Docs",
    "public-developer": "Developer Docs",
    "simpplr":          "Simpplr",
    "highspot":         "Highspot",
    "okta-kb":          "Okta KB",
    "auth0-blog":       "Auth0 Blog",
    "auth0-developer":  "Auth0 Developer",
    "auth0-docs":       "Auth0 Docs",
    "public-okta-www":  "Okta Website",
    "rewards-okta":     "Okta Rewards",
}

_ALL_INDICES = ",".join(
    v for k, v in SOURCE_INDEX_MAP.items()
    if k in POPULATED_SOURCES
)

# Sources whose content is publicly accessible on the internet.
# These bypass Gate 2 space-level FGA filtering — a chunk from any of these
# source_systems is retrievable by any user (including anonymous) regardless
# of whether FGA tuples grant the user access to the space. Gate 3 still
# applies for any doc that has has_explicit_acl=True, which should never be
# the case for these sources.
_PUBLIC_SOURCES: set[str] = {
    "public-okta",        # help.okta.com
    "public-developer",   # developer.okta.com
    "public-okta-www",    # okta.com
    "public-auth0",       # auth0.com/docs
    "auth0-blog",         # auth0.com/blog
    "auth0-developer",    # developer.auth0.com
    "auth0-docs",         # auth0.com/docs
    "rewards-okta",       # rewards.okta.com
}

_PRIVATE_SOURCES: set[str] = {
    "salesforce",        # salesforce articles
    "gdrive",            # gdrive
}

# Sources that are internal but all-employee: any authenticated Okta employee may
# read them without a per-space FGA grant. Unlike _PUBLIC_SOURCES (open to anyone,
# including anonymous), the employee bypass requires is_employee=True — derived from
# the caller's email domain at the entry point (see EMPLOYEE_EMAIL_DOMAINS in
# mcp_server/server.py), NOT from an FGA group:okta-employees#member lookup.
# GDrive / Salesforce are intentionally excluded: they are per-doc / native ACL and
# must still go through FGA Gate 2 (space grants) + Gate 3 (per-doc BatchCheck).
_EMPLOYEE_SOURCES: set[str] = {
    "highspot",     # sales enablement — all-employee internal
    "confluence",   # internal wiki
    "simpplr",      # intranet
}
# Index names the employee bypass matches on (by _index, like the public bypass —
# so it is independent of space_id format / population). Override with the
# EMPLOYEE_INDICES env var (comma-separated index names) to add or remove sources
# without a code change.
_EMPLOYEE_INDICES: list[str] = (
    [i.strip() for i in os.environ["EMPLOYEE_INDICES"].split(",") if i.strip()]
    if os.environ.get("EMPLOYEE_INDICES")
    else [SOURCE_INDEX_MAP[s] for s in _EMPLOYEE_SOURCES if s in SOURCE_INDEX_MAP]
)

_PRIVATE_INDICES: list[str] = (
    [i.strip() for i in os.environ.get("PRIVATE_INDICES").split(",") if i.strip()]
    if os.environ.get("PRIVATE_INDICES")
    else [SOURCE_INDEX_MAP[s] for s in _PRIVATE_SOURCES if s in SOURCE_INDEX_MAP]
)


def _resolve_index(source_systems: list[str] | None = None) -> str:
    """
    Returns comma-separated index string for OpenSearch multi-index search.
    None / empty → all per-source indices (full knowledge base).
    ['confluence','servicenow'] → 'knowledge-confluence,knowledge-servicenow'
    """
    if not source_systems:
        return os.environ.get("OPENSEARCH_INDEX", _ALL_INDICES)
    indexes = [SOURCE_INDEX_MAP.get(s, f"knowledge-{s}") for s in source_systems]
    return ",".join(indexes)


# Search pipeline name — created once in OpenSearch, applied per-request or as index default.
# Override via SEARCH_PIPELINE env var if the pipeline has a different name.
_PIPELINE = os.environ.get("SEARCH_PIPELINE", "rrf-pipeline")

# Source-preference boost: when a caller supplies an *ordered* list of >1 source,
# the order is treated as a preference. A result from the source at preference
# index i is multiplied by (1 + _SOURCE_PREF_STEP * (N-1-i)) before re-sorting, so
# the most-preferred source's chunks rank (and feed the LLM) ahead of equally-scored
# chunks from less-preferred sources. Default 0.03 → +3% per preference rank.
# Set SOURCE_PREF_STEP=0 to disable.
_SOURCE_PREF_STEP = float(os.environ.get("SOURCE_PREF_STEP", "0.03"))

# Cap on the sibling-fetch fan-out pool size (see QueryHandler.run). Distinct
# parent_record_ids scales with k, which is caller-supplied and unbounded from
# this module's perspective — sizing the pool at len(parents_to_fetch) would let
# one query with a large k spin up hundreds of threads, on top of every other
# concurrent query doing the same, competing with the tool executor's own
# threads for the same downstream connections. Capping means excess parents
# queue through the same small pool instead of each getting their own thread.
_SIBLING_FETCH_MAX_WORKERS = int(os.environ.get("SIBLING_FETCH_MAX_WORKERS", "4"))


def _space_filter(allowed_spaces: list[str], is_employee: bool = False, is_authorized_m2m_agent: bool = False) -> dict | None:
    """Build OpenSearch filter clause for Gate 2 space pre-filter.

    Fields and why they're what they are:
      - `_index` is OpenSearch's built-in per-doc metadata field (always keyword-matchable)
        and maps 1:1 to source_system: docs in `knowledge-public-okta` are `public-okta`
        docs, etc. Used for the public bypass because it doesn't depend on whether the
        `source_system`/`source_tags` field was correctly populated at index time.
        (source_system is only present nested under `metadata.source_system`; the
        `source_tags.keyword` subfield is empty for chunks indexed before it was added.)
      - `space_id` is the per-doc space identifier (mapped as `keyword` directly — no
        `.keyword` subfield exists on this index, so we match the field itself).
        Populated for Confluence / Simpplr / Highspot; empty for GDrive / ServiceNow /
        public-* / Salesforce (pre-existing indexing bug in the embedding worker —
        out of scope here).

    A chunk is retrievable if ANY of:
      - its space_id is in the user's allowed_spaces (per-user FGA grants), OR
      - it lives in one of the public-source indices (index name match), OR
      - the caller is an Okta employee (is_employee) AND it lives in one of the
        all-employee internal indices (_EMPLOYEE_INDICES) — this replaces the need
        for a per-user group:okta-employees#member FGA grant on internal sources.

    Degrades to public-only when allowed_spaces is empty and is_employee is False,
    so an unknown / anonymous caller still gets help.okta.com / developer.okta.com
    when FGA lookup fails, but no internal content.
    """
    # for authorized M2M agent V4 employee clause and private clause has been relaxed
    public_indices  = [SOURCE_INDEX_MAP[s] for s in _PUBLIC_SOURCES if s in SOURCE_INDEX_MAP]
    public_clause   = {"terms": {"_index":   public_indices}}   if public_indices else None
    if is_authorized_m2m_agent:
        employee_clause = {"terms": {"_index":  _EMPLOYEE_INDICES}} if _EMPLOYEE_INDICES else None
        private_clause  = {"terms": {"_index": _PRIVATE_INDICES}} if _PRIVATE_INDICES else None
    else:
        employee_clause = {"terms": {"_index":   _EMPLOYEE_INDICES}} if (is_employee and _EMPLOYEE_INDICES) else None
        private_clause  = {"terms": {"space_id": allowed_spaces}}    if allowed_spaces else None

    clauses = [c for c in (private_clause, public_clause, employee_clause) if c]
    logger.info(
        "space_filter.composition is_employee=%s is_authorized_m2m_agent=%s "
        "allowed_spaces_count=%d clauses_built=%d "
        "private_clause=%s public_clause=%s employee_clause=%s, allowed_spaces=%s",
        is_employee, is_authorized_m2m_agent, len(allowed_spaces),
        len(clauses),
        bool(private_clause), bool(public_clause), bool(employee_clause), allowed_spaces,
    )
    logger.debug(
        "space_filter.detail private=%s public_indices=%d employee_indices=%d",
        private_clause, len(public_indices), len(_EMPLOYEE_INDICES),
    )
    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"bool": {"should": clauses, "minimum_should_match": 1}}


def _apply_filter(base_query: dict, filter_clause: dict | None) -> dict:
    """Wrap a BM25/match query in bool.must + filter when a filter clause is provided."""
    if filter_clause is None:
        return base_query
    return {"bool": {"must": base_query, "filter": filter_clause}}


def _apply_knn_filter(embedding: list[float], k: int, filter_clause: dict | None) -> dict:
    """Build a kNN query with the space filter as a pre-filter (inside the knn block).
    Pre-filter restricts the HNSW search to matching docs before finding top-k neighbours,
    unlike bool.must post-filter which retrieves top-k from all docs then eliminates —
    that causes 0 kNN results when the user's spaces aren't in the top-k globally."""
    knn_body: dict = {"vector": embedding, "k": k}
    if filter_clause:
        knn_body["filter"] = filter_clause
    return {"knn": {"chunk_vector": knn_body}}


def _os_client() -> OpenSearch:
    """IAM auth — used in ECS/VPC. Local dev uses requests directly in _os_search()."""
    endpoint    = os.environ["OPENSEARCH_ENDPOINT"].replace("https://", "").replace("http://", "")
    credentials = boto3.Session().get_credentials()
    region      = os.environ.get("AWS_DEFAULT_REGION", "us-west-2")
    auth        = AWSV4SignerAuth(credentials, region, "es")
    return OpenSearch(
        hosts=[{"host": endpoint, "port": 443}],
        http_auth=auth,
        use_ssl=True,
        verify_certs=True,
        connection_class=RequestsHttpConnection,
        timeout=int(os.environ.get("OPENSEARCH_TIMEOUT_SECONDS", "25")),
        max_retries=int(os.environ.get("OPENSEARCH_MAX_RETRIES", "0")),
        retry_on_timeout=False,
    )


def _fga_config() -> ClientConfiguration:
    return ClientConfiguration(
        api_url  = os.environ.get("AUTH0_FGA_API_URL", "https://api.us1.fga.dev"),
        store_id = os.environ["AUTH0_FGA_STORE_ID"],
        authorization_model_id = os.environ.get("AUTH0_FGA_MODEL_ID", ""),
        credentials = Credentials(
            method="client_credentials",
            configuration=CredentialConfiguration(
                api_issuer    = os.environ.get("AUTH0_FGA_TOKEN_ISSUER", "auth.fga.dev"),
                api_audience  = os.environ.get("AUTH0_FGA_API_AUDIENCE", "https://api.us1.fga.dev/"),
                client_id     = os.environ["AUTH0_FGA_CLIENT_ID"],
                client_secret = os.environ["AUTH0_FGA_CLIENT_SECRET"],
            ),
        ),
    )


# ── Bedrock client singleton ────────────────────────────────────────
# Created once per process; reuses the underlying HTTP connection pool
# so subsequent calls skip TCP handshake + TLS negotiation (~20s saved
# on cold Bedrock on-demand endpoints).
_BEDROCK_CLIENT = None

def _bedrock_client():
    global _BEDROCK_CLIENT
    if _BEDROCK_CLIENT is None:
        _timeout = int(os.environ.get("BEDROCK_TIMEOUT_SECONDS", "30"))
        _BEDROCK_CLIENT = boto3.client(
            "bedrock-runtime",
            region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"),
            config=BotocoreConfig(
                read_timeout=_timeout,
                connect_timeout=5,
            ),
        )
    return _BEDROCK_CLIENT


# ── Embed cache (Valkey-backed, 1h TTL) ────────────────────────────
# Key: embed:{sha256(model:query_text)} — model is part of the key so
# switching BEDROCK_EMBEDDING_MODEL doesn't serve stale vectors.
# Degrades silently if Valkey is unavailable.
_EMBED_CACHE_TTL = int(os.environ.get("EMBED_CACHE_TTL", "3600"))
_embed_valkey = None

def _embed_cache_client():
    global _embed_valkey
    if _embed_valkey is not None:
        return _embed_valkey
    endpoint = os.environ.get("VALKEY_ENDPOINT")
    if not endpoint:
        return None
    try:
        import valkey as _valkey_mod
        tls = os.environ.get("VALKEY_TLS", "false").lower() == "true"
        kwargs = dict(
            host                   = endpoint,
            port                   = int(os.environ.get("VALKEY_PORT", "6379")),
            password               = os.environ.get("VALKEY_AUTH_TOKEN") or None,
            decode_responses       = False,
            socket_timeout         = 3,
            socket_connect_timeout = 3,
        )
        if tls:
            kwargs["ssl"] = True
            kwargs["ssl_cert_reqs"] = "none"
        _embed_valkey = _valkey_mod.Valkey(**kwargs)
        _embed_valkey.ping()
    except Exception:
        _embed_valkey = None
    return _embed_valkey


def _embed(text: str) -> list[float]:
    """
    Embed a query using Cohere with input_type="search_query".
    This MUST differ from document embeddings (input_type="search_document")
    — Cohere's model produces aligned vectors only when these are distinguished.

    Results are cached in Valkey (EMBED_CACHE_TTL, default 3600s) keyed by
    sha256(model:text) so repeated or identical queries skip Bedrock entirely.
    """
    model = os.environ.get("BEDROCK_EMBEDDING_MODEL", "cohere.embed-english-v3")
    cache_key = "embed:" + hashlib.sha256(f"{model}:{text}".encode()).hexdigest()

    vc = _embed_cache_client()
    if vc is not None:
        try:
            cached = vc.get(cache_key)
            if cached:
                return json.loads(cached)
        except Exception:
            pass

    resp = _bedrock_client().invoke_model(
        modelId=model,
        body=json.dumps({
            "texts":      [text],
            "input_type": "search_query",
        }),
        contentType="application/json",
        accept="application/json",
    )
    embedding = json.loads(resp["body"].read())["embeddings"][0]

    if vc is not None:
        try:
            vc.setex(cache_key, _EMBED_CACHE_TTL, json.dumps(embedding))
        except Exception:
            pass

    return embedding


# ── result types ───────────────────────────────────────────────────

@dataclass
class QueryResult:
    rank: int
    doc_id: str
    chunk_id: str | None
    title: str
    content_url: str
    chunk_text: str
    space_key: str
    source_system: str
    version_number: int
    author_email: str
    s3_key: str
    bm25_score: float
    ann_score: float
    combined_score: float
    fga_object_id: str
    fga_permitted: bool
    doc_version:            int = 0   # lineage version — 0 if not yet tracked
    doc_version_indexed_at: str = ""  # ISO timestamp when this version was indexed
    source_modified_at:     str = ""  # source_modified_at → crawled_at fallback
    os_explanation: dict = field(default_factory=dict)
    section_heading:   str = ""
    parent_record_id:  str = ""
    related_chunks:    list = field(default_factory=list)


@dataclass
class QueryResponse:
    query_id: str
    query_text: str
    user_id: str
    total_retrieved: int
    total_permitted: int
    fga_filtered_count: int
    retrieval_ms: int
    fga_ms: int
    total_ms: int
    results: list[QueryResult]
    agent_id: str | None = None
    expanded_query: str = ""  # KG-expanded query (empty if no expansion applied)
    prompt_user_email: str | None = None  # set when a Prompt Playground custom prompt drove the query
    prompt_name: str | None = None


# ── main handler ───────────────────────────────────────────────────

class QueryHandler:
    def __init__(self):
        self.local       = _is_local()
        self.os          = None if self.local else _os_client()
        # Base URL for the basic-auth (requests) path. Defaults to the local tunnel
        # but honors OPENSEARCH_ENDPOINT so the same basic-auth path works in-cluster
        # against the VPC domain (FGAC internal user) — not just localhost:9200.
        self._os_base    = os.environ.get("OPENSEARCH_ENDPOINT", "https://localhost:9200").rstrip("/")
        self.index       = os.environ.get("OPENSEARCH_INDEX", _ALL_INDICES)
        self.prefetch_k  = int(os.environ.get("PREFETCH_K", "15"))
        self.default_k   = int(os.environ.get("DEFAULT_K", "5"))
        self.recency_weight    = float(os.environ.get("RECENCY_WEIGHT", "0.15"))
        self.recency_half_life = float(os.environ.get("RECENCY_HALF_LIFE_DAYS", "365"))
        # Per-source overrides: RECENCY_WEIGHT_HIGHSPOT / RECENCY_HALF_LIFE_DAYS_HIGHSPOT etc.
        self._recency_overrides: dict[str, tuple[float, float]] = {}
        for src in SOURCE_INDEX_MAP:
            src_key = src.upper().replace("-", "_")
            w = os.environ.get(f"RECENCY_WEIGHT_{src_key}")
            h = os.environ.get(f"RECENCY_HALF_LIFE_DAYS_{src_key}")
            if w is not None or h is not None:
                self._recency_overrides[src] = (
                    float(w) if w is not None else self.recency_weight,
                    float(h) if h is not None else self.recency_half_life,
                )
        self.space_cache         = SpaceCache()           # Gate 2: Valkey space membership cache
        self.agent_config_cache  = AgentConfigCache()    # Agent source scoping
        self.collection_resolver = CollectionResolver()  # data_collection_ids → source slugs
        self.kg_manager          = KGManager()            # Knowledge graph query expansion
        self.query_result_cache  = QueryResultCache()    # raw OS hits, pre-Gate-3, pre-rerank

    def run(self, user_id: str, query_text: str, k: int | None = None,
            source_systems: list[str] | None = None,
            data_collection_ids: list[str] | None = None,
            agent_id: str | None = None,
            is_employee: bool = True,
            is_delegated: bool = False,
            enable_reranking: bool = False,
            use_kg_expansion: bool = False,
            prompt_user_email: str | None = None,
            prompt_name: str | None = None) -> QueryResponse:
        """
        source_systems:       optional filter e.g. ['confluence','servicenow']
                              None = search all sources via knowledge-en alias
        data_collection_ids:  optional list of data_collection_configs UUIDs — resolved
                              to source_system slugs at query time and merged with any
                              agent_source_tags filter. Takes effect alongside (not
                              instead of) source_systems when both are provided.
        agent_id:             optional agent scoping — limits results to the agent's
                              allowed_sources.
        is_employee:          True if the caller is an internal Okta employee. The MCP
                              entry point derives this from the caller's email domain
                              (EMPLOYEE_EMAIL_DOMAINS, default okta.com) — see
                              mcp_server.server._is_employee. Grants the all-employee
                              internal-source bypass in _space_filter (_EMPLOYEE_INDICES).
        """
        t0   = time.monotonic()
        k    = k or self.default_k
        qid  = str(uuid.uuid4())

        # ── INFO: request fingerprint / lifecycle logging ─────────────
        # query_text is truncated to 120 chars to avoid logging entire prompt
        # bodies. Toggle DEBUG to see the full text.
        logger.info(
            "query.start qid=%s agent_id=%s k=%d "
            "source_systems=%s data_collection_ids=%s is_employee=%s query_len=%d user_id_present=%s",
            qid, agent_id, k,
            source_systems, data_collection_ids, is_employee, len(query_text or ""), bool(user_id),
        )
        logger.debug(
            "query.preview qid=%s query_preview=%r",
            qid, (query_text or "")[:120],
         )

        # Caller's explicit source ordering = preference for answer generation.
        # Captured before agent-scoping below may overwrite source_systems.
        pref_order = list(source_systems) if source_systems else None

        embedding = _embed(query_text)
        # 2. Gate 2 — space filter (Valkey cache → FGA ListObjects on miss)
        #    Fetches which spaces user can access and passes as OpenSearch terms filter.
        #    Eliminates unauthorized docs before scoring. Degrades gracefully if Valkey down.
        allowed_spaces = self.space_cache.get_allowed_spaces(user_id)

        # Agent source scoping: resolve allowed source_tags
        agent_source_tags: list[str] | None = None
        agent_scope_fail_closed = False
        if agent_id:
            agent_cfg = self.agent_config_cache.get(agent_id)
            if agent_cfg:
                # OpenSearch source_tags terms filter: scope search to the agent's
                # data_source_ids. This is content-scoping (which docs to consider).
                data_source_ids = [entry.get("data_source_id") for entry in agent_cfg if entry.get("data_source_id")]
                logger.info(
                    "agent_scope.cache_refresh_attempt qid=%s agent_id=%s data_source_ids=%d",
                    qid, agent_id, len(data_source_ids),
                )

                if not data_source_ids:
                    # Stale cache/config shape (missing data_source_id) can broaden
                    # results by silently dropping the terms filter. Try a cache
                    # refresh once, then fail closed for this scoped request.
                    logger.warning(
                        "agent_scope.missing_data_source_ids qid=%s agent_id=%s cfg_entries=%d",
                        qid, agent_id, len(agent_cfg),
                    )
                    self.agent_config_cache.invalidate(agent_id)
                    refreshed_cfg = self.agent_config_cache.get(agent_id)
                    refreshed_ids = [
                        entry.get("data_source_id")
                        for entry in (refreshed_cfg or [])
                        if entry.get("data_source_id")
                    ]

                    if refreshed_ids:
                        logger.info(
                            "agent_scope.cache_refresh_recovered qid=%s agent_id=%s data_source_ids=%d",
                            qid, agent_id, len(refreshed_ids),
                        )
                        agent_cfg = refreshed_cfg
                        data_source_ids = refreshed_ids
                    elif refreshed_cfg:
                        # Refreshed config is still present but malformed: fail closed.
                        agent_scope_fail_closed = True
                        agent_source_tags = ["__deny_all_agent_scope__"]
                        source_systems = []
                        logger.error(
                            "agent_scope.fail_closed qid=%s agent_id=%s reason=missing_data_source_ids_after_refresh",
                            qid, agent_id,
                        )
                    else:
                        # No bindings after refresh means effectively unscoped.
                        # Preserve legacy behavior: do not deny-all in this case.
                        agent_cfg = None
                        data_source_ids = []
                        logger.info(
                            "agent_scope.unbound_after_refresh qid=%s agent_id=%s",
                            qid, agent_id,
                        )

                if not agent_scope_fail_closed:
                    agent_source_tags = data_source_ids or None

                logger.info(
                    "agent_scope.final qid=%s agent_id=%s source_tags=%s",
                    qid, agent_id, agent_source_tags,
                )

                # Route to per-source indices when agent config is present.
                # knowledge-en is a legacy combined index that doesn't include all
                # per-source indices (auth0-blog, highspot, public-okta, etc.).
                # Without this, agent queries hit knowledge-en, find 0 matching
                # source_tags docs, and return empty results.
                if source_systems is None and not agent_scope_fail_closed and agent_cfg:
                    source_systems = [s["source"] for s in agent_cfg if "source" in s]

        # Collection scoping: resolve data_collection_ids → source slugs and merge
        # into agent_source_tags. Runs after agent scoping so both filters stack.
        if data_collection_ids and not agent_scope_fail_closed:
            collection_tags = self.collection_resolver.get(data_collection_ids)
            if collection_tags:
                agent_source_tags = list(set((agent_source_tags or []) + collection_tags))
                if source_systems is None:
                    source_systems = collection_tags

        # ── Resolve effective employee status (two OR-composed paths) ─
        is_authorized_m2m_agent = bool(is_delegated and agent_id)
        if is_authorized_m2m_agent and not agent_source_tags:
            # Defensive: reaching the M2M-exception branch without a source_tags
            # confinement means the agent config was empty/malformed AND the
            # fail-closed path didn't set the deny-all sentinel. Refuse rather
            # than open the private indices with no content filter at all.
            logger.error(
                "query.m2m_no_source_tags qid=%s agent_id=%s — refusing to grant "
                "M2M exception without a source_tags filter",
                qid, agent_id,
            )
            is_authorized_m2m_agent = False
        logger.info(
            "query.employee_resolution is_employee=%s is_authorized_m2m_agent=%s",
            is_employee, is_authorized_m2m_agent,
        )

        # 3. Hybrid RRF search with Gate 2 space pre-filter — single request.
        # Raw hits (post-Gate-2, pre-Gate-3, pre-rerank) are cached in Valkey,
        # keyed on every input that shapes the query body including
        # allowed_spaces. Gate 3 FGA BatchCheck below always runs fresh on
        # every request regardless of cache hit/miss, so a cache hit can
        # never leak access across users — it only skips the OpenSearch call.
        t1   = time.monotonic()

        cached = self.query_result_cache.get(
            query_text, self.prefetch_k, source_systems, allowed_spaces,
            agent_source_tags, is_employee, is_authorized_m2m_agent, use_kg_expansion,
        )
        if cached is not None:
            hits, expanded_query = cached
            retrieval_ms = int((time.monotonic() - t1) * 1000)
            logger.info(
                "os_search.cache_hit qid=%s hits=%d retrieval_ms=%d",
                qid, len(hits), retrieval_ms,
            )
        else:
            hits, expanded_query = self._os_search(query_text, embedding, self.prefetch_k,
                                   source_systems, allowed_spaces, agent_source_tags,
                                   use_kg_expansion=use_kg_expansion, is_authorized_m2m_agent=is_authorized_m2m_agent, is_employee=is_employee)
            self.query_result_cache.set(
                query_text, self.prefetch_k, source_systems, allowed_spaces,
                agent_source_tags, is_employee, is_authorized_m2m_agent, use_kg_expansion,
                hits, expanded_query,
            )
            retrieval_ms = int((time.monotonic() - t1) * 1000)
            logger.info(
                "os_search.done qid=%s hits=%d retrieval_ms=%d",
                qid, len(hits), retrieval_ms,
            )

        # 3. Gate 3 — FGA BatchCheck only for docs with explicit per-doc ACLs.
        #    Docs where has_explicit_acl=False are already fully covered by Gate 2
        #    space-level access and need no further FGA check, EXCEPT for RESTRICTED:
        #    per the architecture doc (§8.3) RESTRICTED docs always force a per-doc
        #    FGA re-verify regardless of cache. ~200ms FGA cost on the RESTRICTED
        #    slice only; the cache itself is not bypassed for INTERNAL/CONFIDENTIAL.
        before_fga = len(hits)
        if agent_id and is_authorized_m2m_agent:
            # Authorized M2M caller querying through an admin-configured agent.
            # Trust the agent's data_source_ids (already enforced by source_tags
            # terms filter) as the complete access decision — skip per-doc Gate 3.
            permitted_map:   dict[str, bool] = {}
            fga_ms           = 0
            # Variables referenced by QueryResponse downstream MUST be initialized
            # on both branches. Treat every hit as "already allowed" (passed Gate 2,
            # no Gate 3 needed) — keeps total_retrieved == len(hits) accurate and
            # total_permitted consistent with results.
            needs_gate3:     list[dict] = []
            already_allowed: list[dict] = list(hits)
            gate3_allowed:   list[dict] = []
            gate3_blocked    = 0
            logger.info(
                "query.fga_skipped qid=%s reason=m2m_agent_authorized agent_id=%s hits=%d",
                qid, agent_id, len(hits),
            )
        else:
            logger.info("fga.start qid=%s candidate_hits=%d", qid, before_fga)
            t2 = time.monotonic()

            def _needs_gate3(h: dict) -> bool:
                src = h["_source"]
                if src.get("has_explicit_acl", False):
                    return True
                return (src.get("classification") or "").upper() == "RESTRICTED"

            needs_gate3     = [h for h in hits if _needs_gate3(h)]
            already_allowed = [h for h in hits if not _needs_gate3(h)]

            if needs_gate3:
                gate3_fga_ids = [h["_source"].get("fga_object_id", "") for h in needs_gate3]
                try:
                    permitted_map = self._batch_check_fga(user_id, gate3_fga_ids) or {}
                except Exception as exc:
                    # OpenFGA outage / transport error / timeout. Fail CLOSED:
                    # every Gate 3 candidate is dropped rather than letting a
                    # stack trace surface as a 500 (and risk the caller retrying
                    # onto a cached-response leak). The user sees fewer results;
                    # they never see docs they shouldn't.
                    logger.error(
                        "fga.batch_check_failed qid=%s user_id=%s candidates=%d err=%s",
                        qid, user_id, len(needs_gate3), exc,
                    )
                    permitted_map = {}
                gate3_allowed = [h for h in needs_gate3
                                 if permitted_map.get(h["_source"].get("fga_object_id", ""), False)]
            else:
                permitted_map = {}
                gate3_allowed = []

            fga_ms = int((time.monotonic() - t2) * 1000)

            # Merge: space-allowed + gate3-allowed. All hits here are permitted.
            hits = already_allowed + gate3_allowed

        # 4. Build results
        results: list[QueryResult] = []
        rank = 0
        for hit in hits:
            src  = hit["_source"]
            fobj = src.get("fga_object_id", "")
            # already_allowed → not in permitted_map → default True (Gate 2 cleared them)
            allowed = permitted_map.get(fobj, True)

            expl      = hit.get("_explanation", {})
            bm25, ann = self._extract_scores(expl, hit.get("_score", 0.0))

            # Support both new nested-metadata schema and old flat schema
            meta = src.get("metadata") or {}
            rank += 1
            results.append(QueryResult(
                rank=rank,
                doc_id=hit["_id"],
                chunk_id=src.get("chunk_id"),
                title=meta.get("document_title") or src.get("title", ""),
                content_url=meta.get("source_url") or src.get("content_url", ""),
                chunk_text=src.get("chunk_text", ""),
                space_key=src.get("space_id") or src.get("space_key", ""),
                source_system=meta.get("source_system") or src.get("source_system", "confluence"),
                version_number=src.get("version_number", 0),
                author_email=meta.get("author_email") or src.get("author_email", ""),
                s3_key=meta.get("s3_key") or src.get("s3_key", ""),
                bm25_score=bm25,
                ann_score=ann,
                combined_score=hit.get("_score", 0.0),
                fga_object_id=fobj,
                doc_version=src.get("doc_version", 0),
                doc_version_indexed_at=src.get("doc_version_indexed_at", ""),
                source_modified_at=(
                    meta.get("source_modified_at") or meta.get("crawled_at") or ""
                ),
                fga_permitted=allowed,
                os_explanation=expl,
                section_heading=meta.get("section_heading") or src.get("section_heading", ""),
                parent_record_id=src.get("parent_id") or src.get("parent_record_id", ""),
            ))

        # All results are permitted (hits was filtered before building results).
        # Gate 3 blocked count = docs that had explicit ACLs but FGA denied them.
        gate3_blocked = len(needs_gate3) - len(gate3_allowed)

        # Collapse exact duplicates (same parent/url + identical text): stale
        # re-index versions, and the same chunk surfaced from two indices. Runs
        # before boosts so scoring/ordering operate on a deduped candidate set.
        results = self._collapse_duplicates(results)

        results = self._apply_recency_boost(results)
        results = self._apply_source_preference_boost(results, pref_order)

        # Optional Cohere rerank stage — reorders candidates by semantic relevance
        if enable_reranking and results:
            try:
                results = self._cohere_rerank(query_text, results, k)
            except Exception as e:
                logger.warning(
                    f"Cohere rerank failed, falling back to RRF order: {e}"
                )

        # Drop pure-BM25 hits that have no kNN signal.
        # ann_score=0 exactly means the doc was not in the kNN result set — only
        # explain=True populates ann_score, so skip when explain is off to avoid
        # silently dropping everything.
        _explain_active = os.environ.get("SEARCH_EXPLAIN", "true").lower() != "false"
        _min_knn = float(os.environ.get("MIN_KNN_SCORE", "0.01"))
        if _explain_active and _min_knn > 0:
            results = [r for r in results if r.ann_score >= _min_knn]

        permitted     = self._diversify_by_parent(results, k)
        for i, r in enumerate(permitted, 1):
            r.rank = i

        # Sibling fetch: for each result with a parent_record_id, pull media chunks
        # (images/video) from the same parent article, excluding already-ranked doc_ids.
        # Fanned out concurrently — each is its own blocking OpenSearch call, and run
        # sequentially they add up linearly with the number of distinct parents.
        # seen_sibling_keys dedups a shared asset across parents so the same media
        # chunk is never attached under more than one ranked result.
        ranked_ids = {r.doc_id for r in permitted}
        seen_parents: set[str] = set()
        parents_to_fetch: list[QueryResult] = []
        for r in permitted:
            if r.parent_record_id and r.parent_record_id not in seen_parents:
                seen_parents.add(r.parent_record_id)
                parents_to_fetch.append(r)

        if parents_to_fetch:
            fetch_workers = min(len(parents_to_fetch), _SIBLING_FETCH_MAX_WORKERS)
            with concurrent.futures.ThreadPoolExecutor(max_workers=fetch_workers) as pool:
                futures = {
                    r.parent_record_id: pool.submit(self._fetch_siblings, r.parent_record_id, ranked_ids)
                    for r in parents_to_fetch
                }
                # Assign in permitted (rank) order so cross-parent dedup is
                # deterministic: the earliest-ranked parent keeps a shared asset;
                # later parents drop it.
                seen_sibling_keys: set[str] = set()
                for r in parents_to_fetch:
                    siblings = futures[r.parent_record_id].result()
                    unique: list[dict] = []
                    for sib in siblings:
                        sib_key = sib.get("s3_key") or sib.get("doc_id") or sib.get("chunk_id")
                        if sib_key and sib_key in seen_sibling_keys:  # skip seen
                            continue
                        if sib_key:
                            seen_sibling_keys.add(sib_key)
                        unique.append(sib)
                    r.related_chunks = unique
        total_ms = int((time.monotonic() - t0) * 1000)
        logger.info(
            "query.done qid=%s total_retrieved=%d total_permitted=%d "
            "retrieval_ms=%d fga_ms=%d total_ms=%d",
            qid, before_fga, len(results), retrieval_ms, fga_ms, total_ms,
        )

        resp = QueryResponse(
            query_id=qid,
            query_text=query_text,
            user_id=user_id,
            agent_id=agent_id,
            total_retrieved=len(already_allowed) + len(needs_gate3),  # post-Gate2, pre-Gate3
            total_permitted=len(results),                              # passed all gates
            fga_filtered_count=gate3_blocked,                          # blocked by Gate 3 only
            retrieval_ms=retrieval_ms,
            fga_ms=fga_ms,
            total_ms=total_ms,
            results=permitted,
            expanded_query=expanded_query,
            prompt_user_email=prompt_user_email,
            prompt_name=prompt_name,
        )

        self._write_audit(resp, query_text, embedding)
        return resp

    # ── private ────────────────────────────────────────────────────

    @staticmethod
    def _dedup_key(r: QueryResult) -> tuple:
        """Identity of a result for exact-duplicate collapse.

        Two rows are "the same" when they share a document identity
        (parent_record_id → content_url → doc_id, first non-empty wins) AND
        identical chunk_text. This collapses stale re-index versions and the
        same chunk surfaced from two indices, while leaving genuinely different
        chunks of one document (distinct text) untouched.
        """
        return (r.parent_record_id or r.content_url or r.doc_id, r.chunk_text)

    def _collapse_duplicates(self, results: list[QueryResult]) -> list[QueryResult]:
        """Keep one representative per _dedup_key, preserving first-seen order.

        On collision the newest lineage version wins (higher doc_version), with
        combined_score as the tie-break — so a stale copy never shadows the
        current one even when the stale copy scored higher.
        """
        best: dict[tuple, QueryResult] = {}
        order: list[tuple] = []
        for r in results:
            key = self._dedup_key(r)
            cur = best.get(key)
            if cur is None:
                best[key] = r
                order.append(key)
            elif (r.doc_version, r.combined_score) > (cur.doc_version, cur.combined_score):
                best[key] = r
        return [best[key] for key in order]

    def _diversify_by_parent(self, results: list[QueryResult], k: int) -> list[QueryResult]:
        """Select top-k while preventing a single document from dominating.

        No-op when there are k or fewer candidates (nothing to trim — multiple
        chunks of one document are legitimately kept). Otherwise take at most one
        chunk per parent first (in incoming score order), then backfill remaining
        slots with the deferred chunks. This keeps the top-k source-diverse when
        alternatives exist, but still returns k rows when only one document matches.
        """
        if len(results) <= k:
            return results
        seen_parents: set[str] = set()
        selected: list[QueryResult] = []
        deferred: list[QueryResult] = []
        for r in results:
            pid = r.parent_record_id or r.content_url or r.doc_id
            if pid in seen_parents:
                deferred.append(r)
            else:
                seen_parents.add(pid)
                selected.append(r)
        selected.extend(deferred)
        return selected[:k]

    def _fetch_siblings(self, parent_record_id: str,
                        exclude_ids: set[str], max_siblings: int = 10) -> list[dict]:
        """
        Return up to max_siblings media docs (source_type: image or video_segment)
        that share the same parent_record_id but are not already in the ranked result set.
        """
        import warnings
        warnings.filterwarnings("ignore")
        try:
            index = _resolve_index()
            body = {
                "size": max_siblings * 5,  # each image has ~2 chunks; over-fetch then dedup
                "query": {
                    "bool": {
                        "must": [
                            {"term": {"parent_record_id": parent_record_id}},
                            {"terms": {"source_type": ["image", "video_segment"]}},
                        ],
                        "must_not": [{"ids": {"values": list(exclude_ids)}}],
                    }
                },
                "_source": ["doc_id", "chunk_id", "chunk_text", "source_type",
                            "content_url", "s3_key", "thumbnail_s3_key",
                            "title", "section_heading", "start_sec", "original_src",
                            "metadata"],
            }
            if self.local:
                import requests as req_lib
                hits = req_lib.post(
                    f"{self._os_base}/{index}/_search",
                    auth    = (os.environ["OPENSEARCH_USER"], os.environ["OPENSEARCH_PASS"]),
                    json    = body,
                    headers = {"Content-Type": "application/json"},
                    verify  = False,
                ).json().get("hits", {}).get("hits", [])
            else:
                hits = self.os.search(index=index, body=body)["hits"]["hits"]
            # Dedup by s3_key, preferring the chunk with the richest chunk_text.
            # chunk_index=0 is often just the alt-text placeholder ("[Image: ...]");
            # the vision model description lives in later chunks.
            best: dict[str, dict] = {}
            for h in hits:
                s = h["_source"]
                key = s.get("s3_key") or h["_id"]
                if key not in best:
                    best[key] = s
                else:
                    # Prefer whichever chunk has longer, non-placeholder text
                    existing_text = best[key].get("chunk_text", "")
                    new_text      = s.get("chunk_text", "")
                    is_placeholder = lambda t: t.startswith("[Image:") or t.startswith("[Video:")
                    if (not is_placeholder(new_text) and
                            (is_placeholder(existing_text) or len(new_text) > len(existing_text))):
                        # Keep metadata from original chunk (original_src, start_sec, etc.)
                        # but upgrade chunk_text to the richer description
                        merged = dict(best[key])
                        merged["chunk_text"] = new_text
                        best[key] = merged
            return list(best.values())[:max_siblings]
        except Exception:
            return []

    def _os_search(self, query_text: str, embedding: list[float], k: int,
                   source_systems: list[str] | None = None,
                   allowed_spaces: list[str] | None = None,
                   agent_source_tags: list[str] | None = None,
                   use_kg_expansion: bool = False,
                   is_authorized_m2m_agent: bool = False,
                   is_employee: bool = False) -> tuple[list[dict], str]:
        """
        Single hybrid request using OpenSearch 3.x native RRF pipeline.
        Replaces the previous two-request parallel pattern (BM25 + kNN → Python merge).

        Gate 2 space filter is applied inside each sub-query via bool.filter.
        agent_source_tags, when provided, adds a source_tags terms filter so only
        docs belonging to the agent's allowed sources are scored.
        explain=True enables per-sub-query score parsing for the Streamlit UI and audit.
        Disable explain for high-throughput workloads: SEARCH_EXPLAIN=false env var.
        """
        import warnings
        warnings.filterwarnings("ignore")

        index   = _resolve_index(source_systems)
        explain = os.environ.get("SEARCH_EXPLAIN", "true").lower() != "false"

        # Expand query with KG relations (optional, conditional on use_kg_expansion flag)
        expanded_query = query_text  # default: no expansion
        if use_kg_expansion:
            endpoint = source_systems[0] if source_systems and len(source_systems) == 1 else None
            expanded_query = self.kg_manager.expand_query(query_text, endpoint=endpoint)

        # Build combined filter: Gate 2 space filter + agent source_tags filter
        all_filters: list[dict] = []
        space_flt = _space_filter(allowed_spaces or [], is_employee=is_employee, is_authorized_m2m_agent=is_authorized_m2m_agent)
        if space_flt:
            all_filters.append(space_flt)
        if agent_source_tags:
            all_filters.append({"terms": {"source_tags": agent_source_tags}})
        # Exclude media docs from the main ranked results — images/video surface only
        # as siblings via _fetch_siblings, never as top-k text results.
        all_filters.append({"bool": {"must_not": [
            {"terms": {"source_type": ["image", "video_segment", "audio"]}}
        ]}})

        if len(all_filters) == 0:
            combined_filter: dict | None = None
        elif len(all_filters) == 1:
            combined_filter = all_filters[0]
        else:
            combined_filter = {"bool": {"filter": all_filters}}

        body = {
            "size":    k,
            "explain": explain,
            "query": {
                "hybrid": {
                    "queries": [
                        _apply_filter({"match": {"chunk_text": {"query": expanded_query}}}, combined_filter),
                        _apply_knn_filter(embedding, k, combined_filter),
                    ]
                }
            }
        }

        logger.info(
            "[OS-QUERY] combined_filter=%s",
            json.dumps(combined_filter, indent=2),
        )

        logger.info(
            "[OS-QUERY] target_index=%s kg_expanded=%s space_count=%d source_system=%s agent_source_tag_count=%d",
            index,
            "true" if use_kg_expansion else "false",
            len(allowed_spaces or []),
            source_systems,
            len(agent_source_tags or []),
        )

        if self.local:
            import requests as req_lib
            resp = req_lib.post(
                f"{self._os_base}/{index}/_search"
                f"?search_pipeline={_PIPELINE}&ignore_unavailable=true",
                auth    = (os.environ["OPENSEARCH_USER"], os.environ["OPENSEARCH_PASS"]),
                json    = body,
                headers = {"Content-Type": "application/json"},
                verify  = False,
            ).json()
            return resp.get("hits", {}).get("hits", []), expanded_query
        else:
            return self.os.search(
                index  = index,
                body   = body,
                params = {"search_pipeline": _PIPELINE, "ignore_unavailable": "true"},
            )["hits"]["hits"], expanded_query

    def _apply_recency_boost(self, results: list[QueryResult]) -> list[QueryResult]:
        """Pre-rerank recency nudge using exponential decay on source_modified_at.

        Multiplies combined_score by (1 + weight * exp(-age_days / half_life)).
        Applied before Cohere rerank so the reranker works on recency-boosted candidates.
        Per-source overrides via RECENCY_WEIGHT_<SOURCE> / RECENCY_HALF_LIFE_DAYS_<SOURCE>.
        Set RECENCY_WEIGHT=0.0 to disable globally.
        """
        import math
        from datetime import datetime, timezone

        if not results:
            return results
        now = datetime.now(timezone.utc)
        for r in results:
            weight, half_life = self._recency_overrides.get(
                r.source_system, (self.recency_weight, self.recency_half_life)
            )
            if not weight or not r.source_modified_at:
                continue
            try:
                ts = datetime.fromisoformat(r.source_modified_at)
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                age_days = max((now - ts).days, 0)
                decay = math.exp(-age_days / half_life)
                r.combined_score *= (1.0 + weight * decay)
            except (ValueError, TypeError):
                pass
        return sorted(results, key=lambda r: r.combined_score, reverse=True)

    def _apply_source_preference_boost(
        self, results: list[QueryResult], pref_order: list[str] | None
    ) -> list[QueryResult]:
        """Nudge results from more-preferred sources higher when the caller supplied
        an ordered source list.

        For an ordered preference list of N sources, a result whose source_system is
        at preference index i is multiplied by (1 + _SOURCE_PREF_STEP * (N-1-i)):
        the first source gets the largest boost, the last gets none, then re-sorted.

        No-op when:
          - no source order was given (full knowledge base, no preference to express),
          - only one source was selected (filtering already scoped it; nothing to
            prefer over), or
          - _SOURCE_PREF_STEP <= 0 (disabled).

        Results whose source_system isn't in the list are left unboosted (×1.0) — this
        is best-effort: if a doc's source_system value doesn't match the requested key,
        it simply keeps its RRF/recency score rather than being dropped.
        """
        if not pref_order or len(pref_order) < 2 or _SOURCE_PREF_STEP <= 0:
            return results
        n = len(pref_order)
        rank_of = {s: i for i, s in enumerate(pref_order)}
        for r in results:
            i = rank_of.get(r.source_system)
            if i is not None:
                r.combined_score *= (1.0 + _SOURCE_PREF_STEP * (n - 1 - i))
        return sorted(results, key=lambda r: r.combined_score, reverse=True)

    def _cohere_rerank(self, query_text: str, candidates: list[QueryResult],
                       k: int) -> list[QueryResult]:
        """
        Two-stage reranking: Cohere Rerank v3.5 (Bedrock) on post-RRF candidates.
        Reassigns combined_score with Cohere relevance_score, returns top k in new order.
        Falls back silently to original RRF order if Bedrock call fails.
        """
        if not candidates:
            return candidates

        client = boto3.client(
            "bedrock-runtime",
            region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"),
        )
        documents = [
            f"{r.title}\n\n{r.chunk_text}" if r.title else r.chunk_text
            for r in candidates
        ]
        resp = client.invoke_model(
            modelId=os.environ.get("BEDROCK_RERANK_MODEL", "cohere.rerank-v3-5:0"),
            body=json.dumps({
                "api_version": 2,
                "query":     query_text,
                "documents": documents,
                "top_n":     min(k, len(candidates)),
            }),
            contentType="application/json",
            accept="application/json",
        )
        rerank_results = json.loads(resp["body"].read())["results"]
        # rerank_results: [{"index": int, "relevance_score": float}, ...]

        reranked: list[QueryResult] = []
        for rr in rerank_results:
            candidate = candidates[rr["index"]]
            candidate.combined_score = rr["relevance_score"]
            reranked.append(candidate)
        return reranked

    def _batch_check_fga(self, user_id: str, fga_object_ids: list[str]) -> dict[str, bool]:
        """Gate 3: per-document FGA check for docs with has_explicit_acl=True.
        Results are cached in the in-process _FGA_CACHE dict (300s TTL)."""
        unique_ids = list({o for o in fga_object_ids if o})
        if not unique_ids:
            return {}

        result: dict[str, bool] = {}
        uncached: list[str]     = []

        for obj in unique_ids:
            cached = _fga_cache_get(user_id, obj)
            if cached is not None:
                result[obj] = cached
            else:
                uncached.append(obj)

        if uncached:
            try:
                fresh = asyncio.run(self._async_batch_check(user_id, uncached))
            except RuntimeError:
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    future = pool.submit(asyncio.run, self._async_batch_check(user_id, uncached))
                    fresh  = future.result()
            _fga_cache_set(user_id, fresh)
            result.update(fresh)

        return result

    async def _async_batch_check(self, user_id: str, ids: list[str]) -> dict[str, bool]:
        """
        Run individual FGA checks in parallel via asyncio.gather.
        More reliable than batch_check which hits stricter rate limits on the free tier.
        """
        async with OpenFgaClient(_fga_config()) as client:
            async def _single(obj: str) -> tuple[str, bool]:
                try:
                    resp = await client.check(ClientCheckRequest(
                        user=f"user:{user_id}",
                        relation="can_read",
                        object=obj,
                    ))
                    return obj, resp.allowed
                except Exception:
                    return obj, False

            pairs = await asyncio.gather(*[_single(obj) for obj in ids])
            return dict(pairs)

    def _extract_scores(self, explanation: dict, combined: float) -> tuple[float, float]:
        """
        Pull BM25 and ANN scores from OpenSearch _explanation.
        Works for both the old two-query format and the new hybrid/RRF explain format.

        The native RRF explain nests scores under multiple levels of "details".
        We walk the tree recursively — the first leaf whose description signals
        BM25 or kNN takes the score.
        """
        bm25 = ann = 0.0
        if not explanation:
            return bm25, ann

        def _walk(node: dict, depth: int = 0) -> None:
            nonlocal bm25, ann
            if depth > 10:           # guard against unexpectedly deep trees
                return
            desc  = node.get("description", "").lower()
            value = node.get("value", 0.0)

            # kNN / ANN signals — deliberately excludes "vector" and "ann": both appear
            # in BM25 term descriptions (e.g. "weight(chunk_text:vector in ...)") and
            # would cause BM25 sub-scores to be misclassified as kNN scores.
            if any(kw in desc for kw in ("knn", "cosine", "faiss", "hnsw", "innerproduct", "approximate-nn")):
                if ann == 0.0:       # take the first match
                    ann = value
            # BM25 / keyword signals
            elif any(kw in desc for kw in ("bm25", "match", "tf-idf", "tf ", "idf", "term frequency")):
                if bm25 == 0.0:
                    bm25 = value
            # Hybrid sub-query: "sub_score for result_set_id:N" — first=BM25, second=kNN
            elif "sub_score" in desc or "result_set_id" in desc:
                # result_set_id:0 → BM25 (first query in hybrid.queries list)
                # result_set_id:1 → kNN  (second query)
                if "id:0" in desc and bm25 == 0.0:
                    bm25 = value
                elif "id:1" in desc and ann == 0.0:
                    ann = value

            for child in node.get("details", []):
                _walk(child, depth + 1)

        try:
            _walk(explanation)
        except Exception:
            pass

        return bm25, ann

    def _write_audit(self, resp: QueryResponse, query_text: str, embedding: list[float]) -> None:
        try:
            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO rag_queries
                            (id, user_id, agent_id, query_text, retrieval_strategy,
                             k, chunks_before_fga, chunks_after_fga,
                             retrieval_latency_ms, fga_check_latency_ms, total_latency_ms)
                        VALUES (%s,%s,%s,%s,'hybrid_rrf',%s,%s,%s,%s,%s,%s)
                    """, (resp.query_id, resp.user_id, resp.agent_id, query_text,
                          resp.total_permitted, resp.total_retrieved, resp.total_permitted,
                          resp.retrieval_ms, resp.fga_ms, resp.total_ms))

                    rows = [(
                        str(uuid.uuid4()), resp.query_id, resp.agent_id,
                        r.doc_id, r.fga_object_id, r.source_system,
                        r.title, r.content_url, r.space_key,
                        r.version_number, r.chunk_text, r.s3_key,
                        r.bm25_score, r.ann_score, r.combined_score,
                        r.rank, json.dumps(r.os_explanation), r.fga_permitted,
                        r.doc_version,
                        r.doc_version_indexed_at or None,
                        resp.prompt_user_email,
                        resp.prompt_name,
                    ) for r in resp.results]

                    if rows:
                        psycopg2.extras.execute_values(cur, """
                            INSERT INTO rag_query_sources
                                (id, query_id, agent_id, opensearch_doc_id, fga_object_id,
                                 source_system, title, content_url, space_key,
                                 version_number, chunk_text, s3_key,
                                 bm25_score, ann_score, combined_score,
                                 rank, os_explanation, fga_permitted,
                                 doc_version, doc_version_indexed_at,
                                 prompt_user_email, prompt_name)
                            VALUES %s
                        """, rows)
        except Exception as e:
            logger.warning(f"Audit write failed: {e}")
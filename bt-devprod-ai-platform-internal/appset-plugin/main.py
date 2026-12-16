"""
ArgoCD ApplicationSet Plugin — multi-product ci.yaml service discovery.

Reads ci.yaml from a product's repo via the GitHub API and returns one parameter
set per service-type service. The ApplicationSet controller calls this endpoint
on each reconcile cycle; responses are cached for CACHE_TTL_SECONDS to avoid
hammering the GitHub API.

Operating modes
---------------
The plugin supports two modes for the additive multi-product migration:

  Legacy mode (input.parameters.product is absent) — preserves single-tenant
  behavior:
    - REPO env var (default atko-bt/ai-agents-external) is the source of ci.yaml
    - ECR path defaults to "ai-agents/<name>"
    - ArgoCD app name defaults to "ai-agents-<name>"
    - Namespace defaults to "ai-agents"
    - Subdomain fallback uses the _SUBDOMAINS dict (api → ai-agents,
      mcp-server → rag-mcp)
  Used by the legacy ai-agents-services AppSet for the duration of the
  cs-external migration; removed in Phase 5 cleanup once the legacy AppSet is
  decommissioned.

  Product mode (input.parameters.product = "<slug>") — single-product behavior
  driven by the products.yaml registry in the platform repo:
    - product registry entry's repo: field is the source of ci.yaml
    - ECR path defaults to "<slug>/<name>"
    - ArgoCD app name defaults to "<slug>-<name>"
    - Namespace = ci.yaml top-level namespace ?? products.yaml entry's
      namespace ?? slug
    - Subdomain fallback uses ci.yaml's per-service subdomain ??
      products.yaml entry's publicSubdomain[0] ?? service name
  Returns per-service rows with per-env-suffixed fields (envBlockDev,
  computeMinReplicasDev, etc.) for AppSets that handle all envs in one
  template. External's per-product AppSets use this mode.

  Products mode (input.parameters.env = "<env>") — new in
  bt-devprod-ai-platform-internal: enumerate ALL products from products.yaml
  for one specific env. Eliminates per-product AppSet list-element
  hardcoding — AppSets become a single plugin generator with env: <env>.
    - Iterates registry: each product's `repo` field is the ci.yaml source
    - Each product's `primaryBranch` field is the default git ref (override
      per call via input.parameters.ciRef)
    - Returns ONE row per (product × service) tuple with product/service
      config (slug, ecr, helmChart, port, namespace, envBlock, compute*,
      etc.) for the requested env, no Dev/Uat/Prod suffix
    - Skips services with type=job (only build-and-deploy services are
      returned)
    - Does NOT return env-level platform infrastructure (workload account
      ID, cluster URL, env domain, VPC CIDR, image-tag pattern) — those are
      platform constants shared across products and inlined in the per-env
      AppSet templates, not returned per-row
  Used by internal's products-services AppSets (one per env) under
  k8s/overlays/tooling/manages-{dev,uat,prod}/services-appset.yaml.

Authentication uses a GitHub App (App ID + RSA private key) to obtain a
short-lived installation access token. The token is cached and automatically
refreshed when fewer than 5 minutes remain before expiry.

Parameters returned per service (all strings, as required by the plugin protocol):
  name                  Service identifier (e.g. "api")
  path                  Source directory (e.g. "api")
  ecr                   ECR repository path (e.g. "ai-agents/api" or "cs-external/api")
  argoApp               ArgoCD Application name (e.g. "ai-agents-api" or "cs-external-api")
  bootstrapImageTag     Initial image.tag helm parameter for brand-new Applications
                        (versions.yaml override, else newest ECR tag matching Image
                        Updater allowTags; Image Updater overrides after first sync)
  imageAllowTags        Argo CD Image Updater `allow-tags` regex for this row, rendered
                        into the Application's
                        `argocd-image-updater.argoproj.io/<alias>.allow-tags` annotation
                        by manages-{env}/{services,migrations}-appset.yaml. Replaces the
                        hand-maintained `allowTags:` in manages-{env}/image-updater-cr.yaml
                        so products.yaml stays the single source of truth for release-tag
                        prefixes. See _image_updater_allow_tags.
  namespace             K8s namespace (e.g. "ai-agents" or "cs-external")
  helmChart             Helm chart name (e.g. "ai-agent" or "mcp-server")
  port                  Container port (e.g. "8001")
  hasIngress            "true" if the service has a public ingress (ingress: true in ci.yaml).
  subdomain             Hostname prefix for the public ingress. Resolution order:
                          1. ci.yaml service-level `subdomain` field (preferred)
                          2. Legacy mode: _SUBDOMAINS dict; Product mode:
                             products.yaml publicSubdomain[0]
                          3. Fallback to the service name
                        Empty string when hasIngress is "false".
  hasLanggraph          "true" if service has "langgraph" in connections.
  hasPeerAuthentication "true" if service has "langgraph" in connections (implies Istio mesh).
  envBlock{Dev,Uat,Prod} YAML mapping fragment (no indentation) with env vars for that
                        environment. Merges ci.yaml env (static) and envOverrides.<env>
                        (per-env). If ssmAppPrefix is set, SSM_PREFIX is injected automatically
                        as /<ssmAppPrefix>/<Env>/<PascalName> (e.g. /CSExternal/Dev/Api)
                        unless envOverrides already provides SSM_PREFIX explicitly.
                        Empty string if no env vars for that env.
  computeMinReplicas{Dev,Uat,Prod}
                        HPA minReplicas per environment. Base value from compute.minReplicas;
                        env-specific value from compute.overrides.<env>.minReplicas.
                        Defaults to "1". AppSet templates use the env-specific value.
  computeMaxReplicas{Dev,Uat,Prod}
                        HPA maxReplicas per environment. Base from compute.maxReplicas.
                        Defaults to "10".
  computeInstanceFamily{Dev,Uat,Prod}
                        karpenter.k8s.aws/instance-family nodeSelector per environment.
                        Base from compute.instance. Empty string = no override (use nodepool
                        defaults). AppSet adds to nodeSelector only when non-empty.
  rolloutSteps{Dev,Uat,Prod}
                        YAML list fragment of Argo Rollouts canary steps for each environment.
                        Resolved from ci.yaml rollout.overrides.<env>.steps, then
                        rollout.steps, then the platform default for that environment.
                        AppSet templates inject this directly via nindent.
  resourceProfile{Dev,Uat,Prod}
                        Platform resource tier per environment. Inferred automatically
                        (no ci.yaml entry needed): heavy if langgraph connection present,
                        lightweight if helmChart=generic-service, otherwise standard.
                        Floored to standard when maxReplicas >= 10 for that env, since
                        high-scale services warrant full resource allocation regardless
                        of their base profile.
                        Override by setting resourceProfile explicitly in ci.yaml.
  sandboxIngressNamespacePrefix
                        Namespace prefix for Istio AuthZ sandbox callers on the
                        LangGraph agent (dev only). Set when products.yaml
                        acceptsSandboxIngress is true and the service has a
                        langgraph connection. Default: {slug}-pr-. Empty otherwise.
                        Consumed by services-appset as allowedNamespacePrefixes.
  isQueueWorker         "true" only on the synthesized <service>-queue rows (DPE-629);
                        "false" everywhere else. Set when a langgraph service declares
                        compute.minQueueReplicas > 0 for this env, which makes the plugin
                        emit a SECOND row for the same ci.yaml service entry: same image,
                        same ECR repo, same Secrets Manager path, same DB/Redis/AppConfig
                        wiring, its own replica range, and `serverCommand` set to the
                        LangGraph queue entrypoint. The parent row gets N_JOBS_PER_WORKER
                        forced to "0" for that env so it stops claiming runs. Anything
                        keyed on the queue tier MUST branch on this flag, never on a
                        service name.
  serviceAccountName    Explicit ServiceAccount for the pod. Empty for normal services
                        (chart falls back to its own <name>-sa). Set to the PARENT
                        service's SA on queue rows, because EKS Pod Identity associations
                        are bound per-SA-name and provisioned by SRE outside this repo.

Required environment variables:
  GITHUB_APP_ID               GitHub App's numeric ID.
  GITHUB_APP_INSTALLATION_ID  Installation ID for the atko-bt org.
  GITHUB_APP_PRIVATE_KEY      PEM-encoded RSA private key for the GitHub App.
  PLUGIN_TOKEN                Bearer token the ApplicationSet controller sends for auth.

Optional environment variables:
  REPO                  Legacy-mode GitHub repo (default: atko-bt/ai-agents-external).
                        Only used when input.parameters.product is absent.
  FILE_PATH             Path to ci.yaml in repo (default: cicd/ci.yaml)
  PRIMARY_BRANCH        Branch to check first (default: main)
  CACHE_TTL_SECONDS     Response cache TTL in seconds (default: 60)
  GITHUB_HTTP_RETRIES   Retries for transient GitHub 5xx/transport errors
                        when fetching repo files (default: 3).
  GITHUB_HTTP_RETRY_BACKOFF_SECONDS  Base backoff between retries; doubles
                        each attempt (default: 0.5).
  PLATFORM_REPO         Repo containing products.yaml registry
                        (default: atko-bt/bt-devprod-ai-platform-internal).
  PRODUCTS_YAML_PATH    Path to products.yaml within PLATFORM_REPO
                        (default: products.yaml).
  PLATFORM_BRANCH       Branch of PLATFORM_REPO to read products.yaml from
                        (default: main).
  PLATFORM_FALLBACK_BRANCH  If products.yaml is not found on PLATFORM_BRANCH,
                        retry on this branch. Used during the cs-external
                        migration window when products.yaml lives on the
                        in-flight feature branch and hasn't merged to main
                        yet. After merge, the fallback silently no-ops.
                        (default: feature/okta-one-bootstrap;
                        set to "" to disable fallback).
  PRODUCTS_CACHE_TTL_SECONDS  Registry cache TTL in seconds (default: 300).
"""

import asyncio
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone

import httpx
import jwt
import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from github_token_scope import installation_token_body

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

GITHUB_APP_ID: str = os.environ["GITHUB_APP_ID"]
GITHUB_APP_INSTALLATION_ID: str = os.environ["GITHUB_APP_INSTALLATION_ID"]
# Secrets Manager may store the PEM with literal \n; normalize to actual newlines.
GITHUB_APP_PRIVATE_KEY: str = os.environ["GITHUB_APP_PRIVATE_KEY"].replace("\\n", "\n")
PLUGIN_TOKEN: str = os.environ["PLUGIN_TOKEN"]
REPO: str = os.environ.get("REPO", "atko-bt/ai-agents-external")
FILE_PATH: str = os.environ.get("FILE_PATH", "cicd/ci.yaml")
PRIMARY_BRANCH: str = os.environ.get("PRIMARY_BRANCH", "main")
CACHE_TTL: int = int(os.environ.get("CACHE_TTL_SECONDS", "60"))
GITHUB_HTTP_RETRIES: int = int(os.environ.get("GITHUB_HTTP_RETRIES", "3"))
GITHUB_HTTP_RETRY_BACKOFF: float = float(
    os.environ.get("GITHUB_HTTP_RETRY_BACKOFF_SECONDS", "0.5")
)
# GitHub status codes that are usually transient (retry + prefer stale cache).
_GITHUB_RETRYABLE_STATUS = frozenset({502, 503, 504})

# Per-product ciRef state: filesystem-backed map populated by the deploy
# pipeline's `update-ci-ref` step via a ConfigMap mounted as a volume.
# Each (env, slug) pair the pipeline has pinned has a file at
# `<CI_REFS_DIR>/<env>_<slug>` whose contents are the deployed git ref
# (e.g. `v1.0.2-rc01`). Underscore separator (not colon) because K8s
# ConfigMap data keys are validated against [-._a-zA-Z0-9]+ — colons are
# rejected. Slugs are kebab-case and envs are dev/uat/prod, so `_` is
# unambiguous as the separator.
#
# When a file is absent, the plugin falls back to the product's
# `primaryBranch` from products.yaml — which keeps dev (and any product
# that has never been deployed via the pipeline) reading from `main`.
# See k8s/base/appset-plugin/products-ci-refs.yaml + deployment.yaml
# volumeMount.
CI_REFS_DIR: str = os.environ.get("CI_REFS_DIR", "/etc/ci-refs")

# Product registry (Hardening 0/2 of SERVICE-PREFIX-RENAME-PLAN.md).
PLATFORM_REPO: str = os.environ.get("PLATFORM_REPO", "atko-bt/bt-devprod-ai-platform-internal")
PRODUCTS_YAML_PATH: str = os.environ.get("PRODUCTS_YAML_PATH", "products.yaml")
VERSIONS_YAML_PATH: str = os.environ.get("VERSIONS_YAML_PATH", "versions.yaml")
PLATFORM_BRANCH: str = os.environ.get("PLATFORM_BRANCH", "main")
# Migration fallback: when products.yaml hasn't merged to main yet, fall back
# to reading it from the in-flight feature branch. After merge, the fallback
# silently no-ops (main returns 200 first). Cleanup task: drop this env var
# default once Phase 5 retires the feature branch.
PLATFORM_FALLBACK_BRANCH: str = os.environ.get(
    "PLATFORM_FALLBACK_BRANCH", "feature/okta-one-bootstrap"
)
PRODUCTS_CACHE_TTL: int = int(os.environ.get("PRODUCTS_CACHE_TTL_SECONDS", "300"))

# NOTE: GitHub rejects `owner/name` in `repositories` with 422 — bare names
# only. Owner prefixes are stripped below. A non-empty value that does not
# parse raises; it must not fall open to an unscoped mint.
GITHUB_TOKEN_REPOS: str = os.environ.get("GITHUB_TOKEN_REPOS", "")
GITHUB_TOKEN_PERMISSIONS: str = os.environ.get(
    "GITHUB_TOKEN_PERMISSIONS", '{"contents":"read"}'
)


def _installation_token_body() -> dict:
    """Build the POST body from GITHUB_TOKEN_REPOS and GITHUB_TOKEN_PERMISSIONS."""
    return installation_token_body(GITHUB_TOKEN_REPOS, GITHUB_TOKEN_PERMISSIONS)

# ECR bootstrap fallback — when versions.yaml has no pin, query the workload
# account ECR repo for the newest tag matching Image Updater's allowTags regex.
ECR_BOOTSTRAP_ENABLED: bool = os.environ.get(
    "ECR_BOOTSTRAP_ENABLED", "true"
).lower() in ("1", "true", "yes")
AWS_REGION: str = os.environ.get("AWS_REGION", "us-west-2")
WORKLOAD_NONPROD_ACCOUNT_ID: str = os.environ.get(
    "WORKLOAD_NONPROD_ACCOUNT_ID", "814562774165"
)
WORKLOAD_PROD_ACCOUNT_ID: str = os.environ.get(
    "WORKLOAD_PROD_ACCOUNT_ID", "334360387253"
)
ECR_BOOTSTRAP_CACHE_TTL: int = int(
    os.environ.get("ECR_BOOTSTRAP_CACHE_TTL_SECONDS", "300")
)

# Default Argo Rollouts canary steps per environment.
# Override per service in ci.yaml via rollout.steps or rollout.overrides.<env>.steps.
# Queue-consumer entrypoint shipped inside the `langchain/langgraph-api` base
# image (verified present in langchain/langgraph-api:0.9.0-py3.12-wolfi, the tag
# okta-one's agent builds on). The queue tier runs THIS instead of the API
# server: it claims runs from the shared Redis queue and executes them. It also
# binds its own small app serving /ok and /metrics on the service port, so the
# chart's existing probe wiring keeps working unchanged.
#
# A service whose image is NOT built on langgraph-api needs the equivalent
# queue-consumer entrypoint for its own base image here before it can opt in.
_QUEUE_ENTRYPOINT = "/storage/queue_entrypoint.sh"

# OCI chart version per local chart, used as the Application's targetRevision.
#
# This exists because the services AppSets template ONE `chart:` field over
# every chart a service might use (`ai-agent`, `next-app`, ...) and previously
# paired it with a single hardcoded `targetRevision: "1.0.0"`. That only worked
# while every chart happened to sit at 1.0.0 — bumping one chart would have made
# ArgoCD request a nonexistent tag for all the others. mcp-server is already at
# 1.0.3, so the charts were never really in lockstep.
#
# MUST match the `version:` in each chart's Chart.yaml, which stays the
# authoritative source (see helm-versions.yaml's localOciCharts note). A
# mismatch fails loudly at sync — ArgoCD cannot pull a tag that was never
# published — rather than silently deploying the wrong chart.
#
# Every chart under k8s/charts/ that a service Application can be built on is
# listed, even the ones no services-appset row uses today (mcp-server and
# cronjob are currently pinned in standalone Applications; migration-job flows
# through the migrations AppSet, which hardcodes its own revision). Listing
# them anyway keeps _DEFAULT_CHART_VERSION from silently mis-pinning the first
# service that IS routed here on one of them — cronjob at 1.0.5 would
# otherwise resolve to 1.0.0 and pull a four-versions-stale chart.
# appconfig-agent is deliberately absent: it is a library chart, vendored into
# its consumers at package time, never an Application's targetRevision.
_CHART_VERSIONS: dict[str, str] = {
    "ai-agent": "1.0.5",   # 1.0.5: refresher CPU limit stays 200m; 1.0.4: pgbouncer CPU limit 500m; 1.0.3: PREFETCH_LIST; 1.0.2: AppConfig agent tag 2.x; 1.0.1: serviceAccountName (DPE-629)
    "next-app": "1.0.2",   # 1.0.2: PREFETCH_LIST; 1.0.1: AppConfig agent tag 2.x
    "migration-job": "1.0.0",
    "worker": "1.0.0",
    "mcp-server": "1.0.3",
    "cronjob": "1.0.5",
}
# Fallback for a chart added to k8s/charts/ without being registered above.
# Reaching this is a bug in the sense that the entry should have been added,
# but 1.0.0 is the right guess: a brand-new chart starts there.
_DEFAULT_CHART_VERSION = "1.0.0"

_DEFAULT_ROLLOUT_STEPS: dict[str, list] = {
    "dev":  [{"setWeight": 100}],
    "uat":  [{"setWeight": 100}],
    "prod": [{"setWeight": 100}],
}


def _rollout_steps_yaml(svc: dict, env: str) -> str:
    """Return a YAML list fragment of rollout steps for the given env.

    Resolution order (highest → lowest precedence):
      1. rollout.overrides.<env>.steps  — per-service, per-env override
      2. rollout.steps                  — per-service base steps (all envs)
      3. _DEFAULT_ROLLOUT_STEPS[env]    — platform default for this env
    """
    rollout = svc.get("rollout", {})
    steps = (
        rollout.get("overrides", {}).get(env, {}).get("steps")
        or rollout.get("steps")
        or _DEFAULT_ROLLOUT_STEPS[env]
    )
    return yaml.dump(steps, default_flow_style=False).rstrip("\n")


# Subdomain prefix for legacy-mode services (name → hostname prefix).
# Used as fallback when ci.yaml doesn't specify subdomain AND no product entry
# carries publicSubdomain. Removed in Phase 5 cleanup once the legacy AppSet
# decommissions; product mode falls back to publicSubdomain[0] from products.yaml.
_SUBDOMAINS: dict[str, str] = {
    "api":        "ai-agents",
    "mcp-server": "rag-mcp",
}


# Installation token cache: refresh when fewer than 5 minutes remain before expiry.
_token_cache: dict = {"token": None, "expires_at": 0.0}

# Parameter cache keyed by (product or "legacy", git ref): avoid re-fetching
# ci.yaml on every reconcile. Each ref (main, v1.0.0-rc01, v1.0.0, ...) gets
# its own cache entry so dev/UAT/prod never share a cached response.
_params_cache: dict[str, dict] = {}  # cache_key -> {"params": list, "expires_at": datetime}

# Products registry cache: products.yaml is small and rarely changes; cache
# longer than ci.yaml results. Keyed by slug.
_products_cache: dict = {"products": None, "expires_at": 0.0}

# versions.yaml image-tag pins for ApplicationSet bootstrap (see
# _resolve_bootstrap_image_tag).
_versions_cache: dict = {"pins": None, "expires_at": 0.0}
_VERSIONS_DICT_KEYS = frozenset({"applications", "ecr", "ci"})
_SHA_TAG_RE = re.compile(r"^[0-9a-f]{40}$")
_SHA_DEV_TAG_RE = re.compile(r"^[0-9a-f]{40}-dev$")
# Regex-safe charset for a release-tag prefix (products.yaml `tagPrefix` /
# `componentTags[].prefix`). Mirrors the Helm-render guard in
# agents-platform-sensor/templates/_helpers.tpl::componentScopeId — prefixes are
# interpolated UNESCAPED into generated regexes (the Sensor's `body.ref` match
# and Image Updater's allow-tags), so a metacharacter would silently widen tag
# matching rather than fail.
_TAG_PREFIX_SAFE_RE = re.compile(r"^[A-Za-z0-9_-]+$")

# ECR bootstrap tag cache:
# (account_id, repository, helm_chart, env, tag_prefix) -> (tag, expires_at)
_ecr_bootstrap_cache: dict[tuple[str, str, str, str, str], tuple[str, float]] = {}

app = FastAPI(title="appset-plugin", docs_url=None, redoc_url=None)


async def _get_installation_token() -> str:
    """Return a cached GitHub App installation access token, refreshing near expiry."""
    now = time.time()
    if _token_cache["token"] and _token_cache["expires_at"] - now > 300:
        return _token_cache["token"]

    # Build a short-lived JWT to authenticate as the GitHub App.
    app_jwt = jwt.encode(
        {
            "iat": int(now) - 60,   # allow up to 60s of clock skew
            "exp": int(now) + 600,  # 10 minutes (GitHub max)
            "iss": GITHUB_APP_ID,
        },
        GITHUB_APP_PRIVATE_KEY,
        algorithm="RS256",
    )

    token_body = _installation_token_body()
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"https://api.github.com/app/installations/{GITHUB_APP_INSTALLATION_ID}/access_tokens",
            headers={
                "Authorization": f"Bearer {app_jwt}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            json=token_body or None,
        )
        if resp.status_code == 422:
            # Deterministic scoping error: a requested permission or repo is not
            # covered by the installation's grant. Surface the requested body so
            # the fix is obvious; retrying cannot help.
            log.error(
                "GitHub rejected the scoped token request (422): %s | requested=%s",
                resp.text[:300], json.dumps(token_body),
            )
        resp.raise_for_status()
        data = resp.json()

    _token_cache["token"] = data["token"]
    # GitHub returns expires_at as ISO 8601 UTC (e.g. "2025-01-01T12:00:00Z").
    expires_at = datetime.fromisoformat(data["expires_at"].replace("Z", "+00:00"))
    _token_cache["expires_at"] = expires_at.timestamp()
    log.info("Refreshed GitHub App installation token (expires %s)", data["expires_at"])
    return _token_cache["token"]


async def _async_sleep_backoff(attempt: int) -> None:
    """Sleep attempt * GITHUB_HTTP_RETRY_BACKOFF seconds (attempt is 1-based)."""
    await asyncio.sleep(GITHUB_HTTP_RETRY_BACKOFF * attempt)


async def _fetch_repo_file(token: str, repo: str, path: str, ref: str) -> str | None:
    """Fetch raw file content from a GitHub repo. Returns None on 404.

    Retries on transient GitHub 502/503/504 and transport errors so a brief
    GitHub outage does not mark ApplicationSets (and parent app-of-apps) Degraded.
    """
    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github.raw+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    attempts = max(1, GITHUB_HTTP_RETRIES)
    last_exc: Exception | None = None
    async with httpx.AsyncClient(timeout=15.0) as client:
        for attempt in range(1, attempts + 1):
            try:
                resp = await client.get(url, params={"ref": ref}, headers=headers)
                if resp.status_code == 404:
                    return None
                if resp.status_code in _GITHUB_RETRYABLE_STATUS and attempt < attempts:
                    log.warning(
                        "GitHub %s for %s/%s@%s (attempt %d/%d); retrying",
                        resp.status_code,
                        repo,
                        path,
                        ref,
                        attempt,
                        attempts,
                    )
                    await _async_sleep_backoff(attempt)
                    continue
                resp.raise_for_status()
                return resp.text
            except (httpx.TransportError, httpx.TimeoutException) as exc:
                last_exc = exc
                if attempt >= attempts:
                    break
                log.warning(
                    "GitHub transport error for %s/%s@%s (attempt %d/%d): %s; retrying",
                    repo,
                    path,
                    ref,
                    attempt,
                    attempts,
                    exc,
                )
                await _async_sleep_backoff(attempt)
    if last_exc is not None:
        raise last_exc
    raise RuntimeError(f"GitHub fetch failed for {repo}/{path}@{ref} after {attempts} attempts")


async def _fetch_ci_yaml(token: str, ref: str, path: str = FILE_PATH, repo: str = REPO) -> str | None:
    """Fetch the raw ci.yaml content for the given branch/path. Returns None on 404."""
    return await _fetch_repo_file(token, repo, path, ref)


def _resolve_ci_paths(product_entry: dict | None) -> tuple[str, str]:
    """Resolve (primary_ci_path, fallback_ci_path) for a product.

    Most products live as one repo per slug — their `cicd/ci.yaml` is at the
    repo root. Some products live as a subdirectory of a shared repo
    (sub-product pattern, e.g. okta-one-studio at Studio/ inside the
    okta-one repo). Set `path: <subdir>` on the products.yaml entry to point
    the plugin at `<subdir>/cicd/ci.yaml` (with `<subdir>/ci.yaml` as the
    legacy fallback). Default is the repo root.
    """
    sub = (product_entry or {}).get("path", "").strip("/")
    if sub:
        return f"{sub}/{FILE_PATH}", f"{sub}/ci.yaml"
    return FILE_PATH, "ci.yaml"


def _resolve_product_ci_ref(env: str | None, slug: str, product_entry: dict) -> str:
    """Resolve which git ref to fetch this product's `cicd/ci.yaml` from.

    Resolution priority (highest → lowest):
      1. Per-product pin written by the deploy pipeline's `update-ci-ref`
         step at /etc/ci-refs/<env>:<slug>. Set after every tagged UAT or
         prod promotion of that specific product. Sibling products are not
         touched, so okta-one cutting `v1.0.2-rc01` does not pin
         okta-one-studio's ciRef.
      2. The product's `primaryBranch` from products.yaml. Default for
         products that have never been pipeline-pinned (dev, or pre-first-
         release UAT/prod). Most products inherit the platform default by
         omitting this field.
      3. Platform default `main` (PRIMARY_BRANCH env var on the plugin).

    Resolution is intentionally per-(env, slug); a UAT pin doesn't affect
    prod, and one product's pin doesn't affect another. Files are read on
    every call (no in-process cache) since the underlying ConfigMap
    volume update propagates with kubelet's ~60s lag and we want fresh
    state on the next request after a deploy lands.

    Returns the resolved git ref string. Falls back silently on any read
    error (including missing dir, permission issue) — the request still
    succeeds with the products.yaml default.
    """
    if env:
        path = os.path.join(CI_REFS_DIR, f"{env}_{slug}")
        try:
            with open(path) as f:
                pinned = f.read().strip()
            if pinned:
                return pinned
        except (FileNotFoundError, OSError):
            pass
    return product_entry.get("primaryBranch") or PRIMARY_BRANCH


async def _fetch_versions_pins() -> dict[str, str]:
    """Load per-service image tag pins from versions.yaml in the platform repo.

    Used only to bootstrap ``image.tag`` on brand-new Argo CD Applications
    generated by the products-services ApplicationSet. Image Updater owns
    the live tag once the Application can render.

    Keys consumed (string values only; dict sections like ``applications:``
    and ``ecr:`` are ignored):
      - ``<argoApp>-<env>``  preferred (e.g. ``okta-one-studio-api-dev``)
      - ``<argoApp>``        legacy fallback (e.g. ``okta-one-api``)
    """
    now = time.time()
    if _versions_cache["pins"] is not None and _versions_cache["expires_at"] > now:
        return _versions_cache["pins"]

    token = await _get_installation_token()
    content = await _fetch_repo_file(
        token, PLATFORM_REPO, VERSIONS_YAML_PATH, PLATFORM_BRANCH
    )
    resolved_branch = PLATFORM_BRANCH
    if (
        content is None
        and PLATFORM_FALLBACK_BRANCH
        and PLATFORM_FALLBACK_BRANCH != PLATFORM_BRANCH
    ):
        content = await _fetch_repo_file(
            token, PLATFORM_REPO, VERSIONS_YAML_PATH, PLATFORM_FALLBACK_BRANCH
        )
        if content is not None:
            resolved_branch = PLATFORM_FALLBACK_BRANCH

    if content is None:
        log.warning(
            "versions.yaml not found at %s/%s — bootstrapImageTag will be empty",
            PLATFORM_REPO,
            VERSIONS_YAML_PATH,
        )
        _versions_cache["pins"] = {}
        _versions_cache["expires_at"] = now + PRODUCTS_CACHE_TTL
        return {}

    raw = yaml.safe_load(content) or {}
    pins = {
        str(k): str(v)
        for k, v in raw.items()
        if k not in _VERSIONS_DICT_KEYS and isinstance(v, str) and v
    }
    _versions_cache["pins"] = pins
    _versions_cache["expires_at"] = now + PRODUCTS_CACHE_TTL
    log.info(
        "Loaded %d image tag pin(s) from %s/%s@%s",
        len(pins),
        PLATFORM_REPO,
        VERSIONS_YAML_PATH,
        resolved_branch,
    )
    return pins


def _tag_prefixes_for(
    product_entry: dict | None = None,
    service_name: str | None = None,
    all_component_scopes: bool = False,
) -> list[str]:
    """Release-tag prefixes a service's image can legitimately be tagged with.

    Always includes the product-wide `tagPrefix` (`""` for most products,
    `studio-` for okta-one-studio), then adds each `componentTags` prefix that
    applies.

    DPE-567: a component prefix is added ONLY for a service the scope names.
    `_bootstrap_ecr_tag_patterns` uses these as the validator for versions.yaml
    pins, so a product-wide prefix would wrongly accept an out-of-scope pin like
    `okta-one-api-prod: ui-v1.2.3`. An unknown service (`service_name=None`,
    e.g. a row carrying no `name`) is treated as OUT of scope — fail closed.

    `all_component_scopes=True` returns the UNION of every scope's prefix
    regardless of `service_name`. That is correct for `type: job` (migrations)
    rows and ONLY those: DPE-654 made jobs exempt from the deploy pipeline's
    services-scope filter, because dropping them let a scoped release ship new
    application code against the OLD schema. A migration is therefore built and
    tagged on `api-v*`, `agent-v*`, `ui-v*` AND bare `v*`, so its image-updater
    pattern has to accept all of them. Anything narrower means the migration Job
    syncs at the previous release's image — silently, since wait-for-migrations
    falls through on timeout and syncs anyway.

    Single source of truth for both `_bootstrap_ecr_tag_patterns` (versions.yaml
    validation + ECR newest-tag search) and `_image_updater_allow_tags` (the
    Application annotation Argo CD Image Updater reads). Keep it that way — the
    two drifting apart is exactly the bug class this function exists to remove.
    """
    prefixes = [(product_entry or {}).get("tagPrefix") or ""]
    for scope in ((product_entry or {}).get("componentTags") or []):
        prefix = scope.get("prefix")
        if not prefix:
            continue
        if all_component_scopes or (
            service_name is not None
            and service_name in (scope.get("services") or [])
        ):
            prefixes.append(prefix)
    return list(dict.fromkeys(prefixes))


def _bootstrap_ecr_tag_patterns(
    helm_chart: str,
    env: str,
    product_entry: dict | None = None,
    service_name: str | None = None,
    all_component_scopes: bool = False,
) -> tuple[re.Pattern[str], ...]:
    """Tag patterns matching Image Updater allowTags for this chart/env/product/service."""
    if env == "dev":
        if helm_chart == "next-app":
            return (_SHA_DEV_TAG_RE,)
        return (_SHA_TAG_RE,)

    prefixes = _tag_prefixes_for(product_entry, service_name, all_component_scopes)
    if env == "uat":
        return tuple(
            re.compile(rf"^{re.escape(p)}v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$")
            for p in prefixes
        )
    if env == "prod":
        return tuple(
            re.compile(rf"^{re.escape(p)}v[0-9]+\.[0-9]+\.[0-9]+$")
            for p in prefixes
        )
    return (_SHA_TAG_RE,)


def _image_updater_allow_tags(
    env: str,
    product_entry: dict | None = None,
    service_name: str | None = None,
    all_component_scopes: bool = False,
) -> str:
    """`allow-tags` value for an Application's Image Updater annotation.

    Emitted as the `imageAllowTags` row parameter and consumed by
    `manages-{env}/{services,migrations}-appset.yaml` as
    `argocd-image-updater.argoproj.io/<alias>.allow-tags`. Replaces the
    hand-maintained `allowTags:` in `manages-{env}/image-updater-cr.yaml`, which
    was a second copy of the same derivation and drifted from products.yaml twice
    in one PR (DPE-654).

    Shape per env — matches what the static CRs used, so migrating is a no-op:
      dev  → `regexp:^[0-9a-f]{40}(-dev)?$`
      uat  → `regexp:^(<prefix>|...)v[0-9]+\\.[0-9]+\\.[0-9]+-rc[0-9]+$`
      prod → `regexp:^(<prefix>|...)v[0-9]+\\.[0-9]+\\.[0-9]+$`

    Dev is a commit SHA, optionally `-dev`-suffixed. The suffix is only ever
    pushed for services whose Dockerfile bakes env-specific buildArgs (Next.js
    `NEXT_PUBLIC_*`), but allowing it for every service is harmless — it is a
    superset, and it keeps one pattern for all dev rows.

    UAT/prod are semver, and never carry an env suffix: for buildArgs services
    the pipeline pushes `${SHA}-${env}` but `tag-service` then crane-aliases
    that manifest to the bare semver git tag, which is all Image Updater sees.

    A single optional prefix renders as `(api-)?` — byte-identical to what the
    static CRs carried, so migrating produces no diff in the controller's view.
    Several render as a non-capturing alternation with an empty first branch for
    the bare-`v*` full release, e.g. a migrations row with `ui-`/`api-`/`agent-`
    scopes → `^(?:|ui-|api-|agent-)v...`. The empty branch must stay first so a
    bare release tag keeps matching.

    Prefixes are NOT passed through `re.escape`: `componentTags.prefix` is
    already constrained to `^[A-Za-z0-9_-]+$` by
    `agents-platform-sensor/templates/_helpers.tpl::componentScopeId` (which
    fails the Helm render otherwise, because the raw prefix is interpolated
    unescaped into the Sensor's ref regex too). Escaping would emit `api\\-`,
    which is equivalent but differs textually from the CRs it replaces and from
    every other regex in this repo. The charset is validated at render time;
    re-validate here so a products.yaml edit can never inject a metacharacter
    into an Application annotation.
    """
    if env == "dev":
        return r"regexp:^[0-9a-f]{40}(-dev)?$"

    prefixes = _tag_prefixes_for(product_entry, service_name, all_component_scopes)
    for prefix in prefixes:
        if prefix and not _TAG_PREFIX_SAFE_RE.match(prefix):
            raise ValueError(
                f"tag prefix {prefix!r} must match ^[A-Za-z0-9_-]+$ — it is "
                "interpolated unescaped into an Image Updater allow-tags regex"
            )
    if len(prefixes) == 1:
        head = prefixes[0]
    elif len(prefixes) == 2 and prefixes[0] == "":
        # Bare + exactly one scope: `(api-)?v...`, matching the static CRs.
        head = f"({prefixes[1]})?"
    else:
        head = "(?:" + "|".join(prefixes) + ")"

    if env == "uat":
        return rf"regexp:^{head}v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$"
    if env == "prod":
        return rf"regexp:^{head}v[0-9]+\.[0-9]+\.[0-9]+$"
    # Unknown env — fail closed with the dev SHA pattern rather than something
    # permissive. An env we don't recognize should not silently accept releases.
    return r"regexp:^[0-9a-f]{40}(-dev)?$"


def _resolve_bootstrap_image_tag(
    argo_app: str,
    env: str,
    helm_chart: str,
    versions_pins: dict[str, str],
    product_entry: dict | None = None,
    service_name: str | None = None,
) -> str:
    """Resolve bootstrap tag from optional ``versions.yaml`` override pins.

    Invalid pins (e.g. legacy ``sha-000000-1`` placeholders) are ignored so
    resolution can fall through to the ECR newest-tag lookup.
    """
    raw = versions_pins.get(f"{argo_app}-{env}") or versions_pins.get(argo_app) or ""
    if not raw:
        return ""
    if helm_chart == "next-app" and env == "dev":
        if _SHA_DEV_TAG_RE.match(raw):
            return raw
        if _SHA_TAG_RE.match(raw):
            return f"{raw}-dev"
        log.warning(
            "Ignoring invalid versions.yaml pin for %r (env=%r): %r",
            argo_app,
            env,
            raw,
        )
        return ""
    patterns = _bootstrap_ecr_tag_patterns(helm_chart, env, product_entry, service_name)
    if not any(pattern.match(raw) for pattern in patterns):
        log.warning(
            "Ignoring invalid versions.yaml pin for %r (env=%r): %r",
            argo_app,
            env,
            raw,
        )
        return ""
    return raw


def _resolve_workload_account_id(env: str, product_entry: dict) -> str:
    """Return the AWS account ID hosting ECR for this env/product."""
    if env == "prod":
        return str(product_entry.get("prodAccountId") or WORKLOAD_PROD_ACCOUNT_ID)
    return str(product_entry.get("nonprodAccountId") or WORKLOAD_NONPROD_ACCOUNT_ID)


def _fetch_ecr_newest_tag_sync(
    account_id: str,
    repository: str,
    helm_chart: str,
    env: str,
    product_entry: dict | None = None,
    service_name: str | None = None,
) -> str:
    """Query ECR for the newest tagged image matching bootstrap allowTags."""
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError

    patterns = _bootstrap_ecr_tag_patterns(helm_chart, env, product_entry, service_name)
    client = boto3.client("ecr", region_name=AWS_REGION)
    newest_tag = ""
    newest_ts = 0.0
    try:
        paginator = client.get_paginator("describe_images")
        for page in paginator.paginate(
            registryId=account_id,
            repositoryName=repository,
            filter={"tagStatus": "TAGGED"},
        ):
            for image in page.get("imageDetails") or []:
                pushed = image.get("imagePushedAt")
                ts = pushed.timestamp() if isinstance(pushed, datetime) else 0.0
                for tag in image.get("imageTags") or []:
                    if any(pattern.match(tag) for pattern in patterns):
                        if ts >= newest_ts:
                            newest_ts = ts
                            newest_tag = tag
    except (ClientError, BotoCoreError) as exc:
        log.warning(
            "ECR bootstrap tag lookup failed for %s/%s (env=%r): %s",
            account_id,
            repository,
            env,
            exc,
        )
        return ""
    if newest_tag:
        log.info(
            "ECR bootstrap tag for %s/%s (env=%r, chart=%r): %r",
            account_id,
            repository,
            env,
            helm_chart,
            newest_tag,
        )
    else:
        log.warning(
            "No matching ECR bootstrap tag for %s/%s (env=%r, chart=%r)",
            account_id,
            repository,
            env,
            helm_chart,
        )
    return newest_tag


async def _fetch_ecr_bootstrap_tag(
    account_id: str,
    repository: str,
    helm_chart: str,
    env: str,
    product_entry: dict | None = None,
    service_name: str | None = None,
) -> str:
    """Return cached newest ECR tag for bootstrap, or empty when disabled."""
    if not ECR_BOOTSTRAP_ENABLED:
        return ""

    # cache_key needs no service_name: `repository` (== row["ecr"]) is already
    # 1:1 with the service, so service-scoped patterns can't poison the cache.
    tag_prefix = (product_entry or {}).get("tagPrefix") or ""
    cache_key = (account_id, repository, helm_chart, env, tag_prefix)
    now = time.time()
    cached = _ecr_bootstrap_cache.get(cache_key)
    if cached and cached[1] > now:
        return cached[0]

    tag = await asyncio.to_thread(
        _fetch_ecr_newest_tag_sync,
        account_id,
        repository,
        helm_chart,
        env,
        product_entry,
        service_name,
    )
    _ecr_bootstrap_cache[cache_key] = (tag, now + ECR_BOOTSTRAP_CACHE_TTL)
    return tag


async def _fill_bootstrap_image_tags(
    rows: list[dict],
    versions_pins: dict[str, str],
    registry: dict[str, dict],
    env: str,
) -> None:
    """Set ``bootstrapImageTag`` on each row from versions.yaml or ECR fallback."""
    pending: list[tuple[dict, tuple[str, str, str, str], dict]] = []
    ecr_keys: dict[tuple[str, str, str, str, str], tuple[dict, str | None]] = {}

    for row in rows:
        helm_chart = row["helmChart"]
        product_entry = registry.get(row["product"], {})
        tag = _resolve_bootstrap_image_tag(
            row["argoApp"],
            env,
            helm_chart,
            versions_pins,
            product_entry,
            row.get("name"),
        )
        if tag:
            row["bootstrapImageTag"] = tag
            continue

        account_id = _resolve_workload_account_id(env, product_entry)
        tag_prefix = product_entry.get("tagPrefix") or ""
        cache_key = (account_id, row["ecr"], helm_chart, env, tag_prefix)
        pending.append((row, cache_key, product_entry))
        ecr_keys[cache_key] = (product_entry, row.get("name"))

    if not pending:
        return

    ecr_results = await asyncio.gather(
        *[
            _fetch_ecr_bootstrap_tag(
                account_id,
                repository,
                helm_chart,
                env,
                product_entry,
                service_name,
            )
            for (account_id, repository, helm_chart, env, _tag_prefix), (product_entry, service_name) in ecr_keys.items()
        ]
    )
    ecr_by_key = dict(zip(ecr_keys.keys(), ecr_results))

    for row, cache_key, _product_entry in pending:
        tag = ecr_by_key[cache_key]
        if not tag:
            log.warning(
                "No bootstrap image tag for %r (env=%r) — ApplicationSet will "
                "create the app without image.tag until Image Updater sets one",
                row["argoApp"],
                env,
            )
        row["bootstrapImageTag"] = tag


async def _fetch_products_registry() -> dict[str, dict]:
    """Load products.yaml from the platform repo. Returns dict keyed by slug.

    Cached for PRODUCTS_CACHE_TTL seconds. Registry is small (a few products)
    and rarely changes, so a longer TTL than ci.yaml is fine.

    Migration fallback: tries PLATFORM_BRANCH first (default "main"), and if
    products.yaml is not found there, falls back to PLATFORM_FALLBACK_BRANCH
    (default "feat/litellm-external-initial-setup"). After the feature branch
    merges to main, the fallback never triggers because main returns 200 first.
    Set PLATFORM_FALLBACK_BRANCH="" to disable fallback entirely once the
    migration is complete.
    """
    now = time.time()
    if _products_cache["products"] is not None and _products_cache["expires_at"] > now:
        return _products_cache["products"]

    token = await _get_installation_token()
    content = await _fetch_repo_file(token, PLATFORM_REPO, PRODUCTS_YAML_PATH, PLATFORM_BRANCH)
    resolved_branch = PLATFORM_BRANCH
    if content is None and PLATFORM_FALLBACK_BRANCH and PLATFORM_FALLBACK_BRANCH != PLATFORM_BRANCH:
        log.info(
            "products.yaml not found on %r, trying fallback branch %r",
            PLATFORM_BRANCH,
            PLATFORM_FALLBACK_BRANCH,
        )
        content = await _fetch_repo_file(
            token, PLATFORM_REPO, PRODUCTS_YAML_PATH, PLATFORM_FALLBACK_BRANCH
        )
        if content is not None:
            resolved_branch = PLATFORM_FALLBACK_BRANCH
    if content is None:
        raise ValueError(
            f"products.yaml not found at {PLATFORM_REPO}/{PRODUCTS_YAML_PATH} on branch "
            f"{PLATFORM_BRANCH!r} (or fallback {PLATFORM_FALLBACK_BRANCH!r})"
        )

    registry = yaml.safe_load(content) or {}
    products_by_slug = {p["slug"]: p for p in registry.get("products", []) if "slug" in p}
    _products_cache["products"] = products_by_slug
    _products_cache["expires_at"] = now + PRODUCTS_CACHE_TTL
    log.info(
        "Fetched products registry from %s/%s@%s: %d products (%s)",
        PLATFORM_REPO,
        PRODUCTS_YAML_PATH,
        resolved_branch,
        len(products_by_slug),
        ", ".join(sorted(products_by_slug.keys())),
    )
    return products_by_slug


_RESOURCE_PROFILE_HEAVY_REPLICAS    = 50  # standard → heavy when maxReplicas >= this
_RESOURCE_PROFILE_STANDARD_REPLICAS = 10  # lightweight → standard when maxReplicas >= this


_DEFAULT_REDIS_SECRET_KEY_TPL = "ai-platform-internal/{env}/langchain/ai-agents-redis-url"
_DEFAULT_LANGGRAPH_RDS_DB_NAME = "langgraph_config"
_DEFAULT_LANGGRAPH_RDS_DB_USER = "langgraph_config"


def _resolve_langgraph_rds_db_name(product_entry: dict) -> str:
    """Resolve the LangGraph runtime DB name for a product.

    Resolution order:
      1. products.yaml `langgraphRdsDbName` — explicit override.
      2. Default: "langgraph_config" — matches the user/schema convention
         the LangGraph Cloud base image's runtime expects when the SM secret
         doesn't carry an explicit dbname.

    Same value applies across dev/uat/prod — the per-env split happens at
    the RDS *cluster* layer (langgraphRdsHost{Dev,Uat,Prod}), not the
    schema layer. Override only when a product genuinely needs a different
    schema name (e.g. shared cluster across products with logical isolation).
    """
    return product_entry.get("langgraphRdsDbName") or _DEFAULT_LANGGRAPH_RDS_DB_NAME


def _resolve_langgraph_rds_db_user(product_entry: dict) -> str:
    """Resolve the LangGraph runtime DB user for a product. See
    _resolve_langgraph_rds_db_name for the rationale; same shape."""
    return product_entry.get("langgraphRdsDbUser") or _DEFAULT_LANGGRAPH_RDS_DB_USER


def _resolve_product_databases(product_entry: dict) -> dict[str, dict]:
    """Return a product's logical databases as a uniform {key: spec} map.

    This is the single source of truth for DB resolution across BOTH the
    services/runtime path (ai-agent chart's langgraph.* DB target) and the
    migrations path (migration-job chart's per-DB Jobs). All DBs are peers;
    the runtime DB is simply the one with `runtime: true`.

    Each returned spec has the stable shape:
        {hostDev, hostUat, hostProd, user, name, serviceAccountName, runtime}

    Schema sources (in priority order):
      1. products.yaml `databases:` map (the symmetric model) — used verbatim.
      2. Back-compat: legacy `langgraphRdsHost<Env>` / `langgraphRdsDbUser` /
         `langgraphRdsDbName` (+ optional `additionalDatabases`). Synthesized
         into a map whose langgraph* DB is keyed `agent` and flagged
         `runtime: true`, with each `additionalDatabases` entry appended as a
         non-runtime peer. Keeps older product entries (and the sister
         external repo's schema) working unchanged.

    Resolving is intentionally a deep, pure function: callers pass a product
    entry dict and get the full DB model back, never touching the raw
    products.yaml field names.
    """
    raw = product_entry.get("databases")
    if isinstance(raw, dict) and raw:
        out: dict[str, dict] = {}
        for key, spec in raw.items():
            spec = spec or {}
            out[key] = {
                "hostDev":  spec.get("hostDev", ""),
                "hostUat":  spec.get("hostUat", ""),
                "hostProd": spec.get("hostProd", ""),
                "user":     spec.get("user", ""),
                "name":     spec.get("name", ""),
                "serviceAccountName": spec.get("serviceAccountName") or "",
                "runtime":  bool(spec.get("runtime", False)),
            }
        return out

    # Legacy synth: the langgraph* fields become the runtime `agent` DB.
    out = {
        "agent": {
            "hostDev":  product_entry.get("langgraphRdsHostDev", ""),
            "hostUat":  product_entry.get("langgraphRdsHostUat", ""),
            "hostProd": product_entry.get("langgraphRdsHostProd", ""),
            "user":     _resolve_langgraph_rds_db_user(product_entry),
            "name":     _resolve_langgraph_rds_db_name(product_entry),
            "serviceAccountName": product_entry.get("langgraphServiceAccountName") or "",
            "runtime":  True,
        }
    }
    for key, spec in (product_entry.get("additionalDatabases") or {}).items():
        spec = spec or {}
        out[key] = {
            "hostDev":  spec.get("hostDev", ""),
            "hostUat":  spec.get("hostUat", ""),
            "hostProd": spec.get("hostProd", ""),
            "user":     spec.get("user", ""),
            "name":     spec.get("name", ""),
            "serviceAccountName": spec.get("serviceAccountName") or "",
            "runtime":  False,
        }
    return out


def _runtime_db_spec(product_entry: dict) -> dict:
    """Return the product's runtime DB spec — the `databases:` entry flagged
    `runtime: true`. This is the DB the LangGraph runtime service connects to
    and the default target for any service / migration job entry that doesn't
    name an explicit `database:` key.

    Falls back to the first DB if none is flagged (defensive — a well-formed
    entry always flags exactly one), or {} if the product has no databases.
    """
    dbs = _resolve_product_databases(product_entry)
    for spec in dbs.values():
        if spec.get("runtime"):
            return spec
    return next(iter(dbs.values()), {})


def _resolve_redis_secret_key(product_entry: dict, env: str) -> str:
    """Resolve the Secrets Manager path for a product's LangGraph Redis URI.

    Resolution order:
      1. Per-env override:  products.yaml `redisSecretKey<Env>` (e.g.
         redisSecretKeyDev / redisSecretKeyUat / redisSecretKeyProd) — fully
         specified path, used verbatim. Same shape as langgraphRdsHost<Env>.
      2. Templated override: products.yaml `redisSecretKey` (single string
         containing `{env}` which is substituted with the current env).
         Use when the path is the same shape across envs.
      3. Default:           ai-platform-internal/{env}/langchain/ai-agents-redis-url
         — the shared per-env path that all products inherit by default.
         DB-index isolation on the shared ai-platform-internal-{env}-redis
         Valkey provides logical separation between products without
         per-product cluster provisioning. Override only when a product
         needs its own Valkey (compliance, throughput, etc.).

    The chart consumes this as `langgraph.redisSecretKey` and treats the
    SM secret value as a plain string (the entire value IS the Redis URI).
    """
    per_env_key = f"redisSecretKey{env.capitalize()}"
    if product_entry.get(per_env_key):
        return product_entry[per_env_key]

    template = product_entry.get("redisSecretKey")
    if template:
        return template.format(env=env)

    return _DEFAULT_REDIS_SECRET_KEY_TPL.format(env=env)


def _resolve_sandbox_ingress_namespace_prefix(
    product_entry: dict, env: str, has_langgraph: bool
) -> str:
    """Namespace prefix for Istio AuthZ when sandbox PR namespaces call the dev
    LangGraph agent cross-namespace.

    Sandboxes follow the sandbox AppSet convention: {slug}-pr-{N}. The chart
    renders a source.namespace prefix match ({prefix}*) via allowedNamespacePrefixes.

    Only the LangGraph agent service needs this — sandbox api proxies thread
    creation to the shared dev agent, not to langsmith or per-PR agents.
    """
    if env != "dev" or not has_langgraph:
        return ""
    if not product_entry.get("acceptsSandboxIngress"):
        return ""
    custom = product_entry.get("sandboxIngressNamespacePrefix")
    if custom:
        return custom
    slug = product_entry.get("slug", "")
    return f"{slug}-pr-" if slug else ""


def _resource_profile(svc: dict, has_langgraph: bool, env: str, compute_overrides: dict) -> str:
    """Infer the resource profile for a service in a given environment.

    Base profile (lowest → highest precedence):
      1. lightweight  — helmChart=generic-service (minimal services)
      2. standard     — default
      3. heavy        — langgraph connection OR maxReplicas >= 50 for this env

    Thresholds applied per env independently:
      maxReplicas >= 50  → heavy   (high-scale services need full memory allocation)
      maxReplicas >= 10  → standard (floors lightweight; real-traffic services)

    Override by setting resourceProfile explicitly in ci.yaml.
    """
    explicit = svc.get("resourceProfile")
    if explicit:
        return explicit

    compute = svc.get("compute", {})
    max_replicas = int(
        compute_overrides.get(env, {}).get("maxReplicas")
        or compute.get("maxReplicas")
        or 1
    )

    if has_langgraph or max_replicas >= _RESOURCE_PROFILE_HEAVY_REPLICAS:
        return "heavy"
    if svc.get("helmChart") == "generic-service" and max_replicas < _RESOURCE_PROFILE_STANDARD_REPLICAS:
        return "lightweight"
    return "standard"


def _queue_replicas(svc: dict, env: str) -> tuple[int, int]:
    """Resolve (minQueueReplicas, maxQueueReplicas) for `env`; (0, 0) when off.

    Same base/override resolution as minReplicas/maxReplicas: a per-env
    `compute.overrides.<env>` value wins over the base `compute` value.
    `maxQueueReplicas` defaults to `minQueueReplicas` when omitted.

    (0, 0) means the dedicated queue tier is disabled for this environment —
    the service keeps executing runs inline, exactly as before. That is the
    default for every service that says nothing about queue replicas, so this
    field is zero-behaviour-change until someone opts in.

    Validates loudly rather than degrading silently (DPE-629). Each of these
    would otherwise deploy a second copy of the API server that never claims a
    single run, with no error and no log line to say why:
      - a non-whole or negative replica count (typo in ci.yaml)
      - maxQueueReplicas < minQueueReplicas (KEDA/HPA would reject it later,
        in-cluster, where nobody is watching)
      - maxQueueReplicas set while minQueueReplicas is absent or 0 — reads as
        "queue enabled" to a human, resolves to "disabled" here
      - queue enabled on a service with no `langgraph` connection: every queue
        behaviour is wired inside the AppSet's `hasLanggraph` block, so without
        it the synthesized tier is just a duplicate API server
    """
    compute = svc.get("compute", {})
    overrides = compute.get("overrides", {}).get(env, {})
    name = svc.get("name", "<unnamed>")

    def _val(field: str) -> int | None:
        raw = overrides.get(field, compute.get(field))
        if raw is None:
            return None
        # bool is an int subclass — `minQueueReplicas: true` must not read as 1.
        if isinstance(raw, bool):
            raise ValueError(
                f"{name}: compute.{field} must be a whole number, got {raw!r} (env={env})"
            )
        try:
            num = float(raw)
        except (TypeError, ValueError):
            raise ValueError(
                f"{name}: compute.{field} must be a whole number, got {raw!r} (env={env})"
            ) from None
        if not num.is_integer() or num < 0:
            raise ValueError(
                f"{name}: compute.{field} must be a non-negative whole number, "
                f"got {raw!r} (env={env})"
            )
        return int(num)

    min_queue = _val("minQueueReplicas")
    max_queue = _val("maxQueueReplicas")

    if min_queue is None and max_queue is None:
        return 0, 0

    if not min_queue:
        if max_queue:
            raise ValueError(
                f"{name}: compute.maxQueueReplicas is set to {max_queue} but "
                f"compute.minQueueReplicas is {min_queue!r} (env={env}) — the queue "
                f"tier is gated on minQueueReplicas > 0, so this reads as enabled "
                f"but resolves to disabled. Set minQueueReplicas explicitly."
            )
        return 0, 0

    if max_queue is None:
        max_queue = min_queue
    if max_queue < min_queue:
        raise ValueError(
            f"{name}: compute.maxQueueReplicas ({max_queue}) is below "
            f"compute.minQueueReplicas ({min_queue}) (env={env})"
        )
    if "langgraph" not in svc.get("connections", []):
        raise ValueError(
            f"{name}: compute.minQueueReplicas is set for env={env} but the service "
            f"has no `langgraph` connection. Queue-worker behaviour is wired inside "
            f"the AppSet's langgraph block — without it you would get a second copy "
            f"of the API server that claims no runs."
        )
    return min_queue, max_queue


def _build_service_params(
    svc: dict,
    *,
    product_entry: dict | None = None,
    manifest: dict | None = None,
) -> dict:
    """Convert a single ci.yaml service entry into an ApplicationSet parameter dict.

    Two modes:
      Legacy (product_entry is None) — preserves original single-tenant behavior:
        ecr defaults to ai-agents/<name>, argoApp defaults to ai-agents-<name>,
        namespace = "ai-agents", subdomain fallback uses _SUBDOMAINS dict.

      Product (product_entry is a registry entry):
        ecr defaults to <slug>/<name>, argoApp defaults to <slug>-<name>,
        namespace = manifest top-level namespace ?? entry.namespace ?? slug,
        subdomain fallback uses entry.publicSubdomain[0] ?? service name.
    """
    name = svc["name"]
    connections = svc.get("connections", [])

    if product_entry is None:
        # Legacy mode — preserve behavior for the legacy ai-agents-services AppSet.
        # ci.yaml's per-service ecr/argoApp/subdomain still override the defaults.
        ecr_default = f"ai-agents/{name}"
        argo_default = f"ai-agents-{name}"
        namespace = "ai-agents"
        subdomain_fallback = _SUBDOMAINS.get(name, name)
    else:
        slug = product_entry["slug"]
        ecr_default = f"{slug}/{name}"
        argo_default = f"{slug}-{name}"
        # ci.yaml top-level namespace wins over registry default; falls back to slug.
        manifest_ns = (manifest or {}).get("namespace")
        namespace = manifest_ns or product_entry.get("namespace") or slug
        # Subdomain fallback: products.yaml publicSubdomain[0], else service name.
        public_subdomains = product_entry.get("publicSubdomain") or []
        subdomain_fallback = public_subdomains[0] if public_subdomains else name

    ecr = svc.get("ecr", ecr_default)
    argo_app = svc.get("argoApp", argo_default)
    path = svc.get("path", name)

    # ingress: true = service has a public ingress.
    # Subdomain resolution order:
    #   1. ci.yaml service-level `subdomain` field (preferred)
    #   2. legacy: _SUBDOMAINS dict; product: products.yaml publicSubdomain[0]
    #   3. service name
    has_ingress = bool(svc.get("ingress"))
    subdomain = (svc.get("subdomain") or subdomain_fallback) if has_ingress else ""
    # ingressPassthrough: when true, the chart's VirtualService catch-all routes
    # `/*` to the backend with no rewrite — used for services that own a
    # dedicated subdomain (e.g. okta-one's `api` at api.one.<env>.atko.ai
    # serving FastAPI Swagger at /docs). Default false preserves the
    # frontend-proxy mode (/api/ prefix match + rewrite) which is the
    # legacy behavior. Only meaningful when has_ingress is true.
    ingress_passthrough = bool(svc.get("ingressPassthrough")) if has_ingress else False

    # Build per-env env blocks: merge static env vars with per-env overrides.
    static_env = svc.get("env", {})
    env_overrides = svc.get("envOverrides", {})
    ssm_app_prefix = svc.get("ssmAppPrefix")
    # PascalCase from service name: split on "-", capitalise each word, join.
    # e.g. "api" → "Api", "backend" → "Backend", "mcp-server" → "McpServer", "idgw" → "Idgw".
    ssm_service_name = "".join(w.capitalize() for w in name.split("-")) if ssm_app_prefix else ""

    def _env_block(env: str) -> str:
        merged = {**static_env, **env_overrides.get(env, {})}
        # Auto-inject SSM_PREFIX when ssmAppPrefix is set and not already provided.
        # envOverrides.SSM_PREFIX takes precedence as an explicit override/escape hatch.
        if ssm_app_prefix and "SSM_PREFIX" not in merged:
            merged["SSM_PREFIX"] = f"/{ssm_app_prefix}/{env.capitalize()}/{ssm_service_name}"
        if not merged:
            return ""
        return yaml.dump(merged, default_flow_style=False, allow_unicode=True).rstrip("\n")

    has_langgraph = "langgraph" in connections
    # Services with langgraph use Istio mesh VirtualService for canary rollouts.
    has_peer_auth = has_langgraph

    # Compute: resolve base values then apply per-env overrides.
    compute = svc.get("compute", {})
    overrides = compute.get("overrides", {})

    def _compute_val(field: str, default: str, env: str) -> str:
        env_val = overrides.get(env, {}).get(field)
        if env_val is not None:
            return str(env_val)
        base_val = compute.get(field)
        if base_val is not None:
            return str(base_val)
        return default

    return {
        "name": name,
        "path": path,
        "ecr": ecr,
        "argoApp": argo_app,
        "namespace": namespace,
        "helmChart": svc.get("helmChart", "ai-agent"),
        "port": str(svc.get("port", 8080)),
        "hasIngress": "true" if has_ingress else "false",
        "ingressPassthrough": "true" if ingress_passthrough else "false",
        "subdomain": subdomain,
        "hasLanggraph": "true" if has_langgraph else "false",
        "hasPeerAuthentication": "true" if has_peer_auth else "false",
        **{
            f"resourceProfile{env.capitalize()}": _resource_profile(svc, has_langgraph, env, overrides)
            for env in ("dev", "uat", "prod")
        },
        "envBlockDev":  _env_block("dev"),
        "envBlockUat":  _env_block("uat"),
        "envBlockProd": _env_block("prod"),
        "computeMinReplicasDev":  _compute_val("minReplicas", "1",  "dev"),
        "computeMinReplicasUat":  _compute_val("minReplicas", "1",  "uat"),
        "computeMinReplicasProd": _compute_val("minReplicas", "1",  "prod"),
        "computeMaxReplicasDev":  _compute_val("maxReplicas", "10", "dev"),
        "computeMaxReplicasUat":  _compute_val("maxReplicas", "10", "uat"),
        "computeMaxReplicasProd": _compute_val("maxReplicas", "10", "prod"),
        "computeInstanceFamilyDev":  _compute_val("instance", "", "dev"),
        "computeInstanceFamilyUat":  _compute_val("instance", "", "uat"),
        "computeInstanceFamilyProd": _compute_val("instance", "", "prod"),
        "rolloutStepsDev":  _rollout_steps_yaml(svc, "dev"),
        "rolloutStepsUat":  _rollout_steps_yaml(svc, "uat"),
        "rolloutStepsProd": _rollout_steps_yaml(svc, "prod"),
        # Runtime DB target (the `runtime: true` entry in products.yaml
        # `databases:`). Output param names are unchanged so the ai-agent
        # chart is untouched — only the SOURCE moved to the unified map.
        "langgraphRdsHostDev":  _runtime_db_spec(product_entry).get("hostDev", ""),
        "langgraphRdsHostUat":  _runtime_db_spec(product_entry).get("hostUat", ""),
        "langgraphRdsHostProd": _runtime_db_spec(product_entry).get("hostProd", ""),
        "langgraphRdsDbName":  _runtime_db_spec(product_entry).get("name", "") or _DEFAULT_LANGGRAPH_RDS_DB_NAME,
        "langgraphRdsDbUser":  _runtime_db_spec(product_entry).get("user", "") or _DEFAULT_LANGGRAPH_RDS_DB_USER,
        "redisSecretKeyDev":  _resolve_redis_secret_key(product_entry, "dev"),
        "redisSecretKeyUat":  _resolve_redis_secret_key(product_entry, "uat"),
        "redisSecretKeyProd": _resolve_redis_secret_key(product_entry, "prod"),
        # Always present — ApplicationSet goTemplate uses missingkey=error.
        "sandboxIngressNamespacePrefix": _resolve_sandbox_ingress_namespace_prefix(
            product_entry or {}, "dev", has_langgraph
        ) if product_entry else "",
    }


def _resolve_service_db_target(
    svc: dict,
    product_entry: dict,
    env: str,
) -> tuple[str, str, str]:
    """Resolve (host, dbName, dbUser) for a SERVICE pod's DB connection.

    Mirrors `_resolve_migration_db_target` but without the SA / alembicSection
    bits (services use their own SA naming convention; pgbouncer-side, no
    alembic involved).

    Resolution rules (against the unified `databases:` map):
      svc.database == None
        → the runtime DB (the `runtime: true` entry).
      svc.database == <key> AND databases[<key>] exists
        → that entry's host{Env}/name/user.
      svc.database == <key> AND databases[<key>] is missing
        → log warning, fall back to the runtime DB. Failing here would zero
          out the entire services rowset.

    Used by services with `connections: [db]` or `connections: [langgraph]`
    that need a non-runtime DB (e.g. okta-one's `api` service connecting to
    the `middleware` DB while the agent runtime uses `agent`).
    """
    dbs = _resolve_product_databases(product_entry)
    db_key = (svc.get("database") or "").strip()
    if not db_key:
        spec = _runtime_db_spec(product_entry)
    else:
        spec = dbs.get(db_key)
        if spec is None:
            log.warning(
                "Service %r references database=%r but products.yaml entry %r "
                "has no databases.%s — falling back to the runtime DB",
                svc.get("name"), db_key, product_entry.get("slug"), db_key,
            )
            spec = _runtime_db_spec(product_entry)

    return (
        spec.get(f"host{env.capitalize()}", ""),
        spec.get("name", ""),
        spec.get("user", ""),
    )


_DEFAULT_APPCONFIG_REGION = "us-west-2"


def _resolve_appconfig(svc: dict, product_entry: dict, env: str) -> dict:
    """Resolve a service's AWS AppConfig feature-flag values (epic DPE-437).

    The AppConfig Application + Configuration Profile NAMES come from the
    product registry's optional `appconfig` block; the environment is the
    AppSet env; region defaults to us-west-2. No SSM lookup — the agent
    resolves IDs at runtime from these names.

    `enabled` is PER-SERVICE opt-in: true only when BOTH
      1. the product carries an `appconfig` block (application + flags
         profile), AND
      2. the service opts in via cicd/ci.yaml — `appconfig: true` or
         `appconfig: {enabled: true}` on the service entry.
    Omitting the product block OR the service opt-in leaves it disabled
    (backward compatible — no sidecar, no change).
    """
    block = (product_entry or {}).get("appconfig") or {}
    application = block.get("application", "")
    configuration = (block.get("profiles") or {}).get("flags", "")

    raw = svc.get("appconfig")
    svc_opt_in = raw is True or (isinstance(raw, dict) and bool(raw.get("enabled")))

    return {
        "enabled": bool(application and configuration and svc_opt_in),
        "application": application,
        "environment": env,
        "configuration": configuration,
        "region": block.get("region", _DEFAULT_APPCONFIG_REGION),
    }


def _resolve_secretstore_kind(product_entry: dict, env: str) -> str:
    """SecretStore kind for a product's ExternalSecrets in this env (DPE-493).

    Returns ``"SecretStore"`` when the product declares a namespace-scoped
    store role for this env (products.yaml ``secretStore.roleArn.<env>``),
    otherwise ``"ClusterSecretStore"`` (the shared cluster-wide store —
    backward compatible; unmigrated products/envs are unchanged).

    Only the KIND is threaded to the workload charts here. The role ARN itself
    is consumed by the ``product-namespace`` chart, which renders the
    namespace-scoped ``SecretStore`` object from the same ``roleArn`` field —
    so the ExternalSecret ``kind`` and the store's existence always flip
    together for a given env.
    """
    ss = (product_entry or {}).get("secretStore") or {}
    role_arn = (ss.get("roleArn") or {}).get(env)
    return "SecretStore" if role_arn else "ClusterSecretStore"


def _build_service_params_for_env(
    svc: dict,
    *,
    env: str,
    product_entry: dict,
    manifest: dict | None = None,
    versions_pins: dict[str, str] | None = None,
    queue_worker: bool = False,
) -> dict:
    """Build per-service params for products mode (env-aware AppSets).

    Returns product + service config WITHOUT env-suffix triples — this row is
    already env-scoped, so envBlock/computeMinReplicas etc. are flat keys.

    `queue_worker=True` builds the companion queue-tier row for the same ci.yaml
    service entry (DPE-629). It is deliberately the SAME function rather than a
    separate builder: the queue tier is the same image with the same DB, Redis,
    Secrets Manager, AppConfig and node wiring, so everything it needs to
    inherit is inherited by construction. Only the identity (`-queue` suffix on
    argoApp), the replica range, the ingress opt-out and two env vars differ.
    Do not fork this into a second builder — the external platform did that
    first and immediately shipped a queue tier reading an empty SSM path because
    one inherited field was rebuilt by hand instead.

    Prior art: this is the same mechanism the external platform landed under
    DPE-562 (`ai-agents-external` + `litellm-infra-external`), ported to
    internal's products-driven plugin. Read that ticket's write-up before
    changing the shape of this — the failure modes it lists (empty secret path,
    missing Pod Identity association, blended per-tier metrics) are all silent
    ones.

    Per-env PLATFORM infrastructure (workload account, cluster name, cluster
    URL, env domain, VPC CIDR, image-tag pattern) is NOT returned here — those
    are platform-level constants the same across all products, hardcoded inline
    in the per-env AppSet templates. The plugin only knows about per-product
    + per-service config.

    Differs from `_build_service_params` (legacy / single-product mode) which
    returns per-env-suffixed fields like `envBlockDev`, `computeMinReplicasDev`
    for AppSets that template all envs in one Application source block.
    """
    name = svc["name"]
    slug = product_entry["slug"]
    connections = svc.get("connections", [])

    ecr_default = f"{slug}/{name}"
    argo_default = f"{slug}-{name}"
    manifest_ns = (manifest or {}).get("namespace")
    namespace = manifest_ns or product_entry.get("namespace") or slug
    public_subdomains = product_entry.get("publicSubdomain") or []
    subdomain_fallback = public_subdomains[0] if public_subdomains else name

    # Dedicated queue tier (DPE-629). `ecr` is deliberately NOT suffixed: both
    # tiers run the same image, so there is no second build and no second ECR
    # repo. `name` is NOT suffixed either — the AppSet derives the Secrets
    # Manager path (`ai-platform-internal/<env>/<product>/<name>`) and
    # SSM_PREFIX from it, and a `-queue` suffix there would silently point the
    # queue tier at an empty secret path. Only `argoApp` (the ArgoCD
    # Application, Rollout, Service and label names) carries the suffix.
    min_queue_replicas, max_queue_replicas = _queue_replicas(svc, env)
    queue_enabled = min_queue_replicas > 0

    ecr = svc.get("ecr", ecr_default)
    parent_argo_app = svc.get("argoApp", argo_default)
    argo_app = f"{parent_argo_app}-queue" if queue_worker else parent_argo_app
    path = svc.get("path", name)
    helm_chart = svc.get("helmChart", "ai-agent")

    # Queue workers pull from Redis; they take no inbound HTTP traffic, so no
    # ingress, no hostname, no VirtualService — regardless of what the parent
    # service declares.
    has_ingress = bool(svc.get("ingress")) and not queue_worker
    subdomain = (svc.get("subdomain") or subdomain_fallback) if has_ingress else ""
    ingress_passthrough = bool(svc.get("ingressPassthrough")) if has_ingress else False

    # Env block: merged static env + envOverrides[env].
    static_env = svc.get("env", {})
    env_overrides = svc.get("envOverrides", {})
    ssm_app_prefix = svc.get("ssmAppPrefix")
    ssm_service_name = "".join(w.capitalize() for w in name.split("-")) if ssm_app_prefix else ""
    merged_env = {**static_env, **env_overrides.get(env, {})}
    if ssm_app_prefix and "SSM_PREFIX" not in merged_env:
        merged_env["SSM_PREFIX"] = f"/{ssm_app_prefix}/{env.capitalize()}/{ssm_service_name}"

    # Queue-tier handover (DPE-629). This is atomic by design: the moment the
    # queue tier exists for an env, the API tier stops claiming runs in that
    # same deploy. There is no intermediate state where both execute runs, so
    # the queue tier's replica floor has to REPLACE the API tier's run capacity,
    # not supplement it — a floor that is too low is an immediate throughput
    # cut on cutover, not a gradual degradation.
    if queue_enabled:
        if queue_worker:
            # The queue tier does the executing, so it keeps the service's
            # declared N_JOBS_PER_WORKER (its per-pod concurrent-run slots).
            # SERVICE_NAME is overridden so its logs and metrics label
            # separately from the API tier — otherwise both tiers report under
            # one blended series and neither can be read on its own.
            merged_env["SERVICE_NAME"] = argo_app
        else:
            merged_env["N_JOBS_PER_WORKER"] = "0"

    env_block = (
        yaml.dump(merged_env, default_flow_style=False, allow_unicode=True).rstrip("\n")
        if merged_env else ""
    )

    # Compute resolution: per-env override beats base; fallback to default.
    compute = svc.get("compute", {})
    overrides = compute.get("overrides", {})

    def _compute_val(field: str, default: str) -> str:
        env_val = overrides.get(env, {}).get(field)
        if env_val is not None:
            return str(env_val)
        base_val = compute.get(field)
        if base_val is not None:
            return str(base_val)
        return default

    # Connection types in ci.yaml — both `db` and `langgraph` activate the
    # chart's pgbouncer + IAM-auth-refresh sidecar (it's a generic
    # capability, not LangGraph-specific). `langgraph` ALSO activates
    # LangGraph runtime behaviors (LangSmith tracing, OIDC env vars,
    # `/ok` liveness probe path, langgraph_api.server default command).
    # `db` is the lighter-weight option for services that only need
    # IAM-auth DB connection without the LangGraph runtime baggage
    # (e.g. okta-one's api service connecting to the middleware DB).
    has_db = "db" in connections or "langgraph" in connections
    has_langgraph = "langgraph" in connections
    has_peer_auth = has_langgraph

    # Per-service DB target resolution — identical pattern to the
    # migrations resolver. When ci.yaml's service entry has
    # `database: <key>`, look up the product's unified `databases:` map and
    # emit the per-env host/user/name. Otherwise fall back to the runtime DB
    # (the `runtime: true` entry). The chart's langgraph.* values then point
    # at the right DB target.
    db_host, db_name, db_user = _resolve_service_db_target(svc, product_entry, env)

    # AWS AppConfig feature flags (DPE-437). Names from the product's
    # `appconfig` block; environment = this AppSet env; per-service opt-in
    # from ci.yaml. Disabled (empty) when either the product block or the
    # service opt-in is absent.
    appconfig = _resolve_appconfig(svc, product_entry, env)

    # Namespace-scoped SecretStore migration (DPE-493). "SecretStore" for
    # products with a per-env store role in products.yaml, else the shared
    # "ClusterSecretStore". Threaded into the chart's secretStoreRef.kind.
    secretstore_kind = _resolve_secretstore_kind(product_entry, env)

    return {
        # Identity (from products.yaml + ci.yaml)
        "product": slug,
        "env": env,
        "name": name,
        "path": path,
        "ecr": ecr,
        "argoApp": argo_app,
        "namespace": namespace,
        "helmChart": helm_chart,
        # OCI chart version for this row's chart — consumed as the Application's
        # targetRevision so charts can be versioned independently of each other.
        "helmChartVersion": _CHART_VERSIONS.get(helm_chart, _DEFAULT_CHART_VERSION),
        # Argo CD Image Updater `allow-tags` for this row, rendered into the
        # Application's annotation by manages-{env}/services-appset.yaml.
        # Scoped to THIS service's componentTags (so an `agent-v*` ship cannot
        # move the api row) and derived from the same prefix list as the
        # versions.yaml/ECR bootstrap patterns — see _image_updater_allow_tags.
        # Queue rows deliberately pass the PARENT service name: both tiers run
        # one image, so they must accept an identical tag set or a scoped ship
        # moves one tier and leaves the other pinned (DPE-629 drift).
        "imageAllowTags": _image_updater_allow_tags(env, product_entry, name),
        "port": str(svc.get("port", 8080)),
        "hasIngress": "true" if has_ingress else "false",
        "ingressPassthrough": "true" if ingress_passthrough else "false",
        "subdomain": subdomain,
        "productPrimarySubdomain": public_subdomains[0] if public_subdomains else slug,

        # Per-product (no env split)
        "nodePool": str(product_entry.get("nodePool", "")),

        # Service config for THIS env (no Dev/Uat/Prod suffixes)
        "envBlock": env_block,
        "computeMinReplicas": (
            str(min_queue_replicas) if queue_worker else _compute_val("minReplicas", "1")
        ),
        "computeMaxReplicas": (
            str(max_queue_replicas) if queue_worker else _compute_val("maxReplicas", "10")
        ),
        "computeInstanceFamily": _compute_val("instance", ""),
        "rolloutSteps": _rollout_steps_yaml(svc, env),
        # Dedicated queue-worker tier (DPE-629). The AppSet branches on this
        # flag — NOT on a literal service name — to swap the container command
        # for the LangGraph queue entrypoint and reuse the parent service's
        # ServiceAccount. Emitted on every row so the AppSet can read it under
        # `goTemplateOptions: missingkey=error`.
        "isQueueWorker": "true" if queue_worker else "false",
        # Explicit ServiceAccount name. Empty for every normal service — the
        # chart falls back to its own `<name>-sa`, so rendering is unchanged.
        # The queue tier points at the PARENT service's SA instead of getting
        # its own: EKS Pod Identity associations are bound to a specific
        # ServiceAccount name and are provisioned by SRE outside this repo, so
        # a brand-new SA would have no association at all. That failure is
        # silent — the EC2NodeClass sets httpPutResponseHopLimit: 2, so IMDS
        # stays reachable and the AWS SDK quietly falls through to the node
        # instance role instead of erroring. Pods pass /ok, then every DB
        # IAM-token mint and Bedrock call fails with AccessDenied. Both tiers
        # run the same code and need exactly the same permissions, so sharing
        # the parent's identity is correct, not just convenient.
        "serviceAccountName": f"{parent_argo_app}-sa" if queue_worker else "",

        # Connection types — see comment above. `hasDb` is the broader
        # flag (pgbouncer + IAM auth); `hasLanggraph` is the narrower
        # superset (db connection PLUS LangGraph-runtime extras).
        "hasDb": "true" if has_db else "false",
        "hasLanggraph": "true" if has_langgraph else "false",
        "hasPeerAuthentication": "true" if has_peer_auth else "false",
        "resourceProfile": _resource_profile(svc, has_langgraph, env, overrides),
        # DB target — per-service when ci.yaml has `database:` set,
        # otherwise the product's runtime DB.
        "langgraphRdsHost": db_host,
        "langgraphRdsDbName": db_name,
        "langgraphRdsDbUser": db_user,
        # Optional per-service override for the chart's main container
        # command. Required for db-only services (no `langgraph` in
        # connections) since the chart's wait-for-pgbouncer wrapper
        # `exec`s this command — without it, the chart defaults to
        # `uvicorn langgraph_api.server:app` which doesn't exist on
        # non-LangGraph images.
        # Queue rows swap the API server for the LangGraph queue consumer. Set
        # here rather than branched in each env's AppSet so the three overlays
        # cannot drift on it.
        "serverCommand": _QUEUE_ENTRYPOINT if queue_worker else svc.get("serverCommand", ""),
        "redisSecretKey": _resolve_redis_secret_key(product_entry, env),
        # Bulk SM-blob-as-env-vars opt-in. When ci.yaml's service entry
        # sets `secretsEnvFromSm: true`, the chart's ExternalSecret pulls
        # every JSON property of the SM blob and the deployment dumps
        # them all as env vars (mirrors Studio's legacy
        # envFrom + manual K8s Secret pattern). Default false → existing
        # services keep the per-key `extraSecretKeys` model.
        "secretsEnvFromSm": "true" if svc.get("secretsEnvFromSm") else "false",
        # AWS AppConfig feature flags (DPE-437). Names come from products.yaml
        # `appconfig`; `appconfigEnabled` is the per-service opt-in gate. The
        # consuming chart (via the shared appconfig-agent library) renders the
        # sidecar only when appconfigEnabled=true. All empty/false when the
        # product has no `appconfig` block or the service didn't opt in.
        "appconfigEnabled": "true" if appconfig["enabled"] else "false",
        "appconfigApplication": appconfig["application"],
        "appconfigEnvironment": appconfig["environment"],
        "appconfigConfiguration": appconfig["configuration"],
        "appconfigRegion": appconfig["region"],
        # Namespace-scoped SecretStore kind (DPE-493). Consumed by the services
        # AppSet as secretStoreRef.kind. "SecretStore" only when the product has
        # a namespace store role for this env; else "ClusterSecretStore".
        "secretStoreKind": secretstore_kind,
        # Istio AuthZ prefix for sandbox PR namespaces calling the dev agent.
        # Empty unless dev + acceptsSandboxIngress + langgraph connection.
        "sandboxIngressNamespacePrefix": _resolve_sandbox_ingress_namespace_prefix(
            product_entry, env, has_langgraph
        ),
    }


async def _fetch_all_products_params(
    env: str, ci_ref_override: str | None = None
) -> list[dict]:
    """Products mode: enumerate every product in products.yaml and return one
    row per (product × deployable-service) for the given env.

    Per-product ciRef is resolved by `_resolve_product_ci_ref` (pipeline pin
    in /etc/ci-refs/<env>:<slug> → products.yaml primaryBranch → platform
    default). `ci_ref_override` is preserved as a manual override for
    testing/migration but should never be set in normal operation — the
    AppSet's plugin generator no longer carries a global ciRef parameter.

    Skips:
      - Products without a `repo` field (malformed entries)
      - Products whose ci.yaml is missing on the resolved ref (logged + skipped)
      - Services with type != service|server (job types are one-shot tasks,
        not part of standard deploy)

    Cache key includes env so that `uat:okta-one`-pinned ciRef and
    `prod:okta-one`-pinned ciRef don't collide. Override is also included
    for backwards compat with any caller still passing it.
    """
    cache_key = f"products:{env}:{ci_ref_override or 'auto'}"
    now = datetime.now(tz=timezone.utc)
    entry = _params_cache.get(cache_key)
    if entry is not None and entry["expires_at"] > now:
        return entry["params"]

    try:
        return await _fetch_all_products_params_uncached(
            env, ci_ref_override=ci_ref_override, cache_key=cache_key, now=now
        )
    except httpx.HTTPStatusError as exc:
        if entry is not None and exc.response.status_code in _GITHUB_RETRYABLE_STATUS:
            log.warning(
                "GitHub %s in products mode for %s; serving stale cached params",
                exc.response.status_code,
                cache_key,
            )
            return entry["params"]
        raise
    except (httpx.TransportError, httpx.TimeoutException) as exc:
        if entry is not None:
            log.warning(
                "GitHub transport error in products mode for %s (%s); serving stale cached params",
                cache_key,
                exc,
            )
            return entry["params"]
        raise


async def _fetch_all_products_params_uncached(
    env: str,
    ci_ref_override: str | None,
    cache_key: str,
    now: datetime,
) -> list[dict]:
    token = await _get_installation_token()
    registry = await _fetch_products_registry()
    versions_pins = await _fetch_versions_pins()

    all_params: list[dict] = []
    for slug, product_entry in registry.items():
        repo = product_entry.get("repo")
        if not repo:
            log.warning("Skipping product %r — missing required `repo:` field", slug)
            continue

        # ci_ref_override (legacy, rare) wins for testing/migration. Otherwise
        # consult the per-product pin map, then products.yaml primaryBranch,
        # then platform default — see _resolve_product_ci_ref docstring.
        ci_ref = (
            ci_ref_override
            or _resolve_product_ci_ref(env, slug, product_entry)
        )

        primary_path, fallback_path = _resolve_ci_paths(product_entry)
        content = await _fetch_ci_yaml(token, ci_ref, primary_path, repo=repo)
        if content is None and primary_path != fallback_path:
            content = await _fetch_ci_yaml(token, ci_ref, fallback_path, repo=repo)
        if content is None:
            log.warning(
                "Skipping product %r — ci.yaml not found at %s/%s on ref %r",
                slug, repo, primary_path, ci_ref,
            )
            continue

        manifest = yaml.safe_load(content) or {}
        for svc in manifest.get("services", []):
            if svc.get("type") not in ("service", "server"):
                # Skips job types (one-shot tasks, not part of standard
                # deploy).
                continue
            all_params.append(_build_service_params_for_env(
                svc, env=env, product_entry=product_entry, manifest=manifest,
                versions_pins=versions_pins,
            ))
            # Companion queue-worker tier (DPE-629), synthesized here and never
            # declared in ci.yaml. Opting in is two fields on the existing
            # service entry (compute.minQueueReplicas / maxQueueReplicas) — no
            # second service entry, no second Dockerfile, no second ECR repo.
            # Emitted only for the envs where the queue is actually enabled, so
            # every other env and product is untouched.
            if _queue_replicas(svc, env)[0] > 0:
                all_params.append(_build_service_params_for_env(
                    svc, env=env, product_entry=product_entry, manifest=manifest,
                    versions_pins=versions_pins, queue_worker=True,
                ))

    await _fill_bootstrap_image_tags(all_params, versions_pins, registry, env)

    log.info(
        "Products mode: built %d service rows across %d products for env=%r",
        len(all_params), len(registry), env,
    )
    _params_cache[cache_key] = {
        "params": all_params,
        "expires_at": now + timedelta(seconds=CACHE_TTL),
    }
    return all_params


def _resolve_migration_db_target(
    db_spec: dict,
    product_entry: dict,
    env: str,
    default_sa: str,
) -> tuple[str, str, str, str, str]:
    """Resolve (host, dbName, dbUser, serviceAccountName, alembicSection)
    for ONE logical DB of a migration Job.

    `db_spec` is a single DB descriptor — either an element of a `type: job`
    service's `databases:` list, or (legacy fallback) the `type: job`
    service dict itself. Either way it MAY carry a `database: <key>` field
    naming an entry in the product's unified `databases:` map.

    All DBs are peers — there is no privileged "primary". Resolution rules
    (against `_resolve_product_databases`):
      db_spec.database == <key> AND databases[<key>] exists
        → that entry's host{Env}/name/user; its serviceAccountName if set,
          else default SA. alembicSection = <key>  (chart runs `alembic
          --name <key> upgrade head` against the [<key>] section in the
          product's alembic.ini — single-ini multi-section pattern,
          https://learningtotest.com/2021/06/17/managing-alembic-migrations-with-a-single-alembic-ini-env-py/).
          Every DB — including the runtime one — runs via `--name`; there is
          no unnamed default section.
      db_spec.database == None  (back-compat for entries that predate the
          symmetric model)
        → the runtime DB (the `runtime: true` entry), default SA,
          alembicSection = ""  (chart runs plain `alembic upgrade head`
          against the [alembic] default section). New entries should always
          name an explicit `database:` key.
      db_spec.database == <key> AND databases[<key>] is missing
        → log warning, fall back to the runtime DB + empty alembicSection.
          Failing here would zero out the entire migrations rowset (the
          AppSet plugin throws on exception), so we degrade gracefully and
          flag it loudly in the log.
    """
    dbs = _resolve_product_databases(product_entry)
    db_key = (db_spec.get("database") or "").strip()

    if not db_key:
        rt = _runtime_db_spec(product_entry)
        return (
            rt.get(f"host{env.capitalize()}", ""),
            rt.get("name", ""),
            rt.get("user", ""),
            rt.get("serviceAccountName") or default_sa,
            "",  # no key → plain `alembic upgrade head` (back-compat)
        )

    spec = dbs.get(db_key)
    if spec is None:
        log.warning(
            "Product %r migration db-spec references database=%r but "
            "products.yaml has no databases.%s — falling back to the runtime DB",
            product_entry.get("slug"), db_key, db_key,
        )
        rt = _runtime_db_spec(product_entry)
        return (
            rt.get(f"host{env.capitalize()}", ""),
            rt.get("name", ""),
            rt.get("user", ""),
            rt.get("serviceAccountName") or default_sa,
            "",
        )

    return (
        spec.get(f"host{env.capitalize()}", ""),
        spec.get("name", ""),
        spec.get("user", ""),
        spec.get("serviceAccountName") or default_sa,
        # alembicSection = the databases key. Convention: the product's
        # alembic.ini has a section [<key>] with its own version_locations.
        db_key,
    )


def _migration_db_specs(svc: dict) -> list[tuple[dict, str]]:
    """Return (db_spec, suffix) pairs for one `type: job` service.

    A migrations service entry in cicd/ci.yaml carries a `databases:` list
    (one element per logical DB). Each element may set `name` (job-name
    suffix) and `database` (key in the product's unified `databases:` map;
    omitted = the runtime DB). For list elements the suffix is
    `name` ?? `database` ?? "primary".

    Legacy fallback: an entry with no `databases:` list is treated as a
    single DB descriptor — the service dict itself (its `database:` field,
    if any). For the legacy shape the suffix is `database` ?? service
    `name` ?? "primary" (preferring the DB key so a `middleware-migrations`
    entry yields the clean suffix `middleware`). This keeps a product's
    existing one-`type:job`-per-DB ci.yaml working while collapsing into the
    single per-product Application.

    `suffix` is the per-DB Job-name suffix (Job = `<release>-<suffix>`) and
    must be unique within a product's migration Application.
    """
    dbs = svc.get("databases")
    if isinstance(dbs, list) and dbs:
        return [
            (el, el.get("name") or el.get("database") or "primary")
            for el in dbs
        ]
    return [(svc, svc.get("database") or svc.get("name") or "primary")]


async def _fetch_all_products_migration_params(
    env: str, ci_ref_override: str | None = None
) -> list[dict]:
    """Migrations mode: return ONE row per product (with migrations) for env.

    Used by the generic manages-{env}/migrations-appset.yaml ApplicationSets,
    which generate a single `{slug}-db-migrations` Application per product via
    the migration-job chart. That chart renders one Job per logical DB from
    the `databasesYaml` list this function serializes. Adding a product with
    migrations = add a `type: job` entry to its ci.yaml; no changes to the
    ApplicationSet or this file needed.

    DB target: each migration Job uses RDS IAM auth (no static SM secret) and
    runs in <10 min so a single one-shot token (no refresh) is sufficient.

    The product's logical DBs are gathered from EVERY `type: job` service in
    its ci.yaml:
      - A service with a `databases:` list contributes one DB per element
        (the preferred shape: one migrations entry, N databases).
      - A service with no `databases:` list contributes a single DB via the
        legacy `database:` field (back-compat for products that still list
        one `type: job` per DB — those collapse into the single
        `{slug}-db-migrations` Application automatically).
    Each DB carries its own host/user/name/SA/alembicSection so the chart's
    Jobs can target different logical DBs (or different clusters, e.g. UDP
    RAG) without interfering. See `_resolve_migration_db_target`.

    Image model: one shared image per product migrations Application (one
    Image Updater applicationRef). The `ecr` is taken from the first
    `type: job` service; a divergent `ecr` on a second service is logged and
    ignored (shared-image assumption).
    """
    cache_key = f"migrations:{env}:{ci_ref_override or 'auto'}"
    now = datetime.now(tz=timezone.utc)
    entry = _params_cache.get(cache_key)
    if entry is not None and entry["expires_at"] > now:
        return entry["params"]

    try:
        return await _fetch_all_products_migration_params_uncached(
            env, ci_ref_override=ci_ref_override, cache_key=cache_key, now=now
        )
    except httpx.HTTPStatusError as exc:
        if entry is not None and exc.response.status_code in _GITHUB_RETRYABLE_STATUS:
            log.warning(
                "GitHub %s in migrations mode for %s; serving stale cached params",
                exc.response.status_code,
                cache_key,
            )
            return entry["params"]
        raise
    except (httpx.TransportError, httpx.TimeoutException) as exc:
        if entry is not None:
            log.warning(
                "GitHub transport error in migrations mode for %s (%s); serving stale cached params",
                cache_key,
                exc,
            )
            return entry["params"]
        raise


async def _fetch_all_products_migration_params_uncached(
    env: str,
    ci_ref_override: str | None,
    cache_key: str,
    now: datetime,
) -> list[dict]:
    token = await _get_installation_token()
    registry = await _fetch_products_registry()

    all_params: list[dict] = []
    for slug, product_entry in registry.items():
        repo = product_entry.get("repo")
        if not repo:
            continue

        # Per-product ciRef pin — services + migrations modes share the
        # same map, so a UAT promotion of okta-one pins both the services
        # AppSet and the migrations AppSet to the same ref for that product.
        ci_ref = (
            ci_ref_override
            or _resolve_product_ci_ref(env, slug, product_entry)
        )
        primary_path, fallback_path = _resolve_ci_paths(product_entry)
        content = await _fetch_ci_yaml(token, ci_ref, primary_path, repo=repo)
        if content is None and primary_path != fallback_path:
            content = await _fetch_ci_yaml(token, ci_ref, fallback_path, repo=repo)
        if content is None:
            continue

        manifest = yaml.safe_load(content) or {}
        manifest_ns = manifest.get("namespace")
        namespace = manifest_ns or product_entry.get("namespace") or slug

        # Default ServiceAccount for the migration Jobs: the product's agent
        # service SA (its Pod Identity grants rds-db:connect on the runtime
        # DB user). Convention {slug}-agent-sa; override per product via
        # products.yaml `langgraphServiceAccountName`, or per DB via the
        # `databases:` map's per-entry serviceAccountName.
        sa_name = product_entry.get("langgraphServiceAccountName") or f"{slug}-agent-sa"

        # NodePool comes from products.yaml so the migration Jobs land on the
        # same Karpenter pool as the product's runtime services. Default
        # `agents-platform` (the shared internal-platform pool) — products on a
        # dedicated tier override via products.yaml `nodePool`.
        node_pool = product_entry.get("nodePool", "agents-platform")

        databases: list[dict] = []
        ecr: str | None = None
        for svc in manifest.get("services", []):
            if svc.get("type") != "job":
                continue
            svc_ecr = svc.get("ecr", f"{slug}/{svc['name']}")
            if ecr is None:
                ecr = svc_ecr
            elif svc_ecr != ecr:
                log.warning(
                    "Product %r migrations: type:job service %r has ecr=%r "
                    "differing from %r — using %r (shared-image assumption)",
                    slug, svc.get("name"), svc_ecr, ecr, ecr,
                )
            for db_spec, suffix in _migration_db_specs(svc):
                (
                    rds_host,
                    rds_db_name,
                    rds_db_user,
                    sa_for_db,
                    alembic_section,
                ) = _resolve_migration_db_target(
                    db_spec, product_entry, env, default_sa=sa_name,
                )
                databases.append({
                    "suffix":             suffix,
                    "rdsHost":            rds_host,
                    "rdsDbName":          rds_db_name,
                    "rdsDbUser":          rds_db_user,
                    "alembicSection":     alembic_section,
                    "serviceAccountName": sa_for_db,
                })

        # No type:job services → no migrations Application for this product.
        if not databases:
            continue

        all_params.append({
            "product":   slug,
            "env":       env,
            "argoApp":   f"{slug}-db-migrations",
            "namespace": namespace,
            "ecr":       ecr,
            "nodePool":  node_pool,
            # Image Updater `allow-tags` for the migrations image. UNION of every
            # componentTags prefix plus bare `v*` (all_component_scopes=True) —
            # unlike a service row, which is scoped to its own prefix.
            #
            # Why: DPE-654 made `type: job` services exempt from the deploy
            # pipeline's services-scope filter, because dropping them let a
            # scoped release ship new application code against the OLD schema.
            # A migration is therefore built and crane-tagged on `api-v*`,
            # `agent-v*`, `ui-v*` AND bare `v*`. A narrower pattern means Image
            # Updater never stamps the scoped tag, wait-for-migrations times out
            # and syncs anyway, and the PreSync Job runs the PREVIOUS release's
            # migration — green pipeline, wrong schema version.
            "imageAllowTags": _image_updater_allow_tags(
                env, product_entry, service_name=None, all_component_scopes=True
            ),
            # Serialized list the migration-job chart ranges over to render
            # one Job per logical DB. Injected into the ApplicationSet's helm
            # values block via `{{ .databasesYaml | nindent N }}`.
            "databasesYaml": yaml.dump(
                databases, default_flow_style=False, sort_keys=False
            ).rstrip("\n"),
        })

    log.info(
        "Migrations mode: %d product rows for env=%r", len(all_params), env
    )
    _params_cache[cache_key] = {"params": all_params, "expires_at": now + timedelta(seconds=CACHE_TTL)}
    return all_params


async def _fetch_params(ci_ref: str, product: str | None = None) -> list[dict]:
    """Fetch ci.yaml at the given git ref and build parameter list.

    product=None: legacy mode — fetches from REPO env var, returns ai-agents-* prefix.
    product="<slug>": product mode — looks up repo from products.yaml, returns
                      <slug>-* prefix; ci.yaml's top-level namespace overrides slug.

    Results are cached per-(product, ref) for CACHE_TTL seconds so dev (main),
    UAT (rc tag), and prod (release tag) each maintain independent caches per
    product.
    """
    cache_key = f"{product or 'legacy'}:{ci_ref}"
    now = datetime.now(tz=timezone.utc)
    entry = _params_cache.get(cache_key)
    if entry is not None and entry["expires_at"] > now:
        return entry["params"]

    try:
        return await _fetch_params_uncached(
            ci_ref, product=product, cache_key=cache_key, now=now
        )
    except httpx.HTTPStatusError as exc:
        # Prefer last-known-good params over failing the ApplicationSet on a
        # transient GitHub outage (same failure mode as external ai-platform-apps).
        if entry is not None and exc.response.status_code in _GITHUB_RETRYABLE_STATUS:
            log.warning(
                "GitHub %s fetching ci.yaml for %s; serving stale cached params",
                exc.response.status_code,
                cache_key,
            )
            return entry["params"]
        raise
    except (httpx.TransportError, httpx.TimeoutException) as exc:
        if entry is not None:
            log.warning(
                "GitHub transport error fetching ci.yaml for %s (%s); serving stale cached params",
                cache_key,
                exc,
            )
            return entry["params"]
        raise


async def _fetch_params_uncached(
    ci_ref: str,
    product: str | None,
    cache_key: str,
    now: datetime,
) -> list[dict]:
    token = await _get_installation_token()

    if product is None:
        # Legacy mode: REPO env var, no product context.
        repo = REPO
        product_entry = None
    else:
        registry = await _fetch_products_registry()
        product_entry = registry.get(product)
        if product_entry is None:
            raise ValueError(
                f"product {product!r} not found in registry. "
                f"Available: {sorted(registry.keys())}"
            )
        repo = product_entry["repo"]

    primary_path, fallback_path = _resolve_ci_paths(product_entry)
    content = await _fetch_ci_yaml(token, ci_ref, primary_path, repo=repo)
    if content is None and primary_path != fallback_path:
        log.info(
            "%s not found on %r in %s, trying %s fallback",
            primary_path,
            ci_ref,
            repo,
            fallback_path,
        )
        content = await _fetch_ci_yaml(token, ci_ref, fallback_path, repo=repo)
    if content is None:
        raise ValueError(
            f"ci.yaml not found at {primary_path!r} (or {fallback_path!r}) "
            f"on {ci_ref!r} in {repo}"
        )

    manifest = yaml.safe_load(content) or {}
    params = [
        _build_service_params(svc, product_entry=product_entry, manifest=manifest)
        for svc in manifest.get("services", [])
        # Accept both new ("service") and legacy ("server") type values.
        if svc.get("type") in ("service", "server")
    ]

    log.info(
        "Fetched %d services from %s/%s at ref %r (mode=%s)",
        len(params),
        repo,
        FILE_PATH,
        ci_ref,
        "product:" + product if product else "legacy",
    )
    _params_cache[cache_key] = {"params": params, "expires_at": now + timedelta(seconds=CACHE_TTL)}
    return params


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


def _get_ci_ref(body: dict) -> str:
    """Extract ciRef from plugin input.parameters, falling back to PRIMARY_BRANCH.

    The ApplicationSet controller sends input.parameters from the plugin ConfigMap
    in the POST body as: {"input": {"parameters": {"ciRef": "<ref>"}}}
    """
    return (
        body.get("input", {}).get("parameters", {}).get("ciRef")
        or PRIMARY_BRANCH
    )


def _get_product(body: dict) -> str | None:
    """Extract product slug from plugin input.parameters. None = legacy or
    products-mode (depending on whether `env` is also set).

    Per-product AppSets pass requestParameters: {product: <slug>} which the
    ApplicationSet controller forwards as input.parameters.product.
    """
    return body.get("input", {}).get("parameters", {}).get("product") or None


def _get_env(body: dict) -> str | None:
    """Extract env from input.parameters. None = no env mode.

    Internal's products-services AppSets pass {env: <dev|uat|prod>} (no
    product) to invoke products mode, which enumerates ALL products' services
    for that env. See _fetch_all_products_params.
    """
    return body.get("input", {}).get("parameters", {}).get("env") or None


@app.post("/sandbox/api/v1/getparams.execute")
async def get_sandbox_params(request: Request) -> JSONResponse:
    """Sandbox endpoint: returns a single parameter set aggregating envBlockDev
    for all services, keyed as <camelName>EnvBlockDev (e.g. mcpServerEnvBlockDev).
    Used by the sandbox ApplicationSet Matrix(pullRequest × plugin) generator so
    that one Application per PR inherits all env vars from ci.yaml automatically.

    The appset-plugin-sandbox ConfigMap sets baseUrl to .../sandbox, so the
    ApplicationSet controller calls {baseUrl}/api/v1/getparams.execute which
    resolves to this endpoint path.

    In addition to envBlockDev, the following per-service fields are aggregated:
      <camel>Port      — container port (e.g. apiPort: "8001")
      <camel>HelmChart — Helm chart name (e.g. idgwHelmChart: "generic-service")

    Honors the same product/legacy mode dispatch as the main endpoint.
    """
    auth = request.headers.get("Authorization", "")
    if auth != f"Bearer {PLUGIN_TOKEN}":
        raise HTTPException(status_code=403, detail="Forbidden")

    body = await request.json()
    ci_ref = _get_ci_ref(body)
    product = _get_product(body)

    try:
        params = await _fetch_params(ci_ref, product=product)
    except httpx.HTTPStatusError as exc:
        log.error("GitHub API error fetching ci.yaml: %s", exc)
        raise HTTPException(status_code=502, detail=f"GitHub API error: {exc.response.status_code}")
    except Exception as exc:  # noqa: BLE001
        log.error("Unexpected error fetching ci.yaml: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to fetch service list")

    # Aggregate per-service envBlockDev and port into a single parameter set.
    # Keys: camelCase service name + "EnvBlockDev" / "Port"
    # (e.g. "mcp-server" → "mcpServerEnvBlockDev", "mcpServerPort").
    aggregated: dict[str, str] = {}
    for svc_params in params:
        name = svc_params["name"]
        # camelCase: first word lowercase, subsequent words capitalised.
        words = name.split("-")
        camel = words[0] + "".join(w.capitalize() for w in words[1:])
        aggregated[f"{camel}EnvBlockDev"] = svc_params.get("envBlockDev", "")
        aggregated[f"{camel}Port"] = svc_params.get("port", "")
        aggregated[f"{camel}HelmChart"] = svc_params.get("helmChart", "ai-agent")

    return JSONResponse({"output": {"parameters": [aggregated]}})


@app.post("/api/v1/getparams.execute")
async def get_params(request: Request) -> JSONResponse:
    """ApplicationSet plugin generator endpoint.

    Dispatch order (most specific first):
      1. env set, product unset      → products mode
                                        (all products' services for the env)
      2. product set                 → single-product mode
                                        (one product's services with all-env triples)
      3. neither                     → legacy mode (REPO env var, ai-agents-*)
    """
    auth = request.headers.get("Authorization", "")
    if auth != f"Bearer {PLUGIN_TOKEN}":
        raise HTTPException(status_code=403, detail="Forbidden")

    body = await request.json()
    env = _get_env(body)
    product = _get_product(body)
    ci_ref_param = body.get("input", {}).get("parameters", {}).get("ciRef") or None

    try:
        if env and not product:
            # Products mode: env-scoped, all products.
            params = await _fetch_all_products_params(
                env=env, ci_ref_override=ci_ref_param,
            )
        else:
            # Legacy / single-product mode (backward compat with external).
            ci_ref = ci_ref_param or PRIMARY_BRANCH
            params = await _fetch_params(ci_ref, product=product)
    except httpx.HTTPStatusError as exc:
        log.error("GitHub API error fetching ci.yaml: %s", exc)
        raise HTTPException(status_code=502, detail=f"GitHub API error: {exc.response.status_code}")
    except Exception as exc:  # noqa: BLE001
        log.error("Unexpected error fetching ci.yaml: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to fetch service list")

    return JSONResponse({"output": {"parameters": params}})


@app.post("/migrations/api/v1/getparams.execute")
async def get_migration_params(request: Request) -> JSONResponse:
    """Migrations ApplicationSet endpoint — one row per product with migrations.

    Returns one parameter row per product that has any `type: job` service in
    its ci.yaml. Each row drives a single `{slug}-db-migrations` Application
    whose migration-job chart renders one Job per logical DB (serialized in
    the row's `databasesYaml`). Used by the generic
    manages-{env}/migrations-appset.yaml files. No product name in the
    ApplicationSet filename — adding migrations to a new product is purely a
    ci.yaml change (a `type: job` entry with a `databases:` list), no platform
    YAML edits needed.
    """
    auth = request.headers.get("Authorization", "")
    if auth != f"Bearer {PLUGIN_TOKEN}":
        raise HTTPException(status_code=403, detail="Forbidden")

    body = await request.json()
    env = _get_env(body)
    if not env:
        raise HTTPException(status_code=400, detail="input.parameters.env is required")
    ci_ref_param = body.get("input", {}).get("parameters", {}).get("ciRef") or None

    try:
        params = await _fetch_all_products_migration_params(env=env, ci_ref_override=ci_ref_param)
    except httpx.HTTPStatusError as exc:
        log.error("GitHub API error fetching migration params: %s", exc)
        raise HTTPException(status_code=502, detail=f"GitHub API error: {exc.response.status_code}")
    except Exception as exc:  # noqa: BLE001
        log.error("Unexpected error: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to fetch migration list")

    return JSONResponse({"output": {"parameters": params}})

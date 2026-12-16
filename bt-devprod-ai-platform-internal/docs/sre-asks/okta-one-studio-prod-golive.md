# SRE ask: okta-one-studio prod go-live prerequisites

**Tracking:** DPE-687 (DevProd readiness review) / DPE-326 (parent epic) — SRE sub-ticket TBD
**Status:** Ask 1 complete (verified 2026-09-29). Asks 2–3 still open (OIDC + UDP FGA secret values). CD plumbing re-enabled in PR #153; first `studio-v*` prod tag waits on Ask 2.
**Severity:** Remaining blockers are secret values, not IAM.
**Envs affected:** prod only (`334360387253`, `us-west-2`). dev + uat are live and healthy.

## Context

Okta One Studio (`okta-one-studio`: `studio-api` + `studio-web`) runs healthy in dev and
UAT. We are now planning the prod go-live. A full prod-vs-lower-env comparison found that
**most prod infrastructure is already provisioned** — ECR repos, Secrets Manager paths and
KMS, the ESO role and its scoping, EKS Pod Identity for both service accounts, Route53
records for both hostnames, the `*.one.atko.ai` ACM cert, the Splunk index annotation, and
AppConfig are all in place and match UAT.

This ask covers only the genuine gaps that need SRE. Items DevProd owns (building prod
images, enabling the Image Updater and release-tag Sensor) are tracked on DPE-687.
Sensor + ImageUpdater re-enable landed in PR #153; cutting the first prod tag is still
gated on Ask 2 OIDC keys being written to SM.

## Ask 1 — Two missing Secrets Manager grants on the Studio API prod role

**Status: complete (verified 2026-09-29).** `okta-one-AgentAppPolicy-prod` now grants:

- `okta-one/prod/studio-agent-workload-key*`
- `ai-platform-internal/prod/udp-rag/database*`
- `ai-platform-internal/prod/okta-one-studio/api*` (separate SM-read ask, also landed)

PIA is unchanged: `okta-one-studio-api-sa` → `okta-one-AgentApp-prod`
(`a-7gwdvdjxr4hydiybr`). KMS decrypt on `371238a7-02e9-4c07-ac2b-84086e8bae00` was
already present. This is no longer a CD gate.

## Ask 2 — Prod Okta application (OIDC) for Studio

Studio's prod secrets exist but are only partly populated versus UAT: `studio-api` has
**9 of 26** values, `studio-web` has **4 of 7**.

The blocking subset is authentication. `studio-web` is missing `OKTA_CLIENT_ID`,
`OKTA_CLIENT_SECRET`, `OKTA_ISSUER` outright — as populated today **no user could sign in
to Studio in prod**. `studio-api` is missing the corresponding `OKTA_ISSUER`,
`OKTA_ISSUER_V2`, `OKTA_AUDIENCE`, `OKTA_AUDIENCE_V2`, `OKTA_CLIENT_ID`,
`OKTA_DIRECTORY_CLIENT_ID`, `OKTA_DIRECTORY_PRIVATE_KEY_JWK` and
`OKTA_AGENT_WORKLOAD_SECRET`.

**Org decision (2026-09-24):** prod Studio authenticates against **`okta.okta.com`**, same
as live okta-one prod `OKTA_DOMAIN`. `Studio/cicd/ci.yaml` prod `OKTA_ORG_URL` is still
`https://ooo-ai.oktapreview.com` and must be flipped to `https://okta.okta.com` in the
product repo. Prod Okta apps still need to be registered there, with:

- redirect / sign-in URIs for `https://studio.one.atko.ai`
- audience matching prod (`OKTA_AUDIENCE_V2` is env-specific — UAT uses
  `http://studio.one.uat.atko.ai/`)
- a directory-read app + JWK for `OKTA_DIRECTORY_CLIENT_ID` /
  `OKTA_DIRECTORY_PRIVATE_KEY_JWK` (UAT scope: `okta.users.read`)

DevProd will write the resulting values into
`ai-platform-internal/prod/okta-one-studio/{api,web}` once provided. We do not need SRE to
populate the secrets themselves.

## Ask 3 — Prod OpenFGA store for Studio

`studio-api` is missing `UDP_FGA_API_URL`, `UDP_FGA_CLIENT_ID`, `UDP_FGA_CLIENT_SECRET`
and `UDP_FGA_STORE_ID` in prod. UAT points at the hosted FGA service
(`https://api.us1.fga.dev`) with a dedicated store ID and client credentials.

Please confirm whether prod should use the same hosted FGA service with a **separate prod
store**, or the in-cluster OpenFGA already running in the prod cluster (the prod manifest
sets `FGA_API_URL: http://openfga.openfga.svc.cluster.local:8080` and
`FGA_ENABLED: 'true'`, so prod may be intended to use in-cluster only). If hosted, we need
a prod store plus client credentials.

## Not needed from SRE — for completeness

The following were checked and are **already correct in prod**; please do not spend time
on them:

- ECR: all four repos exist (`okta-one-studio/{api,web,api-cache,web-cache}`), plus
  `pgbouncer:v1.25.1-p0` and `v1.25.2-p0`.
- Secrets Manager paths for api + web exist, KMS key consistent.
- ESO: `platform-pipeline-eso-okta-one-studio-prod` + inline policy correctly scoped to
  `ai-platform-internal/prod/okta-one-studio/*`.
- EKS Pod Identity: both associations present and structurally identical to dev/UAT
  (`okta-one-studio-api-sa` → `okta-one-AgentApp-prod`, `okta-one-studio-web-sa` →
  `okta-one-StudioWebApp-prod`).
- DNS: `studio.one.atko.ai` and `studio-api.one.atko.ai` both A-alias to the prod internal
  ALB and resolve.
- ACM: `*.one.atko.ai` ISSUED, covers both hostnames.
- Splunk: namespace already annotated `splunk.com/index: tdi-ai-okta-one-studio-prod`.
  (Note: the `products.yaml` comment claiming this index still needs creating is stale.
  Only HEC authorization for the index is worth a confirmation.)
- AppConfig: prod application `okta-one-studio` (`d3a4vgc`) exists and is granted in both
  the StudioWebApp and AgentApp policies.
- Shared deps all Synced/Healthy in prod: OpenFGA, Aurora `okta-one-prod` (Studio shares
  it and owns no migrations), the udp-rag stack, istio-ingress.

## Values DevProd can self-serve once Asks 1-3 land

Recording these so they are not mistaken for SRE work. The remaining non-auth prod values
are derivable from existing prod infrastructure and DevProd will populate them:

| Key | Prod value |
|---|---|
| `RAG_DB_HOST` | `udp-rag-prod.cluster-cj0yaqwqkmuj.us-west-2.rds.amazonaws.com` |
| `RAG_DB_NAME` | `rag` |
| `RAG_DB_PORT` | `5432` |
| `RAG_DB_SECRET_NAME` | `ai-platform-internal/prod/udp-rag/database` |
| `OPENSEARCH_HOST` | `vpc-udp-rag-prod-t5mmrpwxybolfxrl3iffwkndju.us-west-2.es.amazonaws.com:443` |

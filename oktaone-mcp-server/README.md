# oktaone-mcp-server

Monorepo for all Okta One MCP services. This repo owns **service source code only**.
Build and deploy are owned by `bt-devprod-ai-platform-internal` (ArgoCD + Argo Rollouts,
Istio mesh, EKS). There is no Makefile, no local Helm chart, and no GH Actions build
workflow here — those were removed as legacy leftovers from an earlier ECS/`dev-rag-eks`
prototype (account `050752611625`) that has since been decommissioned.

## Services

| Service | Path | ECR repo | Status |
|---|---|---|---|
| retrieval | `services/retrieval` | `udp-rag/retrieval` | live (`udp-rag-retrieval` Application) |
| kendra | `services/kendra` | `udp-rag/mcp-kendra` | pending — retiring Kendra, hold until decommission decision |
| kendra-v2 | `services/kendra-v2` | `udp-rag/mcp-kendra-v2` | pending — retiring Kendra, hold until decommission decision |
| servicenow | `services/servicenow` | `udp-rag/mcp-servicenow` | pending — post-GA, code not up to date |
| workday | `services/workday` | `udp-rag/mcp-workday` | pending — post-GA, code not up to date |
| websearch | `services/websearch` | `udp-rag/mcp-websearch` | pending — not in use, Tavily may replace |

"Pending" services have a disabled (commented-out) ArgoCD `Application` block waiting in
`bt-devprod-ai-platform-internal` — enabling one is a platform-repo change, not a change here.

## What this repo owns

`cicd/ci.yaml` is the single source of truth the platform's build pipeline reads to know
what to build from this repo:

```yaml
services:
  - name: <service>
    path: services/<service>
    type: service
    ecr: udp-rag/<ecr-repo-name>
```

Pushing to this repo's default branch triggers the platform pipeline, which builds each
listed service's `Dockerfile` and pushes a SHA-tagged image to the corresponding ECR repo
(ECR account `814562774165` for dev/uat, `334360387253` for prod). ArgoCD Image Updater
picks up the new tag from there — no local `docker build`/`push` step is needed.

There is also a separate, standard GitHub Actions workflow at
`.github/workflows/run-tests-retrieval.yml` that runs `retrieval`'s test suite on PRs —
that's ordinary CI, unrelated to build/deploy, and stays as-is.

## Adding a new service

1. Add `services/<name>/` with a `Dockerfile` and the MCP server source (`FastMCP`, same
   shape as the existing services — copy one as a starting point).
2. Add an entry for it to `cicd/ci.yaml`.
3. Confirm the ECR repo (`udp-rag/<name>`) has been created in both the dev/uat account
   (`814562774165`) and, if promoting to prod, the prod account (`334360387253`) — this is
   an SRE ask, not something this repo can do.
4. Everything after that — the ArgoCD `Application` block, Pod Identity Association,
   Secrets Manager entry, Image Updater CR entry, network policy for consumer namespaces —
   lives in `bt-devprod-ai-platform-internal`. Follow
   `docs/playbooks/udp-rag-new-service-onboarding.md` (Path B) in that repo; it is a
   different PR in a different repo, typically reviewed alongside SRE.
5. Use the `/add-mcp-service` or `/create-mcp-server` Claude skill in this repo for step 1–2
   only — they do not (and should not) touch the platform repo.

## Local development

Run a service directly for local iteration:

```bash
cd services/<name>
pip install -r requirements.txt
python -m src.mcp_server.server
```

There is no `make build`/`make deploy` — those targeted the decommissioned `dev-rag-eks`
cluster and no longer apply.

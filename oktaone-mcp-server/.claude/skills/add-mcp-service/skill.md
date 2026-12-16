---
name: add-mcp-service
description: Wire an existing Python MCP codebase into oktaone-mcp-server — copies source and registers it in cicd/ci.yaml so the platform build pipeline picks it up. Does not touch deploy/infra — that's a separate bt-devprod-ai-platform-internal change.
allowed-tools: Bash(cp *) Bash(rsync *) Bash(mkdir *) Bash(ls *) Bash(find *) Bash(cat *) Bash(git *) Read Write Edit
---

Wire an existing Python MCP codebase into `~/repo/oktaone-mcp-server`.

This repo owns service source + `cicd/ci.yaml` only. There is no local Helm chart, no
Makefile, and no GH Actions build workflow — build is handled by the platform pipeline in
`bt-devprod-ai-platform-internal`, which reads `cicd/ci.yaml` from this repo. This skill
does NOT create the ArgoCD Application, Pod Identity Association, or Secrets Manager entry
— those live in that other repo and are typically an SRE-involved PR (see
`docs/playbooks/udp-rag-new-service-onboarding.md` there).

## What this skill does

1. Asks the user for: **service name**, **source path**, **ECR repo name**
2. Copies the source into `services/<name>/`
3. Adds an entry for it to `cicd/ci.yaml`
4. Updates the README services table

## Step-by-step

### 1. Gather inputs

Ask the user if not already provided:
- Service name (lowercase, no spaces, e.g. `kendra`)
- Source directory path (absolute or relative to `~/repo/`)
- ECR repo name (default: `udp-rag/<name>`)

### 2. Copy source

```bash
REPO=~/repo/oktaone-mcp-server
SERVICE=<name>
SRC=<source-path>

mkdir -p $REPO/services/$SERVICE
rsync -a --exclude='__pycache__' --exclude='*.pyc' --exclude='.env' \
  $SRC/ $REPO/services/$SERVICE/
```

If the source has a `Dockerfile.mcp` but no `Dockerfile`, rename it:
```bash
[ -f $REPO/services/$SERVICE/Dockerfile.mcp ] && \
  mv $REPO/services/$SERVICE/Dockerfile.mcp $REPO/services/$SERVICE/Dockerfile
```

### 3. Register in cicd/ci.yaml

Add an entry to `cicd/ci.yaml`:
```yaml
  - name: <name>
    path: services/<name>
    type: service
    ecr: udp-rag/<ecr-repo-name>
```

### 4. Update README services table

Add a row to the services table in `README.md`, status `pending` until the
platform-repo Application is added and uncommented.

## After completion

Tell the user:
- Files created / `cicd/ci.yaml` entry added
- That deploy still needs a separate PR in `bt-devprod-ai-platform-internal` following
  `docs/playbooks/udp-rag-new-service-onboarding.md` (Path B) — this skill does not do that
- LiteLLM config entry to add once the service is live (URL depends on the `pathPrefix`
  chosen in that platform-repo Application)

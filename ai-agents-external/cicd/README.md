# cicd/

This directory is the contract between `ai-agents-external` and the CI/CD platform. Most developers will never need to touch anything here — the pipeline reads these files automatically.

## Files

### `ci.yaml` — Service manifest

The single source of truth for what services exist, how they are built, and how they are deployed. When you add a new service or change compute settings, this is the only file you edit.

See the comments at the top of `ci.yaml` for the full field reference. The short version:

```yaml
services:
  - name: my-service     # drives ECR path (ai-agents/my-service), ArgoCD app (ai-agents-my-service)
    type: service        # service | job | frontend
    port: 8005
    ingress: true        # expose publicly; omit for internal-only services
    env:
      SOME_VAR: value    # static env vars, same across all environments
    connections:
      - db               # platform wires Aurora + PgBouncer automatically
    compute:
      minReplicas: 1
      maxReplicas: 30
      overrides:
        prod:
          minReplicas: 3
```

**You should not need to edit this file unless you are:**
- Adding a new service
- Changing replica counts or instance families
- Adding a new environment variable that is identical across all environments

### `Dockerfile` — CI build stages

Runs lint (`ruff`) and tests (`pytest`) for every service on every PR. Two independent build chains:

| Stage | Services |
|-------|----------|
| `unified-ci` | `common`, `api`, `mcp`, `idgw` |
| `backend-ci` | `backend` (uses `langchain/langgraph-api` base image) |

The backend uses a separate chain because it requires the `langchain/langgraph-api:wolfi` base image which pre-bundles the LangGraph runtime.

**You should not need to edit this file unless you are:**
- Adding a new service to the CI lint/test matrix
- Changing Python or base image versions
- Adding a new pip dependency layer

### `simulate.sh` — Local pipeline simulation

Runs the same Docker builds the pipeline runs, from your local machine. Useful for debugging CI failures without pushing.

```bash
# Run from the repo root:
bash cicd/simulate.sh
```

Requires Docker. Mirrors the exact commands the Argo Workflows pipeline executes.

## How the pipeline works

On every PR, the pipeline in `litellm-infra-external` (`ai-agents-external-pipeline-pr.yaml`) reads `ci.yaml` to determine which services changed, then:

1. Detects which service directories were modified
2. Runs `docker build --target unified-ci` and/or `docker build --target backend-ci` depending on what changed
3. Posts a status comment back to the PR

On merge to `main`, the deploy pipeline builds and pushes Docker images to ECR for each changed service. ArgoCD Image Updater detects the new image tags and rolls out the changes automatically.

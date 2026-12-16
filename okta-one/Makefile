# =============================================================================
# Makefile — `make ci` is the platform PR pipeline's entry point.
# =============================================================================
# The platform's `agents-pipeline-pr.yaml` ClusterWorkflowTemplate (in
# bt-devprod-ai-platform-internal) runs `make ci` inside an argo-ci
# container. The argo-ci image's docker-shim binary intercepts `docker
# build` and routes it to kaniko, so the cicd/Dockerfile's RUN-step lint
# and tests execute inside the kaniko build context (full network +
# layer cache) without needing a Docker daemon. Locally, `make ci` runs
# the same image via real Docker — same code path, same gates.
#
# Adding a new lint/test stage:
#   1. Add a stage to cicd/Dockerfile (FROM ... AS <name>) with the
#      RUN steps that should fail-the-build on lint/test errors.
#   2. Add a target below that does
#        docker build --target <name> -f cicd/Dockerfile .
#   3. Add it to `ci`'s deps list.
# =============================================================================

.PHONY: ci ci-python ci-frontend

# Full CI sequence — both stages of cicd/Dockerfile run their lint + test
# RUN steps at build time. Any RUN ≠ 0 aborts that stage's build, this
# make target fails, and the platform PR pipeline's post-pr-comment
# template surfaces the last 100 lines of stdout in a <details> block.
ci: ci-python ci-frontend

# api: uv sync + pytest (non-blocking, mirrors api.yml continue-on-error).
# agent: uv pip install (validates deps; pytest commented out in agent.yml).
ci-python:
	docker build --target unified-base -f cicd/Dockerfile .

# Frontend: prettier + eslint + tsc + jest (all gating, mirrors frontend.yml).
ci-frontend:
	docker build --target frontend-test -f cicd/Dockerfile .

# -----------------------------------------------------------------------------
# Local development (mirrors ai-agents-external)
# -----------------------------------------------------------------------------
.PHONY: install local-ada local-up local-down local-logs

# One-time host dependencies: brew tools, npm workspaces, and the root .venv.
# Safe to re-run; it only rebuilds what is missing or broken.
install:
	@bash scripts/install-local.sh

# Logs into both required AWS accounts (platform + Kendra) and saves the profile names to scripts/aws.env.
local-ada:
	@scripts/ada.sh

# Brings up the full local stack in the background and returns the prompt.
# Uses the profiles chosen by `make local-ada` if present. `make local-up SEED=1`
# also seeds the skills DB from dev Aurora.
local-up:
	@if [ -f scripts/aws.env ]; then \
		export AWS_PROFILE=$$(sed -n 's/^AWS_PROFILE=//p' scripts/aws.env); \
		export MCP_AWS_PROFILE=$$(sed -n 's/^MCP_AWS_PROFILE=//p' scripts/aws.env); \
	fi; bash scripts/dev-local.sh --detach $(if $(filter 1,$(SEED)),--seed)

local-down:
	@bash scripts/stop-local.sh

# Follows frontend + backend logs. Ctrl+C stops following; the stack keeps running.
local-logs:
	@trap 'kill 0' INT TERM; \
	tail -n 20 -F .localdev/frontend.log & \
	docker compose -f scripts/docker-compose.local.yml logs -f --tail=20 \
	  api agent mcp-kendra mcp-kendra-v2 mcp-servicenow mcp-workday mcp-websearch; \
	wait

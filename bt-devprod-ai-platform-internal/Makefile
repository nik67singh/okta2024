# bt-devprod-ai-platform-internal — Makefile
#
# Helper targets for building and pushing platform-owned container images
# to the tooling account's ECR. Run from the repo root.
#
# Usage:
#   make help                  Show available targets
#   make ecr-login             Authenticate Docker against tooling ECR
#   make build-appset-plugin   Build + push appset-plugin image (arm64)
#
# AWS profile defaulting: every ECR-touching target requires the tooling
# account. We set AWS_PROFILE explicitly rather than relying on whatever
# the shell happens to have so a typo / wrong shell can't push the image
# into the wrong account.

.PHONY: help ecr-login build-argo-ci build-appset-plugin restart-appset-plugin publish-helm-charts check-versions sync-images sync-images-nonprod sync-images-prod sync-images-tooling

# ============================================================================
# Variables
# ============================================================================

AWS_REGION         ?= us-west-2
AWS_PROFILE_TOOLING ?= okta-bt-bt-sre-platform-tooling
TOOLING_ACCOUNT_ID := 414348678967
ECR_REGISTRY       := $(TOOLING_ACCOUNT_ID).dkr.ecr.$(AWS_REGION).amazonaws.com

# Workload accounts — destinations for third-party images mirrored by
# scripts/sync-images.sh (so workload-cluster pods can pull them). Internal
# has two workload accounts; external has one, so we run the sync twice
# (once per account) via the sync-images-{nonprod,prod} targets.
WORKLOAD_NONPROD_ACCOUNT_ID  := 814562774165
WORKLOAD_PROD_ACCOUNT_ID     := 334360387253
WORKLOAD_NONPROD_REGISTRY    := $(WORKLOAD_NONPROD_ACCOUNT_ID).dkr.ecr.$(AWS_REGION).amazonaws.com
WORKLOAD_PROD_REGISTRY       := $(WORKLOAD_PROD_ACCOUNT_ID).dkr.ecr.$(AWS_REGION).amazonaws.com
AWS_PROFILE_WORKLOAD_NONPROD ?= okta-bt-bt-sre-platform-dev
AWS_PROFILE_WORKLOAD_PROD    ?= okta-bt-bt-sre-platform-prod

# ============================================================================
# Help
# ============================================================================

help:
	@echo "bt-devprod-ai-platform-internal — Makefile targets"
	@echo ""
	@echo "  make ecr-login             Log Docker into tooling ECR ($(ECR_REGISTRY))"
	@echo "  make build-argo-ci         Build + push argo-ci image (arm64) tagged :v1-2"
	@echo "  make build-appset-plugin   Build + push appset-plugin image (arm64) tagged :<sha> + :latest"
	@echo "  make restart-appset-plugin Roll the appset-plugin Deployment so the new image is pulled"
	@echo "  make publish-helm-charts [CHARTS=\"appconfig-agent ai-agent next-app migration-job\"]  Package and publish Helm OCI charts to tooling ECR"
	@echo "  make check-versions        Compare helm-versions.yaml + argo-ci tool pins against latest upstream"
	@echo "    make check-versions ARGS=--helm-only   Helm charts only"
	@echo "    make check-versions ARGS=--tools-only  Argo-ci Dockerfile tools only"
	@echo ""
	@echo "Third-party image sync (versions.yaml's applications block):"
	@echo "  make sync-images           Mirror upstream images to workload ECRs (nonprod + prod) + tooling ECR"
	@echo "  make sync-images-nonprod   Mirror to nonprod workload ECR ($(WORKLOAD_NONPROD_REGISTRY))"
	@echo "  make sync-images-prod      Mirror to prod workload ECR ($(WORKLOAD_PROD_REGISTRY))"
	@echo "  make sync-images-tooling   Mirror tooling-only images to tooling ECR ($(ECR_REGISTRY))"
	@echo "    Pass ONLY=<name>[,<name>...] to sync only specific images:"
	@echo "    make sync-images-nonprod ONLY=pgbouncer"
	@echo "    make sync-images-tooling ONLY=tdi-regression-tests-okta-one"
	@echo ""
	@echo "Variables:"
	@echo "  AWS_REGION                  default: us-west-2"
	@echo "  AWS_PROFILE_TOOLING         default: okta-bt-bt-sre-platform-tooling"
	@echo "  AWS_PROFILE_WORKLOAD_NONPROD default: okta-bt-bt-sre-platform-dev"
	@echo "  AWS_PROFILE_WORKLOAD_PROD   default: okta-bt-bt-sre-platform-prod"

# ============================================================================
# ECR
# ============================================================================

ecr-login:
	@echo "Logging into tooling ECR ($(ECR_REGISTRY))..."
	@AWS_PROFILE=$(AWS_PROFILE_TOOLING) aws ecr get-login-password --region $(AWS_REGION) | \
		docker login --username AWS --password-stdin $(ECR_REGISTRY)

# ============================================================================
# argo-ci
# ============================================================================

ARGO_CI_TAG ?= v1-2

build-argo-ci:
	@echo "Building and pushing argo-ci Docker image ($(ARGO_CI_TAG))..."
	@$(MAKE) ecr-login
	@docker buildx build \
		--platform linux/arm64 \
		--network host \
		--no-cache \
		--build-arg WGET_SSL_OPT="--no-check-certificate" \
		--file docker/Dockerfile.argo-ci \
		--tag $(ECR_REGISTRY)/argo-ci:$(ARGO_CI_TAG) \
		--push \
		.
	@echo ""
	@echo "✅ Pushed $(ECR_REGISTRY)/argo-ci:$(ARGO_CI_TAG)"

# ============================================================================
# appset-plugin
# ============================================================================

build-appset-plugin:
	@echo "Building and pushing appset-plugin Docker image..."
	@$(MAKE) ecr-login
	@TAG=$$(git rev-parse --short HEAD) && \
		echo "Tag: $$TAG" && \
		docker buildx build \
			--platform linux/arm64 \
			--file appset-plugin/Dockerfile \
			--tag $(ECR_REGISTRY)/appset-plugin:$$TAG \
			--tag $(ECR_REGISTRY)/appset-plugin:latest \
			--push \
			appset-plugin/
	@echo ""
	@echo "✅ Pushed $(ECR_REGISTRY)/appset-plugin:$$(git rev-parse --short HEAD) and :latest"
	@echo "   Run 'make restart-appset-plugin' to roll the Deployment."

# ============================================================================
# Helm charts
# ============================================================================

CHARTS ?= appconfig-agent ai-agent next-app migration-job

publish-helm-charts:
	@echo "Publishing Helm charts to tooling ECR ($(ECR_REGISTRY))..."
	@ECR_REGISTRY=$(ECR_REGISTRY) AWS_REGION=$(AWS_REGION) AWS_PROFILE=$(AWS_PROFILE_TOOLING) \
		./scripts/publish-helm-charts.sh $(CHARTS)

# ============================================================================

restart-appset-plugin:
	@echo "Rolling appset-plugin Deployment in tooling cluster..."
	@kubectl --context k-int-tooling -n appset-plugin rollout restart deployment/appset-plugin
	@kubectl --context k-int-tooling -n appset-plugin rollout status deployment/appset-plugin --timeout=120s

# ============================================================================
# Version check
# ============================================================================

ARGS ?=

check-versions:
	@./scripts/check-versions.sh $(ARGS)

# ============================================================================
# Third-party image sync (mirror upstream → workload ECRs)
# ============================================================================
# `applications:` entries in versions.yaml. Each target authenticates as the
# workload-account profile and runs sync-images.sh with --registry pointing
# at that account's ECR. Mirrors external's `make sync-images` pattern,
# scoped to internal's two workload accounts.

ONLY ?=
SYNC_ONLY_FLAG := $(if $(ONLY),--only $(ONLY),)

sync-images-nonprod:
	@echo "Syncing third-party images to workload nonprod ECR ($(WORKLOAD_NONPROD_REGISTRY))..."
	@AWS_PROFILE=$(AWS_PROFILE_WORKLOAD_NONPROD) AWS_REGION=$(AWS_REGION) \
		./scripts/sync-images.sh --registry $(WORKLOAD_NONPROD_REGISTRY) $(SYNC_ONLY_FLAG)

sync-images-prod:
	@echo "Syncing third-party images to workload prod ECR ($(WORKLOAD_PROD_REGISTRY))..."
	@AWS_PROFILE=$(AWS_PROFILE_WORKLOAD_PROD) AWS_REGION=$(AWS_REGION) \
		./scripts/sync-images.sh --registry $(WORKLOAD_PROD_REGISTRY) $(SYNC_ONLY_FLAG)

# Tooling-only images (e.g. SDET postsync) — Argo Workflows runs entirely in
# tooling, so these never need to land in the workload ECRs above.
sync-images-tooling:
	@echo "Syncing tooling-only images to tooling ECR ($(ECR_REGISTRY))..."
	@AWS_PROFILE=$(AWS_PROFILE_TOOLING) AWS_REGION=$(AWS_REGION) \
		./scripts/sync-images.sh --registry $(ECR_REGISTRY) $(SYNC_ONLY_FLAG)

sync-images: sync-images-nonprod sync-images-prod sync-images-tooling

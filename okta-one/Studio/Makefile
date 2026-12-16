# =============================================================================
# make ci — api image build, then the web format + lint scripts.
# Platform PR CI calls each target from cicd/ci.yaml `tests`.
# cicd/Dockerfile web-test stays for a local docker build of those same steps.
# `next build` is not a Make target: apps/web/Dockerfile runs build:internal,
# and the PR image validation builds that Dockerfile.
# =============================================================================

.PHONY: ci ci-api ci-web

ci: ci-api ci-web

# api: pip install + pytest.
ci-api:
	docker build --target api-test -f cicd/Dockerfile ..

# web: format + lint on @open-agent-platform/web.
# Shared TS libs land in vendor/ the same way the web image's stageLibs do,
# so tsconfig path aliases resolve inside this tree.
ci-web:
	mkdir -p vendor
	rm -rf vendor/conversation vendor/feature-flags
	cp -R ../npm_libs/conversation vendor/conversation
	cp -R ../libs/typescript/feature-flags vendor/feature-flags
	set -e; \
	export HUSKY=0 CI=true NEXT_TELEMETRY_DISABLED=1 YARN_ENABLE_GLOBAL_CACHE=false; \
	export NEXT_PUBLIC_BASE_URL="$${NEXT_PUBLIC_BASE_URL:-http://localhost:3000}"; \
	yarn install --immutable; \
	yarn workspace @open-agent-platform/web format:check; \
	yarn workspace @open-agent-platform/web lint

#!/bin/bash
#
# sync-images.sh - Copy container images from upstream registries to ECR
#
# Mirrors litellm-infra-external/scripts/sync-images.sh — same schema for
# versions.yaml's `applications:` block, same hardcoded-per-app sync pattern,
# slimmed to internal's current app set (pgbouncer + LiteLLM mirrors). Add a new
# `should_sync ... && sync_one ...` block when adding entries to
# versions.yaml's applications.
#
# Usage:
#   ./scripts/sync-images.sh [--registry <ecr_url>] [--no-create-repos] [--only <name>[,<name>...]]
#
# Flags:
#   --registry <ecr_url>         Override ECR registry URL from versions.yaml
#                                (e.g. push to workload prod account ECR)
#   --no-create-repos            Skip images whose ECR repo doesn't already exist
#   --only <name>[,<name>...]    Sync only the named image(s); comma-separated
#                                (e.g. --only pgbouncer)
#
# Requirements: yq, AWS CLI, versions.yaml, and one of: skopeo or crane

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
VERSIONS_FILE="$REPO_ROOT/versions.yaml"

REGISTRY_OVERRIDE=""
NO_CREATE_REPOS=0
ONLY_FILTER=""

while [[ $# -gt 0 ]]; do
    case "${1}" in
        --registry) REGISTRY_OVERRIDE="$2"; shift 2 ;;
        --no-create-repos) NO_CREATE_REPOS=1; shift ;;
        --only) ONLY_FILTER="$2"; shift 2 ;;
        *) echo "Unknown argument: $1"; exit 1 ;;
    esac
done

# Returns 0 (true) if the image name should be synced given --only filter.
should_sync() {
    local name="$1"
    [[ -z "$ONLY_FILTER" ]] && return 0
    local IFS=','
    for item in $ONLY_FILTER; do
        [[ "$item" == "$name" ]] && return 0
    done
    return 1
}

command -v yq &>/dev/null || { echo "Error: yq required (brew install yq)"; exit 1; }
[[ -f "$VERSIONS_FILE" ]] || { echo "Error: versions.yaml not found"; exit 1; }

if command -v skopeo &>/dev/null; then
    COPY_TOOL="skopeo"
elif command -v crane &>/dev/null; then
    COPY_TOOL="crane"
else
    echo "Error: install skopeo or crane (brew install skopeo || brew install crane)"
    exit 1
fi

ECR_REGISTRY="${REGISTRY_OVERRIDE:-$(yq '.ecr.registry' "$VERSIONS_FILE")}"
[[ -z "$ECR_REGISTRY" || "$ECR_REGISTRY" == "null" ]] && {
    echo "Error: Set ecr.registry in versions.yaml or pass --registry"
    exit 1
}

# Tooling account ECR prefix — tooling_only images (e.g. SDET postsync)
# are skipped for all other registries (mirrors external's sync-images.sh).
# SDET source images live in account 020125249763; pull that registry with
# SDET_AWS_PROFILE (default okta-bt-ia-devprod-cicd) because those repos
# have no cross-account resource policy for tooling.
TOOLING_ECR_ACCOUNT="414348678967"
IS_TOOLING_REGISTRY=false
[[ "${ECR_REGISTRY}" == "${TOOLING_ECR_ACCOUNT}."* ]] && IS_TOOLING_REGISTRY=true

# ─── Per-application version + upstream lookups ────────────────────────────
PGBOUNCER_VERSION=$(yq '.applications.pgbouncer.version' "$VERSIONS_FILE")
PGBOUNCER_UPSTREAM=$(yq '.applications.pgbouncer.upstream // ""' "$VERSIONS_FILE")
PGBOUNCER_PLATFORM=$(yq '.applications.pgbouncer.platform // ""' "$VERSIONS_FILE")
LITELLM_VERSION=$(yq '.applications.litellm.version' "$VERSIONS_FILE")
LITELLM_UPSTREAM=$(yq '.applications.litellm.upstream // ""' "$VERSIONS_FILE")
LITELLM_PLATFORM=$(yq '.applications.litellm.platform // ""' "$VERSIONS_FILE")
SEARXNG_VERSION=$(yq '.applications.searxng.version' "$VERSIONS_FILE")
SEARXNG_UPSTREAM=$(yq '.applications.searxng.upstream // ""' "$VERSIONS_FILE")
SEARXNG_PLATFORM=$(yq '.applications.searxng.platform // ""' "$VERSIONS_FILE")
TIKA_VERSION=$(yq '.applications.tika.version' "$VERSIONS_FILE")
TIKA_UPSTREAM=$(yq '.applications.tika.upstream // ""' "$VERSIONS_FILE")
TIKA_PLATFORM=$(yq '.applications.tika.platform // ""' "$VERSIONS_FILE")
OPEN_TERMINAL_VERSION=$(yq '.applications.open-terminal.version' "$VERSIONS_FILE")
OPEN_TERMINAL_UPSTREAM=$(yq '.applications.open-terminal.upstream // ""' "$VERSIONS_FILE")
OPEN_TERMINAL_PLATFORM=$(yq '.applications.open-terminal.platform // ""' "$VERSIONS_FILE")
TDI_SDET_OKTA_ONE_VERSION=$(yq '.applications.tdi-regression-tests-okta-one.version' "$VERSIONS_FILE")
TDI_SDET_OKTA_ONE_UPSTREAM=$(yq '.applications.tdi-regression-tests-okta-one.upstream // ""' "$VERSIONS_FILE")
TDI_SDET_OKTA_ONE_ECR_REPO=$(yq '.applications.tdi-regression-tests-okta-one.ecr_repo // "tdi-regression-tests-ai-agents/okta_one"' "$VERSIONS_FILE")
TDI_SDET_OKTA_ONE_PLATFORM=$(yq '.applications.tdi-regression-tests-okta-one.platform // ""' "$VERSIONS_FILE")
SDET_AWS_PROFILE="${SDET_AWS_PROFILE:-okta-bt-ia-devprod-cicd}"

echo "📖 ECR registry: $ECR_REGISTRY"
echo ""

export AWS_PAGER=""
ECR_HOST="${ECR_REGISTRY#https://}"
ECR_HOST="${ECR_HOST#http://}"
ECR_HOST="${ECR_HOST%%/}"
ECR_REGION="${AWS_REGION:-$(yq '.ecr.region' "$VERSIONS_FILE")}"
[[ -z "$ECR_REGION" || "$ECR_REGION" == "null" ]] && ECR_REGION="us-west-2"

ECR_PASSWORD=$(aws ecr get-login-password --region "$ECR_REGION" 2>/dev/null) || {
    echo "Error: AWS ECR login failed (check AWS_PROFILE — needs creds for the target account)"
    exit 1
}
export ECR_PASSWORD

if [[ "$COPY_TOOL" == "crane" ]]; then
    echo "$ECR_PASSWORD" | crane auth login "$ECR_HOST" -u AWS --password-stdin >/dev/null || {
        echo "Error: crane ECR login failed"
        exit 1
    }
fi

ensure_repo() {
    local ecr_repo=$1
    if aws ecr describe-repositories --region "$ECR_REGION" --repository-names "$ecr_repo" >/dev/null 2>&1; then
        return 0
    fi
    if [[ "$NO_CREATE_REPOS" == "1" ]]; then
        return 1  # signal to sync_one to skip
    fi
    echo "ℹ️  Creating missing ECR repo: ${ecr_repo}"
    aws ecr create-repository --region "$ECR_REGION" --repository-name "$ecr_repo" >/dev/null
}

ecr_tag_exists() {
    local ecr_repo=$1 tag=$2
    aws ecr describe-images --region "$ECR_REGION" \
        --repository-name "$ecr_repo" \
        --image-ids imageTag="$tag" >/dev/null 2>&1
}

sync_one() {
    local upstream=$1
    local ecr_repo=$2
    local version=$3
    local platform="${4:-$(yq '.ecr.platform' "$VERSIONS_FILE")}"
    local arch="${platform#linux/}"
    [[ -z "$upstream" ]] && return 0
    ensure_repo "$ecr_repo" || { echo "ℹ️  Skipping ${ecr_repo} (repo not in target registry)"; return 0; }
    if ecr_tag_exists "$ecr_repo" "$version"; then
        echo "ℹ️  ${ecr_repo}:${version} already in ECR, skipping"
        return 0
    fi
    echo "📦 Syncing ${ecr_repo}:${version} (platform: ${platform})..."
    if [[ "$COPY_TOOL" == "skopeo" ]]; then
        local src="docker://${upstream}:${version}"
        local dst="docker://${ECR_HOST}/${ecr_repo}:${version}"
        # For ECR sources in another account (SDET 020125249763), prefer
        # SDET_AWS_PROFILE for src-creds — those repos have no cross-account
        # pull policy, so the tooling token cannot authenticate to them.
        # Fall back to the caller's token if the SDET profile is unavailable.
        local src_creds_arg=()
        if [[ "$upstream" =~ ^[0-9]+\.dkr\.ecr\.[^/]+\.amazonaws\.com/ ]]; then
            local src_password="$ECR_PASSWORD"
            if [[ "$upstream" == 020125249763.dkr.ecr.* ]]; then
                src_password=$(AWS_PROFILE="$SDET_AWS_PROFILE" aws ecr get-login-password --region "$ECR_REGION" 2>/dev/null) || src_password="$ECR_PASSWORD"
            fi
            src_creds_arg=(--src-creds "AWS:${src_password}")
        fi
        skopeo copy --override-arch "${arch}" --override-os linux \
            ${src_creds_arg[@]+"${src_creds_arg[@]}"} \
            --dest-creds "AWS:${ECR_PASSWORD}" \
            "$src" "$dst" && echo "✅ ${ecr_repo}:${version}" || return 1
    else
        local src="${upstream}:${version}"
        local dst="${ECR_HOST}/${ecr_repo}:${version}"
        # Cross-account ECR source: authenticate crane to the source registry.
        if [[ "$upstream" =~ ^[0-9]+\.dkr\.ecr\.[^/]+\.amazonaws\.com/ ]]; then
            local src_registry="${upstream%%/*}"
            local src_password="$ECR_PASSWORD"
            if [[ "$upstream" == 020125249763.dkr.ecr.* ]]; then
                src_password=$(AWS_PROFILE="$SDET_AWS_PROFILE" aws ecr get-login-password --region "$ECR_REGION" 2>/dev/null) || src_password="$ECR_PASSWORD"
            fi
            echo "$src_password" | crane auth login "$src_registry" -u AWS --password-stdin >/dev/null || true
        fi
        crane copy --platform "${platform}" "$src" "$dst" && echo "✅ ${ecr_repo}:${version}" || return 1
    fi
}

# ─── Per-application sync invocations ──────────────────────────────────────
# Add new lines below as you add entries to versions.yaml's applications.
# Mirrors external's hardcoded-per-app pattern for explicitness over DRY.
failed=0
should_sync "pgbouncer" && { sync_one "$PGBOUNCER_UPSTREAM" "pgbouncer" "$PGBOUNCER_VERSION" "${PGBOUNCER_PLATFORM}" || failed=1; }
should_sync "litellm" && { sync_one "$LITELLM_UPSTREAM" "litellm" "$LITELLM_VERSION" "${LITELLM_PLATFORM}" || failed=1; }
should_sync "searxng" && { sync_one "$SEARXNG_UPSTREAM" "searxng" "$SEARXNG_VERSION" "${SEARXNG_PLATFORM}" || failed=1; }
should_sync "tika" && { sync_one "$TIKA_UPSTREAM" "tika" "$TIKA_VERSION" "${TIKA_PLATFORM}" || failed=1; }
should_sync "open-terminal" && { sync_one "$OPEN_TERMINAL_UPSTREAM" "open-terminal" "$OPEN_TERMINAL_VERSION" "${OPEN_TERMINAL_PLATFORM}" || failed=1; }
if should_sync "tdi-regression-tests-okta-one"; then
    if [[ "$IS_TOOLING_REGISTRY" == "true" ]]; then
        sync_one "$TDI_SDET_OKTA_ONE_UPSTREAM" "$TDI_SDET_OKTA_ONE_ECR_REPO" "$TDI_SDET_OKTA_ONE_VERSION" "${TDI_SDET_OKTA_ONE_PLATFORM}" || failed=1
    else
        echo "ℹ️  Skipping tdi-regression-tests-okta-one (tooling-only image, not synced to dev/uat/prod)"
    fi
fi

[[ $failed -eq 0 ]] && echo "✅ All images synced" || { echo "❌ Some images failed"; exit 1; }

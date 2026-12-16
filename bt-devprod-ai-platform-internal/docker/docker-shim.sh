#!/bin/bash
# =============================================================================
# Docker CI Shim
# =============================================================================
# Intercepts docker commands in CI so the app repo can call plain `docker`
# without knowing about kaniko or any CI-specific tooling.
#
#   docker build  →  kaniko (no Docker daemon needed)
#   docker run    →  no-op  (tests already ran as RUN in the Dockerfile)
#   everything else → real docker CLI
#
# CACHE_ECR_REGISTRY env var: when set, enables kaniko layer caching.
# =============================================================================

CMD="${1:-}"

if [[ "$CMD" == "build" ]]; then
    shift
    DOCKERFILE="Dockerfile"
    DESTINATION="build:local"
    TARGET=""
    CONTEXT="."
    BUILD_ARGS=()

    while [[ $# -gt 0 ]]; do
        case "$1" in
            -f|--file)   DOCKERFILE="$2"; shift 2 ;;
            -t|--tag)    DESTINATION="$2"; shift 2 ;;
            --target)    TARGET="$2"; shift 2 ;;
            --build-arg) BUILD_ARGS+=("--build-arg=$2"); shift 2 ;;
            --no-cache)  shift ;;
            --platform)  shift 2 ;;
            --)          shift; CONTEXT="${1:-.}"; shift ;;
            -*)          shift ;;
            *)           CONTEXT="$1"; shift ;;
        esac
    done

    CONTEXT_ABS=$(cd "${CONTEXT:-.}" && pwd)

    KANIKO_ARGS=(
        --dockerfile="$DOCKERFILE"
        --context="dir://${CONTEXT_ABS}"
        --no-push
        --destination="$DESTINATION"
        "${BUILD_ARGS[@]}"
    )
    [[ -n "$TARGET" ]] && KANIKO_ARGS+=(--target="$TARGET")
    if [[ -n "${CACHE_ECR_REGISTRY:-}" ]]; then
        KANIKO_ARGS+=(
            --cache=true
            --cache-repo="${CACHE_ECR_REGISTRY}/kaniko-cache"
            --cache-ttl=24h
        )
    fi

    exec "${KANIKO_PATH:-/usr/local/bin/kaniko}" "${KANIKO_ARGS[@]}"

elif [[ "$CMD" == "run" ]]; then
    echo "[docker-shim] docker run: skipped in CI (tests ran at build time via RUN)"
    exit 0

else
    exec /usr/local/bin/docker-real "$CMD" "$@"
fi

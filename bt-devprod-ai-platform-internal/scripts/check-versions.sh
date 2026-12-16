#!/bin/bash
#
# check-versions.sh - Report current vs latest versions for Helm charts and argo-ci tools
#
# Reads helm-versions.yaml and docker/Dockerfile.argo-ci, fetches latest
# versions from upstream registries, and prints a comparison table.
#
# Mirrors litellm-infra-external/scripts/check-versions.sh (same structure,
# internal-specific sections only — no Terraform providers / EKS addons /
# CrowdStrike since SRE owns those for this repo).
#
# Requirements:
#   - helm, yq    (required)
#   - crane       (optional — for OCI chart lookups: brew install crane)
#   - jq          (optional — for GitHub API and Docker Hub lookups)
#
# Usage:
#   ./scripts/check-versions.sh [--helm-only | --tools-only]
#
# GITHUB_TOKEN env var is optional but raises GitHub API rate limit (60→5000/hr)
#

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
HELM_VERSIONS="$REPO_ROOT/helm-versions.yaml"
ARGO_CI_DOCKERFILE="$REPO_ROOT/docker/Dockerfile.argo-ci"

HELM_ONLY=false
TOOLS_ONLY=false
[[ "${1:-}" == "--helm-only" ]]  && { HELM_ONLY=true;  shift; }
[[ "${1:-}" == "--tools-only" ]] && { TOOLS_ONLY=true; shift; }

command -v yq   &>/dev/null || { echo "Error: yq required (brew install yq)"; exit 1; }
command -v helm &>/dev/null || { echo "Error: helm required"; exit 1; }

# Normalize version for comparison (strip leading v)
norm() { echo "$1" | sed 's/^v//'; }

# Returns 0 if v1 >= v2
version_gte() {
  local v1 v2
  v1=$(norm "$1"); v2=$(norm "$2")
  [[ "$(printf '%s\n%s' "$v1" "$v2" | sort -V | tail -1)" == "$v1" ]]
}

# Map Helm repo URL to short name
helm_repo_name() {
  case "$1" in
    *argoproj.github.io*)       echo "argo" ;;
    *langchain-ai*)             echo "langchain" ;;
    *external-secrets*)         echo "external-secrets" ;;
    *)  echo "r-$(echo "$1" | md5sum 2>/dev/null | cut -c1-8)" ;;
  esac
}

# Latest GitHub release tag
gh_release_latest() {
  local repo="$1"
  local extra_args=()
  [[ -n "${GITHUB_TOKEN:-}" ]] && extra_args=(-H "Authorization: Bearer ${GITHUB_TOKEN}")
  curl -sf "${extra_args[@]:-}" "https://api.github.com/repos/${repo}/releases/latest" 2>/dev/null \
    | jq -r '.tag_name // empty' 2>/dev/null || echo "(unknown)"
}

# Latest PyPI version
pypi_latest() {
  curl -sf "https://pypi.org/pypi/${1}/json" 2>/dev/null \
    | jq -r '.info.version // empty' 2>/dev/null || echo "(unknown)"
}

# =============================================================================
# HELM CHARTS
# =============================================================================
check_helm() {
  echo "=== Helm chart versions (from helm-versions.yaml) ==="
  printf "%-25s %-4s %-14s %-14s %s\n" "CHART" " " "CURRENT" "LATEST" "DESCRIPTION"
  printf "%-25s %-4s %-14s %-14s %s\n" "-----" " " "-------" "------" "-----------"
  echo ""

  helm repo update 2>/dev/null || true

  for key in $(yq '.charts | keys[]' "$HELM_VERSIONS" 2>/dev/null); do
    local repo chart current desc
    repo=$(yq ".charts.$key.repository" "$HELM_VERSIONS")
    chart=$(yq ".charts.$key.chart"     "$HELM_VERSIONS")
    current=$(yq ".charts.$key.version" "$HELM_VERSIONS")
    desc=$(yq ".charts.$key.description" "$HELM_VERSIONS" 2>/dev/null | head -c 40)
    [[ "$current" == "null" ]] && current="(not set)"
    [[ "$desc"    == "null" ]] && desc=""

    local latest="" status="?"
    local repo_alias
    repo_alias=$(helm_repo_name "$repo")
    helm repo add "$repo_alias" "$repo" --force-update 2>/dev/null || true
    latest=$(helm search repo "$repo_alias/$chart" --versions 2>/dev/null \
              | awk 'NR==2 {print $2}' || true)
    [[ -z "$latest" ]] && latest="(unknown)"

    if [[ "$latest" != *"("* ]] && [[ "$current" != *"("* ]]; then
      if version_gte "$current" "$latest"; then status="✓"; else status="→"; fi
    fi

    printf "%-25s %-4s %-14s %-14s %s\n" "$key" "$status" "$current" "$latest" "${desc:0:40}"
  done
  echo ""
}

# =============================================================================
# ARGO-CI DOCKERFILE TOOL VERSIONS (docker/Dockerfile.argo-ci)
# =============================================================================
check_tools() {
  echo "=== docker/Dockerfile.argo-ci tool versions ==="
  printf "%-24s %-4s %-18s %-18s %s\n" "TOOL" " " "CURRENT" "LATEST" "SOURCE"
  printf "%-24s %-4s %-18s %-18s %s\n" "----" " " "-------" "------" "------"
  echo ""

  [[ ! -f "$ARGO_CI_DOCKERFILE" ]] && { echo "(docker/Dockerfile.argo-ci not found)"; echo ""; return; }
  command -v jq &>/dev/null       || { echo "(jq required for GitHub API — brew install jq)"; echo ""; return; }

  read_arg() { grep "^ARG ${1}=" "$ARGO_CI_DOCKERFILE" 2>/dev/null | sed 's/^ARG [^=]*=//'; }

  echo ""
  echo "  Python packages (pip — exact version pins in Dockerfile):"
  echo ""

  local pip_tools=(
    "pyyaml:PYYAML_VERSION:PyYAML"
  )

  for entry in "${pip_tools[@]}"; do
    IFS=: read -r display arg_name pypi_name <<< "$entry"
    local current latest status="?"
    current=$(read_arg "$arg_name")
    [[ -z "$current" ]] && current="(not set)"
    latest=$(pypi_latest "$pypi_name")
    if [[ "$latest" != *"("* ]] && [[ "$current" != *"("* ]]; then
      if version_gte "$current" "$latest"; then status="✓"; else status="→"; fi
    fi
    printf "%-24s %-4s %-18s %-18s pypi:%s\n" "$display" "$status" "$current" "$latest" "$pypi_name"
  done

  echo ""
  echo "  Digest-pinned base images (update with: crane digest <image>):"
  echo ""

  if command -v crane &>/dev/null; then
    check_digest() {
      local display="$1" image="$2" pinned="$3"
      local current_digest status
      current_digest=$(crane digest "$image" 2>/dev/null || echo "(unknown)")
      if   [[ "$current_digest" == "(unknown)" ]]; then status="?"
      elif [[ "$pinned" == "$current_digest"  ]]; then status="✓"
      else                                               status="→"
      fi
      printf "  %-22s %-4s %s\n" "$display" "$status" "$pinned"
      [[ "$status" == "→" ]] && printf "  %-22s %-4s %s\n" "" "" "  → latest: $current_digest"
    }

    local base_digest
    base_digest=$(grep '^FROM cgr.dev/chainguard/wolfi-base' "$ARGO_CI_DOCKERFILE" \
      | grep -o 'sha256:[a-f0-9]*' 2>/dev/null || echo "(not pinned)")

    check_digest "wolfi-base" \
      "cgr.dev/chainguard/wolfi-base:latest" "$base_digest"
  else
    printf "  (crane required for digest check: brew install crane)\n"
  fi

  echo ""
}

# =============================================================================
# MAIN
# =============================================================================
echo ""
# `|| true` on the function calls because they're reports, not gates —
# the last `[[ ✓ == → ]]` comparison inside check_tools returns non-zero
# (no match) and `set -e` would otherwise propagate that as the script's
# exit code, making `make check-versions` look like it failed.
if [[ "$HELM_ONLY" == false ]] && [[ "$TOOLS_ONLY" == false ]]; then
  check_helm || true
  check_tools || true
elif [[ "$HELM_ONLY" == true ]]; then
  check_helm || true
else
  check_tools || true
fi

echo "Legend: ✓ up-to-date  → update available  ? unknown"
echo ""

#!/usr/bin/env bash
# ADA stands for AWS Developer Authentication.
#
# okta-one needs two AWS accounts:
#   - platform account  814562774165 (okta-bt-sre-platform-dev): app images, Secrets Manager, Bedrock
#   - Kendra account    050752611625 (okta-bt-genai-infra-dev):  Kendra MCP + its ECR images
#
# Asks for a profile for each, logs into SSO, verifies the account, and writes
# the two profile names to scripts/aws.env (no credentials).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT_DIR/scripts/aws.env"
PLATFORM_ACCOUNT="814562774165"
KENDRA_ACCOUNT="050752611625"

read -r -a profiles <<< "$(aws configure list-profiles | tr '\n' ' ')"
[ "${#profiles[@]}" -gt 0 ] || { echo "No AWS profiles found in ~/.aws/config" >&2; exit 1; }

# Print the first profile whose sso_account_id matches, as a default suggestion.
_profile_for_account() {
  local p
  for p in "${profiles[@]}"; do
    [ "$(aws configure get sso_account_id --profile "$p" 2>/dev/null)" = "$1" ] && { echo "$p"; return; }
  done
  return 0  # no match is fine: the menu just has no suggestion
}

_select_profile() {  # $1 = label, $2 = expected account
  # Not bash `select`: it ignores an empty line, so Enter could not accept the suggestion.
  local label="$1" account="$2" suggested reply i
  suggested="$(_profile_for_account "$account")"
  echo >&2
  for i in "${!profiles[@]}"; do echo "  $((i + 1))) ${profiles[$i]}" >&2; done
  while true; do
    printf 'Select AWS profile for %s (account %s)%s: ' "$label" "$account" \
      "${suggested:+ [Enter = $suggested]}" >&2
    IFS= read -r reply || exit 1
    if [ -z "$reply" ] && [ -n "$suggested" ]; then echo "$suggested"; return; fi
    if [[ "$reply" =~ ^[0-9]+$ ]] && [ "$reply" -ge 1 ] && [ "$reply" -le "${#profiles[@]}" ]; then
      echo "${profiles[$((reply - 1))]}"; return
    fi
    for i in "${profiles[@]}"; do [ "$i" = "$reply" ] && { echo "$i"; return; }; done
    echo "Invalid option, enter a number from the list${suggested:+ or press Enter for $suggested}." >&2
  done
}

_login_and_verify() {  # $1 = profile, $2 = expected account
  local profile="$1" expected="$2" actual
  if ! aws sts get-caller-identity --profile "$profile" >/dev/null 2>&1; then
    aws sso login --profile "$profile"
  fi
  actual="$(aws sts get-caller-identity --profile "$profile" --query Account --output text)"
  if [ "$actual" != "$expected" ]; then
    echo "Profile '$profile' is account $actual but $expected is required." >&2
    exit 1
  fi
}

PLATFORM_PROFILE="$(_select_profile "platform" "$PLATFORM_ACCOUNT")" || { echo "No profile selected." >&2; exit 1; }
_login_and_verify "$PLATFORM_PROFILE" "$PLATFORM_ACCOUNT"

KENDRA_PROFILE="$(_select_profile "Kendra MCP" "$KENDRA_ACCOUNT")" || { echo "No profile selected." >&2; exit 1; }
_login_and_verify "$KENDRA_PROFILE" "$KENDRA_ACCOUNT"

# Profile names only — dev-local.sh exports short-lived STS credentials itself,
# so nothing secret is written to disk.
{
  echo "# Do not change this file manually, it is auto-generated and all content will be erased when it is re-generated!"
  echo "AWS_PROFILE=$PLATFORM_PROFILE"
  echo "MCP_AWS_PROFILE=$KENDRA_PROFILE"
} > "$OUT"

echo "Authenticated: platform=$PLATFORM_PROFILE ($PLATFORM_ACCOUNT), kendra=$KENDRA_PROFILE ($KENDRA_ACCOUNT)."
echo "Wrote $OUT"

echo "You can run 'make local-up' now."

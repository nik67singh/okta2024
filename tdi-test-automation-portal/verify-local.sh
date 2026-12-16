#!/usr/bin/env bash
# DPE-688 — verify the Reflex spike locally. No AWS, no cost, no deploys.
#
#   ./verify-local.sh    # build the image, run it, probe it, check terraform
#
# For the no-Docker venv path, see "Running from a venv" in the README — it is a
# handful of manual commands rather than a flag here.
#
# Exits non-zero on the first failed check.
set -euo pipefail

PORT=3000
IMAGE=tdi-test-automation-portal:local
CONTAINER=tdi-portal-verify
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_DIR"

pass() { printf '  \033[32mPASS\033[0m  %s\n' "$1"; }
fail() { printf '  \033[31mFAIL\033[0m  %s\n' "$1"; exit 1; }
info() { printf '\n\033[1m%s\033[0m\n' "$1"; }

cleanup() { docker rm -f "$CONTAINER" >/dev/null 2>&1 || true; }
trap cleanup EXIT

# ---------------------------------------------------------------- 1. toolchain
info "1. Toolchain"
docker info >/dev/null 2>&1 && pass "Docker daemon reachable" \
  || fail "Docker daemon not running — start Docker Desktop"
command -v terraform >/dev/null && pass "terraform $(terraform version -json | python3 -c 'import json,sys; print(json.load(sys.stdin)["terraform_version"])')" \
  || fail "terraform not installed"

# ------------------------------------------------------------ 2. docker build
info "2. Build the image"
if [ "$(uname -s)" = "Darwin" ] && command -v security >/dev/null 2>&1; then
  ./scripts/generate-okta-ca-bundle.sh >/dev/null \
    && pass "generated okta-ca-bundle.crt from the local keychain" \
    || fail "could not generate okta-ca-bundle.crt — see scripts/generate-okta-ca-bundle.sh"
else
  printf '  \033[33mSKIP\033[0m  Okta CA bundle generation (macOS keychain unavailable)\n'
fi

if docker build -q -t "$IMAGE" . >/dev/null 2>&1; then
  pass "docker build succeeded"
else
  fail "docker build failed — run 'docker build -t $IMAGE .' to see why"
fi

# -------------------------------------------------------------- 3. run + HTTP
info "3. Run the container and probe it"
cleanup
docker run -d --name "$CONTAINER" -p "${PORT}:${PORT}" "$IMAGE" >/dev/null
printf '  waiting for the app to compile and bind :%s ' "$PORT"
for _ in $(seq 1 60); do
  if curl -fsS -m 2 "http://localhost:${PORT}/_health" >/dev/null 2>&1; then break; fi
  printf '.'; sleep 3
done
echo

code=$(curl -s -o /dev/null -w '%{http_code}' "http://localhost:${PORT}/")
[ "$code" = "200" ] && pass "GET /            -> HTTP 200" || fail "GET / -> HTTP $code"

health=$(curl -s "http://localhost:${PORT}/_health")
[ "$health" = '{"status":true}' ] \
  && pass "GET /_health     -> $health   (the path the ALB probes)" \
  || fail "GET /_health -> '$health' (expected {\"status\":true})"

curl -s "http://localhost:${PORT}/" | grep -q "TDI Devprod Portal" \
  && pass "page renders our heading, not the Reflex template" \
  || fail "heading missing from the page"

# One port serving both halves is what makes this fit a single Fargate task.
docker port "$CONTAINER" | grep -q "${PORT}/tcp" \
  && pass "single port ${PORT} serves frontend + backend" \
  || fail "port ${PORT} not published"

# --------------------------------------------------------- 4. terraform static
info "4. Terraform (static checks only — nothing is created)"
cd terraform
terraform fmt -check >/dev/null 2>&1 && pass "terraform fmt clean" || fail "terraform fmt would change files"
if [ -d .terraform ]; then
  terraform validate >/dev/null 2>&1 && pass "terraform validate OK" || fail "terraform validate failed"
else
  printf '  \033[33mSKIP\033[0m  terraform validate (run terraform init first — see README)\n'
fi
cd "$REPO_DIR"

# ------------------------------------------------------------------ 5. hygiene
info "5. Repo hygiene"
git check-ignore -q terraform/terraform.tfvars \
  && pass "terraform.tfvars is gitignored (real VPC/subnet IDs stay local)" \
  || fail "terraform.tfvars is NOT gitignored"
git check-ignore -q okta-ca-bundle.crt \
  && pass "okta-ca-bundle.crt is gitignored (regenerated per-build, not committed)" \
  || fail "okta-ca-bundle.crt is NOT gitignored — it must not be committed"
if [ -f okta-ca-bundle.crt ]; then
  grep -q "PRIVATE KEY" okta-ca-bundle.crt \
    && fail "okta-ca-bundle.crt contains a private key — it must be public certs only" \
    || pass "okta-ca-bundle.crt holds public CA certs only ($(grep -c 'BEGIN CERTIFICATE' okta-ca-bundle.crt) certs)"
else
  printf '  \033[33mSKIP\033[0m  Okta CA bundle absent (optional outside the Okta network)\n'
fi

info "All local checks passed."
echo "  Steps 1-2 of DPE-688 are verified. Steps 3-4 (AWS apply, CI dispatch) are parked."

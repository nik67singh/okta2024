#!/bin/bash
# Verify the ECR image locally the same way ArgoCD's post-sync hook runs it.
#
# By default this PULLS the published ECR image and runs it with NO args, which
# the image's ENTRYPOINT turns into the ArgoCD gate:
#     python bot_tests/<suite>/run_argo_pipeline_tests.py
# (exits non-zero if the gate fails — the exact signal ArgoCD gates a promotion
# on). A green run here reproduces what the post-sync hook will do at deploy time.
#
# What gets run, in order of precedence:
#   1. Positional arguments passed to this script (→ pytest args, or a .py script)
#   2. RUN_SCRIPT env var (an alternate runner, no rebuild needed)
#   3. Default: no args → the suite's run_argo_pipeline_tests.py gate
#
# Knobs (env vars):
#   BOT_SUITE            which suite image to run (default: okta_one)
#   IMAGE_TAG            ECR tag to pull/run (default: latest; prefer a git short-sha)
#   TEST_ENV             dev | uat | ... (default: uat) — the runner's only required knob
#   SECRET_NAME_LOCATOR  Secrets Manager container to pull creds from (e.g.
#                        Okta_One_DEV_Credentials). Optional — if unset, the
#                        runner derives it from TEST_ENV; set explicitly to
#                        point at a specific secret container regardless of env.
#   AWS_PROFILE          local AWS profile for ECR login + runtime creds
#                        (default: okta-bt-ia-devprod-cicd — the shared devprod
#                        CI profile; override if your local profile differs)
#   USE_LOCAL=1          skip ECR: build+run the local Dockerfile instead (fast iteration)
#   NO_PULL=1            run the ECR tag already cached locally (skip docker pull)
#
# Corporate-proxy Slack SSL (local only):
#   If you hit "[SSL: CERTIFICATE_VERIFY_FAILED] self-signed certificate in
#   certificate chain" when the run posts to Slack, generate a proxy-aware cert:
#     bash scripts/refresh_slack_cert.sh
#   This script then auto-mounts ./slackCerts.pem and sets SSL_CERT_FILE.
#
# Usage:
#   # default — pull okta_one:latest from ECR and run the ArgoCD gate
#   bash scripts/docker/run_test_docker.sh
#
#   # a specific published build, against UAT
#   IMAGE_TAG=ab12cd3 TEST_ENV=uat bash scripts/docker/run_test_docker.sh
#
#   # pull a specific ECR image tag and run against dev, with its secret locator
#   # (SECRET_NAME_LOCATOR, TEST_ENV, IMAGE_TAG are the required knobs for an
#   # ECR run — TEST_ENV picks the environment, SECRET_NAME_LOCATOR picks which
#   # Secrets Manager container the runner pulls creds from)
#     SECRET_NAME_LOCATOR=Okta_One_DEV_Credentials BOT_SUITE=okta_one TEST_ENV=dev IMAGE_TAG=vitest bash scripts/docker/run_test_docker.sh
#     SECRET_NAME_LOCATOR=Okta_One_UDP_DEV_Credentials BOT_SUITE=okta_one_udp TEST_ENV=dev IMAGE_TAG=latest bash scripts/docker/run_test_docker.sh
#     SECRET_NAME_LOCATOR=External_CS_DEV_Credentials BOT_SUITE=external_cs TEST_ENV=dev IMAGE_TAG=vitest bash scripts/docker/run_test_docker.sh
#
#
#   # ad-hoc pytest inside the published image
#   bash scripts/docker/run_test_docker.sh bot_tests/okta_one/smoke/ -v -s
#
#   # test the image you just built locally, no ECR round-trip
#   USE_LOCAL=1 bash scripts/docker/run_test_docker.sh

set -euo pipefail

# ---------------------------------------------------------------------------
# Config (mirrors .github/workflows/build-and-publish-image.yml)
# ---------------------------------------------------------------------------
AWS_REGION="${AWS_REGION:-us-west-2}"
AWS_ACCOUNT="${AWS_ACCOUNT:-020125249763}"
ECR_REGISTRY="${ECR_REGISTRY:-${AWS_ACCOUNT}.dkr.ecr.${AWS_REGION}.amazonaws.com}"
ECR_NAMESPACE="${ECR_NAMESPACE:-tdi-regression-tests-ai-agents}"

BOT_SUITE="${BOT_SUITE:-okta_one}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
TEST_ENV="${TEST_ENV:-uat}"
# AWS profile for ECR login + runtime creds. Defaults to the shared devprod CI
# profile (matches the build workflow); override with AWS_PROFILE=... if your
# local profile is named differently.
AWS_PROFILE="${AWS_PROFILE:-okta-bt-ia-devprod-cicd}"

REMOTE_IMAGE="${ECR_REGISTRY}/${ECR_NAMESPACE}/${BOT_SUITE}:${IMAGE_TAG}"
LOCAL_IMAGE="tdi-regression-tests-ai-agents-${BOT_SUITE}:local"

# The image is built linux/arm64. On an amd64 host, ask Docker to emulate.
PLATFORM_ARGS=()
HOST_ARCH="$(uname -m)"
if [ "${HOST_ARCH}" != "arm64" ] && [ "${HOST_ARCH}" != "aarch64" ]; then
  echo "ℹ️  Host arch ${HOST_ARCH} != arm64 — running the arm64 image under emulation."
  PLATFORM_ARGS=(--platform linux/arm64)
fi

# ---------------------------------------------------------------------------
# Pick the image: local build, or pull from ECR
# ---------------------------------------------------------------------------
if [ "${USE_LOCAL:-0}" = "1" ]; then
  IMAGE="${LOCAL_IMAGE}"
  echo "🔨 Building local image ${IMAGE} (suite=${BOT_SUITE})"
  # The build installs tdi-ai-testing from the private JFrog index, which the
  # Dockerfile reads from a BuildKit --secret (id=jfrog_pip_index). The build is
  # isolated (no ambient ocm/jf auth), so mint a short-lived token from your
  # local auth and hand the build an authenticated index URL. Two sources:
  #   • ocm  — `ocm auth artifactory` prints a token to stdout (the Okta setup)
  #   • jf   — `jf config export` embeds one (CI-style setup)
  # Username must be the token's JWT `sub` last segment (a literal like "token"
  # 401s even with a valid token).
  ARTIFACTORY_HOST="${ARTIFACTORY_HOST:-artifactory.atko.biz}"
  SECRET_ARGS=()
  JF_SECRET_FILE=""
  JF_TOKEN=""
  JF_URL=""

  if command -v ocm >/dev/null 2>&1; then
    JF_TOKEN="$(ocm auth artifactory 2>/dev/null || true)"
    [ -n "${JF_TOKEN}" ] && JF_URL="https://${ARTIFACTORY_HOST}"
  fi
  if [ -z "${JF_TOKEN}" ] && command -v jf >/dev/null 2>&1; then
    CONF_JSON="$(jf config export 2>/dev/null | base64 -d 2>/dev/null || true)"
    if [ -n "${CONF_JSON}" ]; then
      JF_URL="$(echo "$CONF_JSON"   | python3 -c 'import sys,json;print(json.load(sys.stdin)["url"].rstrip("/"))' 2>/dev/null || true)"
      JF_TOKEN="$(echo "$CONF_JSON" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("accessToken",""))' 2>/dev/null || true)"
    fi
  fi

  if [ -n "${JF_TOKEN}" ] && [ -n "${JF_URL}" ]; then
    # Build the authenticated index URL in Python so the username (a JWT `sub`
    # last-segment that can contain '@', e.g. vi.dao@okta.com) and token are
    # percent-encoded in the userinfo — otherwise the stray '@' breaks URL parsing.
    JF_SECRET_FILE="$(mktemp)"
    if JF_TOKEN="$JF_TOKEN" JF_HOST="${JF_URL#https://}" python3 - > "${JF_SECRET_FILE}" <<'PY'
import base64, json, os
from urllib.parse import quote
tok = os.environ["JF_TOKEN"]
seg = tok.split(".")[1]; seg += "=" * (-len(seg) % 4)
user = json.loads(base64.urlsafe_b64decode(seg)).get("sub", "").rsplit("/", 1)[-1]
if not user:
    raise SystemExit(1)
host = os.environ["JF_HOST"].rstrip("/")
print(f"https://{quote(user, safe='')}:{quote(tok, safe='')}@{host}/artifactory/api/pypi/python/simple", end="")
PY
    then
      SECRET_ARGS=(--secret "id=jfrog_pip_index,src=${JF_SECRET_FILE}")
      echo "🔑 JFrog index secret prepared"
    else
      rm -f "${JF_SECRET_FILE}"; JF_SECRET_FILE=""
    fi
  fi
  if [ ${#SECRET_ARGS[@]} -eq 0 ]; then
    echo "⚠️  No JFrog secret prepared. Run 'ocm auth artifactory' (Okta setup)"
    echo "    or configure 'jf' first, else tdi-ai-testing won't resolve in-build."
  fi
  docker buildx build \
    ${PLATFORM_ARGS[@]+"${PLATFORM_ARGS[@]}"} \
    --build-arg BOT_SUITE="${BOT_SUITE}" \
    ${SECRET_ARGS[@]+"${SECRET_ARGS[@]}"} \
    --load \
    -t "${IMAGE}" \
    .
  [ -n "${JF_SECRET_FILE}" ] && rm -f "${JF_SECRET_FILE}"
else
  IMAGE="${REMOTE_IMAGE}"
  if [ "${NO_PULL:-0}" != "1" ]; then
    echo "🔑 Logging in to ECR (${ECR_REGISTRY}) with profile '${AWS_PROFILE}'"
    aws ecr get-login-password --region "${AWS_REGION}" --profile "${AWS_PROFILE}" \
      | docker login --username AWS --password-stdin "${ECR_REGISTRY}"
    echo "⬇️  Pulling ${IMAGE}"
    docker pull ${PLATFORM_ARGS[@]+"${PLATFORM_ARGS[@]}"} "${IMAGE}"
  fi
fi

# ---------------------------------------------------------------------------
# What to run inside the container (ENTRYPOINT decides gate vs pytest vs script)
# ---------------------------------------------------------------------------
RUN_ARGS=()
if [ $# -gt 0 ]; then
  RUN_ARGS=("$@")                       # explicit pytest args / script path
elif [ -n "${RUN_SCRIPT:-}" ]; then
  RUN_ARGS=("${RUN_SCRIPT}")            # alternate runner
fi
# else: no args → ENTRYPOINT runs bot_tests/<suite>/run_argo_pipeline_tests.py

# ---------------------------------------------------------------------------
# Env passed into the container. TEST_ENV is the only required knob; the runner
# derives SECRET_NAME_LOCATOR / BASE_URL / report paths from it.
# ---------------------------------------------------------------------------
DOCKER_ENV=(
  -e "TEST_ENV=${TEST_ENV}"
  -e "AWS_REGION=${AWS_REGION}"
  -e "AWS_PROFILE=${AWS_PROFILE}"
)
# Optional pass-throughs — only set if present in your shell.
for var in SECRET_NAME_LOCATOR BASE_URL SLACK_CHANNEL_ID S3_REPORT_BUCKET RUN_SCRIPT; do
  if [ -n "${!var:-}" ]; then
    DOCKER_ENV+=(-e "${var}=${!var}")
  fi
done

# ---------------------------------------------------------------------------
# Volume mounts: reports out, AWS creds in, optional local config/.env.
# ---------------------------------------------------------------------------
mkdir -p "$(pwd)/reports"
MOUNTS=(
  -v "$(pwd)/reports:/app/reports"
  -v "${HOME}/.aws:/root/.aws:ro"
)
if [ -f "$(pwd)/config/.env" ]; then
  MOUNTS+=(-v "$(pwd)/config/.env:/app/config/.env:ro")
  echo "config/.env → mounted"
fi

# Corporate-proxy SSL: behind Zscaler/a proxy, Slack's TLS chain is re-signed
# with a self-signed root, so slack_sdk fails with CERTIFICATE_VERIFY_FAILED.
# Mount a captured cert chain and point Python's TLS at it via SSL_CERT_FILE
# (slack_sdk uses urllib, which honors it). Generate the pem with
# `bash scripts/refresh_slack_cert.sh` (run it on THIS network so it captures
# the proxy's chain). CI runners aren't behind the proxy, so this is local-only.
if [ -f "$(pwd)/slackCerts.pem" ]; then
  MOUNTS+=(-v "$(pwd)/slackCerts.pem:/app/slackCerts.pem:ro")
  DOCKER_ENV+=(-e "SSL_CERT_FILE=/app/slackCerts.pem")
  echo "slackCerts.pem → mounted for Slack SSL (SSL_CERT_FILE set)"
fi

# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
echo "🚀 Image:   ${IMAGE}"
echo "   Suite:   ${BOT_SUITE}"
echo "   TEST_ENV:${TEST_ENV}"
if [ ${#RUN_ARGS[@]} -gt 0 ]; then
  echo "   Command: ${RUN_ARGS[*]}"
else
  echo "   Command: <ENTRYPOINT default> → bot_tests/${BOT_SUITE}/run_argo_pipeline_tests.py (ArgoCD gate)"
fi

docker run --rm \
  ${PLATFORM_ARGS[@]+"${PLATFORM_ARGS[@]}"} \
  "${DOCKER_ENV[@]}" \
  "${MOUNTS[@]}" \
  "${IMAGE}" \
  ${RUN_ARGS[@]+"${RUN_ARGS[@]}"}

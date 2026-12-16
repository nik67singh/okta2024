#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   ./build_and_push.sh    # builds & pushes all server images
# Environment:
#   AWS_REGION (default us-west-2)
#   PROJECT_NAME (default mcp)
#   IMAGE_TAG (default git sha or 'latest')
#   NO_CACHE (set to 1 to disable Docker cache)

AWS_REGION="${AWS_REGION:-us-west-2}"
PROJECT_NAME="${PROJECT_NAME:-mcp}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
NO_CACHE="${NO_CACHE:-0}"

# Set build flags
BUILD_FLAGS="--platform linux/amd64"
if [ "$NO_CACHE" = "1" ]; then
    echo "⚠️  NO_CACHE enabled - forcing fresh build"
    BUILD_FLAGS="$BUILD_FLAGS --no-cache --pull"
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVERS_DIR="${ROOT_DIR}/okta_mcp_servers"

# require aws & docker
command -v aws >/dev/null || { echo "aws CLI not found"; exit 1; }
command -v docker >/dev/null || { echo "docker not found"; exit 1; }

AWS_ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text --region "${AWS_REGION}")"
ECR_BASE="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

echo "Using AWS account ${AWS_ACCOUNT_ID}, region ${AWS_REGION}"
echo "ECR base: ${ECR_BASE}"
echo "Project: ${PROJECT_NAME}, tag: ${IMAGE_TAG}"

# Login to ECR
echo "Logging into ECR..."
aws ecr get-login-password --region "${AWS_REGION}" | docker login --username AWS --password-stdin "${ECR_BASE}"

# Loop servers
for d in "${SERVERS_DIR}"/*/; do
    [ -d "$d" ] || continue
    if [ ! -f "${d}/Dockerfile" ]; then
        echo "Skipping ${d} (no Dockerfile)"
    continue
    fi
    SERVER_NAME="$(basename "${d}")"
    REPO_NAME="${PROJECT_NAME}/${SERVER_NAME}"
    IMAGE="${ECR_BASE}/${REPO_NAME}:${IMAGE_TAG}"

    echo "----"
    echo "Processing server: ${SERVER_NAME}"
    echo "Repo: ${REPO_NAME}"
    # ensure repo exists
    if ! aws ecr describe-repositories --repository-names "${REPO_NAME}" --region "${AWS_REGION}" >/dev/null 2>&1 ; then
        echo "Creating ECR repo ${REPO_NAME}..."
        aws ecr create-repository --repository-name "${REPO_NAME}" --region "${AWS_REGION}" >/dev/null
    fi

    # Build
    echo "Building image ${IMAGE}..."
    docker buildx build $BUILD_FLAGS -t "${IMAGE}" "${d}"
    echo "Built ${IMAGE}"

    # Push
    echo "Pushing ${IMAGE}..."
    docker push "${IMAGE}"

    echo "Pushed ${IMAGE}"
done

echo "All images built & pushed."
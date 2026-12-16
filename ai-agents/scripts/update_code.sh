#!/usr/bin/env bash
set -euo pipefail

AWS_REGION="${AWS_REGION:?AWS_REGION required}"
CLUSTER_NAME="${CLUSTER_NAME:?CLUSTER_NAME required}"
PROJECT_NAME="${PROJECT_NAME:-mcp}"
IMAGE_TAG="${IMAGE_TAG:-latest}"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVERS_DIR="${ROOT_DIR}/okta_mcp_servers"

command -v jq >/dev/null || { echo "ERROR: jq is required."; exit 1; }

AWS_ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text --region "${AWS_REGION}")"
ECR_BASE="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

echo "Cluster: ${CLUSTER_NAME}"
echo "Image tag: ${IMAGE_TAG}"
echo "Account: ${AWS_ACCOUNT_ID}"
echo "---------"

UPDATED=0
SKIPPED=0

for d in "${SERVERS_DIR}"/*/; do
    [ -d "$d" ] || continue
    [ -f "${d}/Dockerfile" ] || { echo "Skip $(basename "$d") (no Dockerfile)"; continue; }

    SERVER_NAME="$(basename "${d}")"
    SERVICE_NAME="${SERVER_NAME//_/-}-service"
    NEW_IMAGE="${ECR_BASE}/${PROJECT_NAME}/${SERVER_NAME}:${IMAGE_TAG}"

    SERVICE_STATUS="$(aws ecs describe-services \
        --cluster "${CLUSTER_NAME}" \
        --services "${SERVICE_NAME}" \
        --query 'services[0].status' \
        --output text 2>/dev/null || echo "MISSING")"

    if [ "${SERVICE_STATUS}" != "ACTIVE" ]; then
        echo "⏭️  Skipping ${SERVICE_NAME} (service not found)."
        SKIPPED=$((SKIPPED+1))
        continue
    fi

    TASK_DEF_ARN="$(aws ecs describe-services \
        --cluster "${CLUSTER_NAME}" \
        --services "${SERVICE_NAME}" \
        --query 'services[0].taskDefinition' \
        --output text)"

    echo "Updating ${SERVICE_NAME}"
    echo "  Current task def: ${TASK_DEF_ARN}"
    echo "  New image: ${NEW_IMAGE}"

    RAW_JSON="$(aws ecs describe-task-definition \
        --task-definition "${TASK_DEF_ARN}" \
        --query 'taskDefinition' \
        --output json)"

    MODIFIED_JSON="$(echo "${RAW_JSON}" | jq --arg cname "${SERVER_NAME}" --arg img "${NEW_IMAGE}" '
        def updateImage:
        if any(.containerDefinitions[];.name==$cname) then
            .containerDefinitions |= map(if .name==$cname then .image=$img else . end)
        else
            .containerDefinitions[0].image = $img
        end;
        del(.status,
            .revision,
            .taskDefinitionArn,
            .requiresAttributes,
            .compatibilities,
            .registeredAt,
            .deregisteredAt,
            .registeredBy) | updateImage
    ')"

    NEW_TASK_DEF_ARN="$(aws ecs register-task-definition \
        --cli-input-json "${MODIFIED_JSON}" \
        --query 'taskDefinition.taskDefinitionArn' \
        --output text \
        --region "${AWS_REGION}")"

    aws ecs update-service \
        --cluster "${CLUSTER_NAME}" \
        --service "${SERVICE_NAME}" \
        --task-definition "${NEW_TASK_DEF_ARN}" \
        --force-new-deployment \
        --region "${AWS_REGION}" >/dev/null

    echo "  ✅ Deployed revision: ${NEW_TASK_DEF_ARN}"
    UPDATED=$((UPDATED+1))
done

echo "---------"
echo "Updated services: ${UPDATED}"
echo "Skipped (not found): ${SKIPPED}"
echo "Done."
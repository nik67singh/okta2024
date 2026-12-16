#!/usr/bin/env bash
set -euo pipefail

CLUSTER_NAME="${CLUSTER_NAME:-mcp-cluster}"
AWS_REGION="${AWS_REGION:-us-west-2}"

echo "Checking ECS cluster: $CLUSTER_NAME"

if ! aws ecs describe-clusters --clusters "$CLUSTER_NAME" --region "$AWS_REGION" --query 'clusters[0].status' --output text 2>/dev/null | grep -q ACTIVE; then
    echo "Creating cluster: $CLUSTER_NAME ..."
    aws ecs create-cluster --cluster-name "$CLUSTER_NAME" --region "$AWS_REGION" >/dev/null
    echo "Cluster created."
else
    echo "Skipping creation..Cluster already exists."
fi

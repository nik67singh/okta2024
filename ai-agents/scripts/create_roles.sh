#!/usr/bin/env bash
set -euo pipefail

ROLE_EXEC_NAME=${ROLE_EXEC_NAME:-ecsTaskExecutionRole}
ROLE_TASK_NAME=${ROLE_TASK_NAME:-ecsTaskRole}

echo "Creating ECS Execution Role (${ROLE_EXEC_NAME})..."
if ! aws iam get-role --role-name "$ROLE_EXEC_NAME" >/dev/null 2>&1; then
    aws iam create-role \
        --role-name "$ROLE_EXEC_NAME" \
        --assume-role-policy-document file://infra/iam-ecs.json
    aws iam attach-role-policy \
        --role-name "$ROLE_EXEC_NAME" \
        --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy
    echo "Execution role created."
else
    echo "Execution role already exists."
fi

echo "Creating ECS Task Role (${ROLE_TASK_NAME})..."
if ! aws iam get-role --role-name "$ROLE_TASK_NAME" >/dev/null 2>&1; then
    aws iam create-role \
        --role-name "$ROLE_TASK_NAME" \
        --assume-role-policy-document file://infra/iam-ecs.json
    echo "Task role created."
else
    echo "Task role already exists."
fi
echo "ECS Roles setup complete."

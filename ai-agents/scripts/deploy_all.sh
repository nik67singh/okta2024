#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   AWS_REGION=us-west-2 \
#   CLUSTER_NAME=okta-mcp-cluster \
#   SUBNET_IDS="subnet-aaa,subnet-bbb" \
#   SECURITY_GROUP_IDS="sg-aaa" \
#   EXECUTION_ROLE_ARN=arn:aws:iam::123:role/ecsTaskExecutionRole \
#   TASK_ROLE_ARN=arn:aws:iam::123:role/ecsTaskRole \
#   ALB_ARN=arn:aws:elasticloadbalancing:us-west-2:123:loadbalancer/app/my-alb/xyz \
#   ALB_LISTENER_ARN=arn:aws:elasticloadbalancing:us-west-2:123:listener/app/my-alb/xyz/abc \
#   ./scripts/deploy_all.sh

AWS_REGION="${AWS_REGION:-us-west-2}"
CLUSTER_NAME="${CLUSTER_NAME:-okta-mcp-cluster}"
PROJECT_NAME="${PROJECT_NAME:-mcp}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVERS_DIR="${ROOT_DIR}/okta_mcp_servers"
TEMPLATE_PATH="${ROOT_DIR}/config/task-def.template.json"
AWS_ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text --region "${AWS_REGION}")"
ECR_BASE="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

# ALB Integration (optional)
USE_ALB="${USE_ALB:-false}"
if [ -n "${ALB_ARN:-}" ] && [ -n "${ALB_LISTENER_ARN:-}" ]; then
    USE_ALB="true"
    echo "Using existing ALB: ${ALB_ARN}"
    
    # Get VPC ID from ALB
    VPC_ID=$(aws elbv2 describe-load-balancers \
        --load-balancer-arns "${ALB_ARN}" \
        --region "${AWS_REGION}" \
        --query 'LoadBalancers[0].VpcId' \
        --output text)
    
    # Get ALB security group
    ALB_SG_ID=$(aws elbv2 describe-load-balancers \
        --load-balancer-arns "${ALB_ARN}" \
        --region "${AWS_REGION}" \
        --query 'LoadBalancers[0].SecurityGroups[0]' \
        --output text)
    
    echo "ALB VPC: ${VPC_ID}, ALB Security Group: ${ALB_SG_ID}"
    
    # Update ECS security group to allow traffic from ALB
    echo "Updating ECS security group to allow ALB traffic..."
    IFS=',' read -ra SG_ARRAY <<< "${SECURITY_GROUP_IDS}"
    for sg in "${SG_ARRAY[@]}"; do
        aws ec2 authorize-security-group-ingress \
            --group-id "${sg}" \
            --protocol tcp \
            --port 80 \
            --source-group "${ALB_SG_ID}" \
            --region "${AWS_REGION}" 2>/dev/null || echo "Rule may already exist for ${sg}"
    done
fi

# Verify requirements
command -v envsubst >/dev/null || { echo "Please install gettext (for envsubst)."; exit 1; }
[ -f "$TEMPLATE_PATH" ] || { echo "Template file missing: $TEMPLATE_PATH"; exit 1; }

if [ -z "${SUBNET_IDS:-}" ] || [ -z "${SECURITY_GROUP_IDS:-}" ]; then
    echo "ERROR: You must set SUBNET_IDS and SECURITY_GROUP_IDS."
    exit 1
fi

if [ -z "${EXECUTION_ROLE_ARN:-}" ]; then
    echo "ERROR: You must set EXECUTION_ROLE_ARN (task execution role ARN)."
    exit 1
fi

# Ensure ECS cluster exists
if ! aws ecs describe-clusters --clusters "${CLUSTER_NAME}" --region "${AWS_REGION}" --query 'clusters[0].status' --output text 2>/dev/null | grep -q ACTIVE; then
    echo "Creating ECS cluster ${CLUSTER_NAME}..."
    aws ecs create-cluster --cluster-name "${CLUSTER_NAME}" --region "${AWS_REGION}" >/dev/null
fi

# Deploy all servers
DEPLOYED_SERVICES=()
PRIORITY="${PRIORITY_START:-100}"

for d in "${SERVERS_DIR}"/*/; do
    [ -d "$d" ] || continue
    if [ ! -f "${d}/Dockerfile" ]; then
        echo "Skipping ${d} (no Dockerfile)"
        continue
    fi

    SERVER_NAME="$(basename "${d}")"
    # Replace underscores with hyphens in server name for AWS resources
    SERVER_NAME_CLEAN="${SERVER_NAME//_/-}"
    REPO_NAME="${PROJECT_NAME}/${SERVER_NAME}"
    IMAGE="${ECR_BASE}/${REPO_NAME}:${IMAGE_TAG}"
    LOG_GROUP="${SERVER_NAME}"
    SERVICE_NAME="${SERVER_NAME_CLEAN}-service"
    TASK_FAMILY="${SERVER_NAME_CLEAN}-family"
    CONTAINER_NAME="${SERVER_NAME}"

    # Load optional deploy.env overrides
    if [ -f "${d}/deploy.env" ]; then
        # shellcheck disable=SC1090
        source "${d}/deploy.env"
    fi

    CPU="${CPU:-2048}"
    MEMORY="${MEMORY:-2048}"
    DESIRED_COUNT="${DESIRED_COUNT:-1}"
    PORT="${PORT:-8080}"  
    CONTAINER_NAME="${CONTAINER_NAME:-${SERVER_NAME}}"
    TASK_FAMILY="${TASK_FAMILY:-${SERVER_NAME_CLEAN}-task}"
    
    # ALB-specific settings
    HEALTH_CHECK_PATH="${HEALTH_CHECK_PATH:-/health}"
    PATH_PATTERN="${PATH_PATTERN:-/${SERVER_NAME}*}"
    TARGET_GROUP_NAME="${PROJECT_NAME}-${SERVER_NAME_CLEAN}-tg"

    echo "----"
    echo "Deploying ${SERVER_NAME} using image ${IMAGE}"

    # Build ENVIRONMENT_JSON from env.list if present
    ENVIRONMENT_JSON="[]"
    if [ -f "${d}/env.list" ]; then
        ENV_ITEMS=""
        while IFS= read -r line || [ -n "$line" ]; do
            line="${line%%#*}"
            line="$(echo "$line" | sed 's/^[ \t]*//;s/[ \t]*$//')"
            [ -z "$line" ] && continue
            IFS='=' read -r KEY VAL <<< "$line"
            VAL_ESCAPED="$(printf '%s' "$VAL" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().strip()))')"
            ENV_ITEMS="${ENV_ITEMS}{\"name\":\"${KEY}\",\"value\":${VAL_ESCAPED}},"
        done < "${d}/env.list"
        ENV_ITEMS="${ENV_ITEMS%,}"
        ENVIRONMENT_JSON="[${ENV_ITEMS}]"
    fi

    # Create CloudWatch log group if missing
    aws logs describe-log-groups --log-group-name-prefix "/ecs/${LOG_GROUP}" --region "${AWS_REGION}" \
        | grep -q "/ecs/${LOG_GROUP}" || \
        aws logs create-log-group --log-group-name "/ecs/${LOG_GROUP}" --region "${AWS_REGION}" >/dev/null 2>&1 || true

    # ALB Integration: Create target group and listener rule
    TG_ARN=""
    if [ "${USE_ALB}" = "true" ]; then
        echo "Creating target group for ${SERVER_NAME}..."
        TG_ARN=$(aws elbv2 create-target-group \
            --name "${TARGET_GROUP_NAME}" \
            --protocol HTTP \
            --port "${PORT}" \
            --vpc-id "${VPC_ID}" \
            --target-type ip \
            --health-check-path "${HEALTH_CHECK_PATH}" \
            --health-check-interval-seconds 30 \
            --health-check-timeout-seconds 5 \
            --healthy-threshold-count 2 \
            --unhealthy-threshold-count 3 \
            --region "${AWS_REGION}" \
            --query 'TargetGroups[0].TargetGroupArn' \
            --output text 2>/dev/null || \
            aws elbv2 describe-target-groups \
                --names "${TARGET_GROUP_NAME}" \
                --region "${AWS_REGION}" \
                --query 'TargetGroups[0].TargetGroupArn' \
                --output text)

        echo "Target Group ARN: ${TG_ARN}"

        # Create ALB listener rule for this service
        echo "Creating ALB listener rule for ${SERVER_NAME} (priority: ${PRIORITY})..."
        aws elbv2 create-rule \
            --listener-arn "${ALB_LISTENER_ARN}" \
            --priority "${PRIORITY}" \
            --conditions Field=path-pattern,Values="${PATH_PATTERN}" \
            --actions Type=forward,TargetGroupArn="${TG_ARN}" \
            --region "${AWS_REGION}" >/dev/null 2>&1 || echo "Rule may already exist"
        
        PRIORITY=$((PRIORITY + 1))
    fi

    # Export variables for envsubst
    export TASK_FAMILY CONTAINER_NAME IMAGE CPU MEMORY PORT AWS_REGION LOG_GROUP EXECUTION_ROLE_ARN TASK_ROLE_ARN ENVIRONMENT_JSON

    # Render final task definition JSON
    TASK_DEF_RENDERED=$(envsubst < "${TEMPLATE_PATH}")

    # Register task definition
    echo "Registering ECS Task Definition for ${SERVER_NAME}..."
    TASK_DEF_ARN=$(aws ecs register-task-definition \
        --cli-input-json "${TASK_DEF_RENDERED}" \
        --query 'taskDefinition.taskDefinitionArn' \
        --output text \
        --region "${AWS_REGION}")

    echo "Registered: ${TASK_DEF_ARN}"

    ECS_SERVICE_STATUS=$(aws ecs describe-services \
    --cluster "${CLUSTER_NAME}" \
    --services "${SERVICE_NAME}"  \
    --query 'services[0].status' \
    --output text 2>/dev/null || echo "MISSING")

    # Check if ECS service exists and create/update
    if [ "$ECS_SERVICE_STATUS" != "ACTIVE" ]; then
        echo "Creating new ECS service: ${SERVICE_NAME}"
        
        # Create service with or without ALB
        if [ "${USE_ALB}" = "true" ] && [ -n "${TG_ARN}" ]; then
            echo "Integrating with ALB target group..."
            aws ecs create-service \
                --cluster "${CLUSTER_NAME}" \
                --service-name "${SERVICE_NAME}" \
                --task-definition "${TASK_DEF_ARN}" \
                --desired-count "${DESIRED_COUNT}" \
                --launch-type FARGATE \
                --network-configuration "awsvpcConfiguration={subnets=[${SUBNET_IDS}],securityGroups=[${SECURITY_GROUP_IDS}],assignPublicIp=ENABLED}" \
                --load-balancers targetGroupArn="${TG_ARN}",containerName="${CONTAINER_NAME}",containerPort="${PORT}" \
                --region "${AWS_REGION}" >/dev/null
        else
            aws ecs create-service \
                --cluster "${CLUSTER_NAME}" \
                --service-name "${SERVICE_NAME}" \
                --task-definition "${TASK_DEF_ARN}" \
                --desired-count "${DESIRED_COUNT}" \
                --launch-type FARGATE \
                --network-configuration "awsvpcConfiguration={subnets=[${SUBNET_IDS}],securityGroups=[${SECURITY_GROUP_IDS}],assignPublicIp=ENABLED}" \
                --region "${AWS_REGION}" >/dev/null
        fi
    else
        echo "Updating ECS service ${SERVICE_NAME} to new task definition..."
        aws ecs update-service \
            --cluster "${CLUSTER_NAME}" \
            --service "${SERVICE_NAME}" \
            --task-definition "${TASK_DEF_ARN}" \
            --force-new-deployment \
            --region "${AWS_REGION}" >/dev/null
    fi

    echo "✅ ${SERVER_NAME} deployed successfully."
    
    if [ "${USE_ALB}" = "true" ]; then
        DEPLOYED_SERVICES+=("${SERVER_NAME}:${PATH_PATTERN}")
    fi
done

echo "🎉 All servers deployed."

if [ "${USE_ALB}" = "true" ]; then
    # Get ALB DNS name
    ALB_DNS=$(aws elbv2 describe-load-balancers \
        --load-balancer-arns "${ALB_ARN}" \
        --region "${AWS_REGION}" \
        --query 'LoadBalancers[0].DNSName' \
        --output text)
    
    echo ""
    echo "🌐 ALB URL: http://${ALB_DNS}"
    echo ""
    echo "📋 Service endpoints:"
    for service in "${DEPLOYED_SERVICES[@]}"; do
        IFS=':' read -r name pattern <<< "$service"
        echo "  ${name}: http://${ALB_DNS}${pattern//\*/}"
    done
fi
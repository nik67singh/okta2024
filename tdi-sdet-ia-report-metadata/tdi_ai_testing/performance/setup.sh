#!/usr/bin/env bash
# Set up infra for running load_distributed.py.
#
# This infra backs tdi_ai_testing/performance/load_distributed.py, kept alongside
# Locust so it can give each simulated client a genuinely distinct source IP (one
# ECS task = one ENI) — something Locust's many-users-per-worker architecture can't
# cheaply do. See load_distributed.py's module docstring for the full rationale.
#
# FROZEN: no further tooling/infra investment is being made here. Near-term
# deprecation candidate if that doesn't change, in favor of consolidating all load
# testing onto Locust.
#!/usr/bin/env bash
set -euo pipefail

INVOKE_DIR="$(pwd)"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

ACCOUNT_ID="020125249763"
REGION="us-west-2"

AGENT="external_cs"
SETUP_INFRA=false

usage() {
  cat <<EOF
Usage: $0 --agent <name>

Options:
  --agent <name>   Agent to set up (e.g. external_cs, okta_one)
  --setup-infra    Whether to also provision infra (only needs to be run once)
  -h, --help       Show this help
EOF
  exit 0
}

while [[ $# -gt 0 ]]; do
  case $1 in
    --agent)          AGENT="$2"; shift 2 ;;
    --setup-infra)    SETUP_INFRA=true; shift ;;
    -h|--help)  usage ;;
    *) echo "Unknown option: $1"; usage ;;
  esac
done

_profile_vars=$(PYTHONPATH="$REPO_ROOT" python3 - "$AGENT" <<'EOF'
import sys
import os
from tdi_ai_testing.locust.config_loader import load_profile

agent = sys.argv[1]
base_dir = os.environ.get("LOCUST_BASE_DIR", f"bot_tests/{agent}/locust")
config_path = os.environ.get("LOCUST_CONFIG_PATH", f"{base_dir}/load_profile.yml")
profile = load_profile(config_path)
print(f"LOCUST_BASE_DIR={base_dir}")
print(f"QUERIES_SOURCE={profile['queries_source']}")
print(f"AGENT_SLUG={profile['agent']['slug']}")
print(f"REPORT_BUCKET={profile['reporting']['bucket']}")
auth = profile.get("auth", {})
print(f"AUTH_SECRET_NAME={auth.get('secret_name', '') if auth.get('method') == 'cookie' else ''}")
EOF
)
eval "$_profile_vars"

ECR_REPO="tdi-sdet-ia-${AGENT_SLUG}"
CLUSTER="tdi-load-test-${AGENT_SLUG}"
TASK_DEF_FAMILY="tdi-load-worker-${AGENT_SLUG}"
ECR_URI="${ACCOUNT_ID}.dkr.ecr.${REGION}.amazonaws.com/${ECR_REPO}"

EXECUTION_ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/ecsTaskExecutionRole-${AGENT_SLUG}"

TASK_ROLE="tdi-load-task-role-${AGENT_SLUG}"
LOG_GROUP="/ecs/tdi-load-worker-${AGENT_SLUG}"
TASK_ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/${TASK_ROLE}"

if [[ "$SETUP_INFRA" == "true" ]]; then
  echo "==> Agent: $AGENT (slug: $AGENT_SLUG)"

  echo "==> Creating ECR repository ($ECR_REPO)"
  aws ecr create-repository --repository-name "$ECR_REPO" --region "$REGION" 2>/dev/null || echo "  (already exists)"
fi

echo "==> Building and pushing Docker image"
aws ecr get-login-password --region "$REGION" | \
  docker login --username AWS --password-stdin "$ECR_URI"
docker build --platform linux/arm64 \
  -f "$SCRIPT_DIR/Dockerfile" \
  --build-context tdi_ai_testing_src="$SCRIPT_DIR/.." \
  --build-arg AGENT_NAME="$AGENT" \
  --build-arg QUERIES_SOURCE="$QUERIES_SOURCE" \
  --build-arg LOCUST_BASE_DIR="$LOCUST_BASE_DIR" \
  --build-arg PERFORMANCE_BASE_DIR=${PERFORMANCE_BASE_DIR:-bot_tests/$AGENT/performance} \
  -t "$ECR_REPO" "$INVOKE_DIR"
docker tag "$ECR_REPO":latest "$ECR_URI":latest
docker push "$ECR_URI":latest

if [[ "$SETUP_INFRA" == "true" ]]; then
  echo "==> Creating ECS cluster ($CLUSTER)"
  aws ecs create-cluster --cluster-name "$CLUSTER" --region "$REGION" 2>/dev/null || echo "  (already exists)"

  echo "==> Creating CloudWatch log group ($LOG_GROUP)"
  aws logs create-log-group --log-group-name "$LOG_GROUP" --region "$REGION" 2>/dev/null || echo "  (already exists)"

  echo "==> Creating IAM task role ($TASK_ROLE)"
  aws iam create-role \
    --role-name "$TASK_ROLE" \
    --assume-role-policy-document '{
      "Version":"2012-10-17",
      "Statement":[{
        "Effect":"Allow",
        "Principal":{"Service":"ecs-tasks.amazonaws.com"},
        "Action":"sts:AssumeRole"
      }]
    }' 2>/dev/null || echo "  (role already exists)"

  echo "==> Scoping S3 access to s3://${REPORT_BUCKET}/*"
  aws iam put-role-policy \
    --role-name "$TASK_ROLE" \
    --policy-name "${TASK_ROLE}-s3" \
    --policy-document '{
      "Version":"2012-10-17",
      "Statement":[{
        "Effect":"Allow",
        "Action":["s3:GetObject","s3:PutObject"],
        "Resource":"arn:aws:s3:::'"${REPORT_BUCKET}"'/*"
      }]
    }'

  aws iam attach-role-policy \
    --role-name "$TASK_ROLE" \
    --policy-arn arn:aws:iam::aws:policy/CloudWatchLogsFullAccess 2>/dev/null || true

  if [[ -n "$AUTH_SECRET_NAME" ]]; then
    echo "==> Scoping Secrets Manager access to secret ($AUTH_SECRET_NAME)"
    aws iam put-role-policy \
      --role-name "$TASK_ROLE" \
      --policy-name "${TASK_ROLE}-secrets" \
      --policy-document '{
        "Version":"2012-10-17",
        "Statement":[{
          "Effect":"Allow",
          "Action":"secretsmanager:GetSecretValue",
          "Resource":"arn:aws:secretsmanager:'"${REGION}:${ACCOUNT_ID}"':secret:'"${AUTH_SECRET_NAME}"'-*"
        }]
      }'
  else
    echo "==> Agent does not use cookie auth — skipping Secrets Manager access"
  fi

  echo "==> Registering ECS task definition ($TASK_DEF_FAMILY)"
  TASK_DEF_JSON=$(mktemp)
  trap 'rm -f "$TASK_DEF_JSON"' EXIT
  cat > "$TASK_DEF_JSON" <<EOF
{
  "family": "${TASK_DEF_FAMILY}",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "512",
  "memory": "1024",
  "runtimePlatform": {
    "cpuArchitecture": "ARM64",
    "operatingSystemFamily": "LINUX"
  },
  "executionRoleArn": "${EXECUTION_ROLE_ARN}",
  "taskRoleArn": "${TASK_ROLE_ARN}",
  "containerDefinitions": [
    {
      "name": "load-worker",
      "image": "${ECR_URI}:latest",
      "essential": true,
      "environment": [
        {"name": "AWS_REGION",         "value": "${REGION}"},
        {"name": "TEST_ENV",           "value": "DEV"},
        {"name": "PYTHONPATH",         "value": "/pkgs"},
        {"name": "LOCUST_CONFIG_PATH", "value": "/mnt/load_profile.yml"},
        {"name": "QUERIES_PATH",       "value": "/mnt/load_queries.json"}
      ],
      "logConfiguration": {
        "logDriver": "awslogs",
        "options": {
          "awslogs-group":         "${LOG_GROUP}",
          "awslogs-region":        "${REGION}",
          "awslogs-stream-prefix": "worker",
          "awslogs-create-group":  "true"
        }
      }
    }
  ]
}
EOF
  aws ecs register-task-definition \
    --cli-input-json "file://${TASK_DEF_JSON}" \
    --region "$REGION" > /dev/null
fi

echo ""
echo "Deploy complete."
echo "To see run instructions, run:"
echo "  tdi-load-distributed help run"

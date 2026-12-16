#!/bin/bash
# Deploy to ECS / update Lambda / etc.
# Usage: ./deploy.sh <ENVIRONMENT>

set -e

ENVIRONMENT=${1:?"ENVIRONMENT required (dev|uat|prod)"}

echo "Deploying to: $ENVIRONMENT"

# TODO: run alembic migrations first
# TODO: alembic upgrade head

# TODO: update ECS service or Lambda function
# TODO: aws ecs update-service --cluster ... --service ... --force-new-deployment
echo "Deploy complete: $ENVIRONMENT"

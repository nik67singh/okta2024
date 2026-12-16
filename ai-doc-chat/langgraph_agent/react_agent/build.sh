#!/bin/bash

# Build script for ReAct Agent
# Builds and pushes Docker image to AWS ECR for deployment

set -e

# Configuration
AWS_ACCOUNT_ID="${AWS_ACCOUNT_ID:-050752611625}"
AWS_REGION="${AWS_REGION:-us-west-2}"
AWS_PROFILE="${AWS_PROFILE:-PowerUser-050752611625}"
ECR_REPOSITORY="${ECR_REPOSITORY:-langgraph-react-agent}"
IMAGE_TAG="${IMAGE_TAG:-latest}"

while [[ $# -gt 0 ]]; do
    case $1 in
        --account-id)
            AWS_ACCOUNT_ID="$2"
            shift 2
            ;;
        --profile)
            AWS_PROFILE="$2"
            shift 2
            ;;
        --region)
            AWS_REGION="$2"
            shift 2
            ;;
        --repository)
            ECR_REPOSITORY="$2"
            shift 2
            ;;
        --tag)
            IMAGE_TAG="$2"
            shift 2
            ;;
        --help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --account-id ID    AWS Account ID (default: 050752611625)"
            echo "  --profile NAME     AWS CLI Profile (default: PowerUser-050752611625)"
            echo "  --region REGION    AWS Region (default: us-west-2)"
            echo "  --repository NAME  ECR Repository (default: langgraph-react-agent)"
            echo "  --tag TAG          Image tag (default: latest)"
            echo "  --help             Show this help message"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}Starting build process for ReAct Agent${NC}"
echo "Configuration:"
echo "  AWS Account: ${AWS_ACCOUNT_ID}"
echo "  Region: ${AWS_REGION}"
echo "  Repository: ${ECR_REPOSITORY}"
echo "  Tag: ${IMAGE_TAG}"
echo ""

# Step 1: AWS SSO Login
echo -e "${YELLOW}Step 1: AWS SSO Login${NC}"
aws sts get-caller-identity --profile ${AWS_PROFILE} > /dev/null 2>&1
if [ $? -eq 0 ]; then
    echo -e "${GREEN}AWS Profile is setup ${NC}"
else
    echo -e "${RED}AWS SSO Not logged in. Please use `aws configure sso to` login into aws${NC}"
    exit 1
fi
echo ""

# Step 2: ECR Login
echo -e "${YELLOW}Step 2: ECR Docker Login${NC}"
aws ecr get-login-password --region ${AWS_REGION} --profile ${AWS_PROFILE} | \
    docker login --username AWS --password-stdin ${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com
if [ $? -eq 0 ]; then
    echo -e "${GREEN}ECR login successful${NC}"
else
    echo -e "${RED}ECR login failed${NC}"
    exit 1
fi
echo ""

# Step 3: Build Docker image using LangGraph
echo -e "${YELLOW}Step 3: Building Docker image with LangGraph${NC}"
langgraph build -t ${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${ECR_REPOSITORY}:${IMAGE_TAG} --platform linux/amd64
if [ $? -eq 0 ]; then
    echo -e "${GREEN}Docker image built successfully${NC}"
else
    echo -e "${RED}Docker build failed${NC}"
    exit 1
fi
echo ""

# Step 4: Push to ECR
echo -e "${YELLOW}Step 4: Pushing Docker image to ECR${NC}"
docker push ${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${ECR_REPOSITORY}:${IMAGE_TAG}
if [ $? -eq 0 ]; then
    echo -e "${GREEN}Docker image pushed successfully${NC}"
else
    echo -e "${RED}Docker push failed${NC}"
    exit 1
fi
echo ""

echo -e "${GREEN}Build and deployment complete!${NC}"
echo "Image: ${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${ECR_REPOSITORY}:${IMAGE_TAG}"

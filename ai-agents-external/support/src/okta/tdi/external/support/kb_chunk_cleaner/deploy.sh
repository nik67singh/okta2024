#!/bin/bash
set -e

# AWS Lambda Deployment Script for Bedrock Chunk Cleaner
# Usage: ./deploy.sh [dev|prod]
#
# Prerequisites:
#   - AWS CLI configured with appropriate profile
#   - Python 3.11+ available
#   - pip available

ENVIRONMENT="${1:-dev}"
FUNCTION_NAME="bedrock-chunk-cleaner"
REGION="us-west-2"

case "${ENVIRONMENT}" in
    dev)
        ACCOUNT_ID="334602727034"
        ;;
    prod)
        ACCOUNT_ID="322533970781"
        ;;
    *)
        echo "ERROR: Unknown environment '${ENVIRONMENT}'. Use: dev or prod"
        exit 1
        ;;
esac

ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/bedrock-chunk-cleaner-role"
ARCHIVE_BUCKET="ai-agents-external-${ENVIRONMENT}-us-west-2-${ACCOUNT_ID}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=========================================="
echo "Bedrock Chunk Cleaner - Lambda Deployment"
echo "=========================================="
echo "Function: ${FUNCTION_NAME}"
echo "Environment: ${ENVIRONMENT}"
echo "Region: ${REGION}"
echo "Account: ${ACCOUNT_ID}"
echo "Archive Bucket: ${ARCHIVE_BUCKET}"
echo ""

# Step 1: Create deployment package
echo "Step 1: Creating deployment package..."
WORK_DIR=$(mktemp -d)
trap "rm -rf ${WORK_DIR}" EXIT

pip install -r "${SCRIPT_DIR}/requirements.txt" -t "${WORK_DIR}/package/" --quiet

cp -r "${SCRIPT_DIR}/bedrock_chunk_cleaner" "${WORK_DIR}/package/"
cp "${SCRIPT_DIR}/handler.py" "${WORK_DIR}/package/"

echo "Downloading NLTK data..."
python3 - <<EOF
import nltk
import os
nltk_data_dir = os.path.join('${WORK_DIR}/package', 'nltk_data')
os.makedirs(nltk_data_dir, exist_ok=True)
nltk.data.path.append(nltk_data_dir)
nltk.download('punkt_tab', download_dir=nltk_data_dir, quiet=True)
nltk.download('stopwords', download_dir=nltk_data_dir, quiet=True)
EOF

DEPLOYMENT_ZIP="${WORK_DIR}/deployment.zip"
cd "${WORK_DIR}/package"
zip -r "${DEPLOYMENT_ZIP}" . -q
cd "${SCRIPT_DIR}"

echo "Package created: $(du -h ${DEPLOYMENT_ZIP} | cut -f1)"
echo ""

# Step 2: Create IAM role (if doesn't exist)
echo "Step 2: Checking IAM role..."
if aws iam get-role --role-name bedrock-chunk-cleaner-role --region ${REGION} 2>/dev/null; then
    echo "IAM role exists"
else
    echo "Creating IAM role..."

    TRUST_POLICY=$(cat <<'TRUST'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Service": "lambda.amazonaws.com"
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
TRUST
)

    aws iam create-role \
        --role-name bedrock-chunk-cleaner-role \
        --assume-role-policy-document "${TRUST_POLICY}" \
        --region ${REGION}

    aws iam attach-role-policy \
        --role-name bedrock-chunk-cleaner-role \
        --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole \
        --region ${REGION}

    S3_POLICY=$(cat <<S3POLICY
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "s3:GetObject",
        "s3:PutObject"
      ],
      "Resource": [
        "arn:aws:s3:::ai-agents-external-${ENVIRONMENT}-us-west-2-${ACCOUNT_ID}/*"
      ]
    }
  ]
}
S3POLICY
)

    aws iam put-role-policy \
        --role-name bedrock-chunk-cleaner-role \
        --policy-name s3-access \
        --policy-document "${S3_POLICY}" \
        --region ${REGION}

    echo "IAM role created"
    echo "Waiting 10 seconds for IAM propagation..."
    sleep 10
fi
echo ""

# Step 3: Create or update Lambda function
echo "Step 3: Deploying Lambda function..."
if aws lambda get-function --function-name ${FUNCTION_NAME} --region ${REGION} 2>/dev/null; then
    echo "Updating existing function..."
    aws lambda update-function-code \
        --function-name ${FUNCTION_NAME} \
        --zip-file fileb://${DEPLOYMENT_ZIP} \
        --region ${REGION}

    aws lambda update-function-configuration \
        --function-name ${FUNCTION_NAME} \
        --timeout 300 \
        --memory-size 512 \
        --environment "Variables={ARCHIVE_BUCKET=${ARCHIVE_BUCKET},NLTK_DATA=/var/task/nltk_data}" \
        --region ${REGION}

    echo "Function updated"
else
    echo "Creating new function..."
    aws lambda create-function \
        --function-name ${FUNCTION_NAME} \
        --runtime python3.11 \
        --role ${ROLE_ARN} \
        --handler handler.lambda_handler \
        --zip-file fileb://${DEPLOYMENT_ZIP} \
        --timeout 300 \
        --memory-size 512 \
        --environment "Variables={ARCHIVE_BUCKET=${ARCHIVE_BUCKET},NLTK_DATA=/var/task/nltk_data}" \
        --region ${REGION}

    echo "Function created"
fi

LAMBDA_ARN=$(aws lambda get-function --function-name ${FUNCTION_NAME} --region ${REGION} --query 'Configuration.FunctionArn' --output text)
echo ""

# Step 4: Grant Bedrock permission to invoke Lambda
echo "Step 4: Granting Bedrock invoke permission..."
aws lambda add-permission \
    --function-name ${FUNCTION_NAME} \
    --statement-id bedrock-kb-invoke \
    --action lambda:InvokeFunction \
    --principal bedrock.amazonaws.com \
    --source-account ${ACCOUNT_ID} \
    --source-arn "arn:aws:bedrock:${REGION}:${ACCOUNT_ID}:knowledge-base/*" \
    --region ${REGION} 2>/dev/null || echo "Permission already exists"

echo "Permission granted"
echo ""

# Done
echo "=========================================="
echo "Deployment Complete!"
echo "=========================================="
echo ""
echo "Lambda ARN: ${LAMBDA_ARN}"
echo ""
echo "Next Steps:"
echo "1. Configure KB to use this Lambda for POST_CHUNKING transformation"
echo "2. Start ingestion job:"
echo "   PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.kb_ingestion \\"
echo "     --knowledge-base-id <KB_ID> \\"
echo "     --data-source-id <DATA_SOURCE_ID>"
echo ""
echo "3. Monitor CloudWatch logs:"
echo "   aws logs tail /aws/lambda/${FUNCTION_NAME} --follow --region ${REGION}"
echo ""

#!/bin/bash
set -e

# Cleanup Lambda and IAM Resources for Bedrock Chunk Cleaner
# Usage: ./cleanup_lambda.sh [dev|prod]

ENVIRONMENT="${1:-dev}"
FUNCTION_NAME="bedrock-chunk-cleaner"
ROLE_NAME="bedrock-chunk-cleaner-role"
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

echo "=========================================="
echo "Cleaning Up Lambda and IAM Resources"
echo "=========================================="
echo "Function: ${FUNCTION_NAME}"
echo "Role: ${ROLE_NAME}"
echo "Environment: ${ENVIRONMENT}"
echo "Region: ${REGION}"
echo "Account: ${ACCOUNT_ID}"
echo ""

# Step 1: Delete Lambda function
echo "Step 1: Deleting Lambda function..."
if aws lambda get-function --function-name ${FUNCTION_NAME} --region ${REGION} 2>/dev/null; then
    aws lambda delete-function \
        --function-name ${FUNCTION_NAME} \
        --region ${REGION}
    echo "  Lambda function deleted"
else
    echo "  Lambda function not found (already deleted)"
fi
echo ""

# Step 2: Detach IAM policies
echo "Step 2: Detaching IAM policies..."
if aws iam get-role --role-name ${ROLE_NAME} --region ${REGION} 2>/dev/null; then
    aws iam detach-role-policy \
        --role-name ${ROLE_NAME} \
        --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole \
        --region ${REGION} 2>/dev/null || echo "  Managed policy already detached"

    aws iam delete-role-policy \
        --role-name ${ROLE_NAME} \
        --policy-name s3-access \
        --region ${REGION} 2>/dev/null || echo "  Inline policy already deleted"

    echo "  IAM policies detached"
else
    echo "  IAM role not found (already deleted)"
fi
echo ""

# Step 3: Delete IAM role
echo "Step 3: Deleting IAM role..."
if aws iam get-role --role-name ${ROLE_NAME} --region ${REGION} 2>/dev/null; then
    aws iam delete-role \
        --role-name ${ROLE_NAME} \
        --region ${REGION}
    echo "  IAM role deleted"
else
    echo "  IAM role not found (already deleted)"
fi
echo ""

# Step 4: Check S3 intermediate files
echo "Step 4: Checking S3 intermediate files..."
S3_COUNT=$(aws s3 ls s3://ai-agents-external-${ENVIRONMENT}-us-west-2-${ACCOUNT_ID}/kb-transformations/ --recursive --region ${REGION} 2>/dev/null | wc -l || echo "0")

if [ "$S3_COUNT" -gt "0" ]; then
    echo "  Found ${S3_COUNT} files in kb-transformations/"
    echo "  To delete them, run:"
    echo "    aws s3 rm s3://ai-agents-external-${ENVIRONMENT}-us-west-2-${ACCOUNT_ID}/kb-transformations/ --recursive"
else
    echo "  No intermediate files found"
fi
echo ""

# Step 5: Check CloudWatch log group
echo "Step 5: Checking CloudWatch log group..."
if aws logs describe-log-groups --log-group-name-prefix /aws/lambda/${FUNCTION_NAME} --region ${REGION} --query 'logGroups[0]' 2>/dev/null | grep -q "logGroupName"; then
    echo "  CloudWatch log group exists: /aws/lambda/${FUNCTION_NAME}"
    echo "  To delete it, run:"
    echo "    aws logs delete-log-group --log-group-name /aws/lambda/${FUNCTION_NAME} --region ${REGION}"
else
    echo "  No log group found"
fi
echo ""

echo "=========================================="
echo "Cleanup Complete!"
echo "=========================================="
echo ""
echo "What was deleted:"
echo "  - Lambda function: ${FUNCTION_NAME}"
echo "  - IAM role: ${ROLE_NAME}"
echo ""
echo "What was NOT deleted (manual cleanup if needed):"
echo "  - S3 intermediate files: kb-transformations/"
echo "  - CloudWatch logs: /aws/lambda/${FUNCTION_NAME}"
echo ""

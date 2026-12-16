#!/bin/sh
set -e

PROFILE_NAME=okta-bt-ia-devprod-cicd
REGION=us-west-2
AWS_ACCOUNT_ID=020125249763
REPOSITORY_NAME=tdi-sdet-ia

NEW_VERSION=$(date +%Y%m%d%H%M%S)
docker tag $REPOSITORY_NAME:latest $REPOSITORY_NAME:$NEW_VERSION

docker tag $REPOSITORY_NAME:$NEW_VERSION $AWS_ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/$REPOSITORY_NAME:$NEW_VERSION
docker tag $REPOSITORY_NAME:$NEW_VERSION $AWS_ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/$REPOSITORY_NAME:latest
echo Docker tag for AWS ECR done!

echo SSO Docker Login
aws ecr get-login-password --region $REGION --profile $PROFILE_NAME | docker login --username AWS --password-stdin $AWS_ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com

echo Create Repo in AWS ECR if not exist
aws ecr describe-repositories --registry-id $AWS_ACCOUNT_ID --repository-names $REPOSITORY_NAME --region $REGION --profile $PROFILE_NAME > /dev/null 2>&1 || \
  aws ecr create-repository --registry-id $AWS_ACCOUNT_ID --repository-name $REPOSITORY_NAME --region $REGION --profile $PROFILE_NAME --no-cli-pager

docker push $AWS_ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/$REPOSITORY_NAME:$NEW_VERSION
docker push $AWS_ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/$REPOSITORY_NAME:latest

echo Inspecting New Image
docker image inspect $AWS_ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/$REPOSITORY_NAME:$NEW_VERSION
echo Docker push to ECR done!
#!/bin/bash

# ADA stands for AWS Developer Authentication.

PS3="Select AWS Profile: "

read -r -a profiles <<< $(aws configure list-profiles)

select profile in "${profiles[@]}"
do
  if [ -z "$profile" ]; then
    echo "Invalid option, please use one of the listed profiles."
  else
    echo "Authenticating for $profile"
    aws sso login --profile $profile \
    && echo "# Do not change this file manually, it is auto-generated and all content will be erased when it is re-generated!" > local/aws.env \
    && aws configure export-credentials --profile $profile --format env-no-export >> local/aws.env \
    && echo "You've been successfully authenticated for $profile, you can run local compose now."
    break
  fi
done
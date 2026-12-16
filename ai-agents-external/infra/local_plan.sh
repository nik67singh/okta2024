#!/bin/bash

PS3="Select AWS Profile: "

read -r -a profiles <<< $(aws configure list-profiles)

select profile in "${profiles[@]}"
do
  if [ -z "$profile" ]; then
    echo "Invalid option, please use one of the listed profiles."
  else
    echo "Authenticating for $profile"
    aws sso login --profile $profile
    (
    # Note: needs terraform.tfvars from a secret manager, this helps to check necessary conditions for Dev environment
    # sub-shell export AWS of vars and to avoid changing the current directory of the main script
    eval $(aws configure export-credentials --profile $profile --format env) \
    && echo "Executing plan for DEV..." \
    && cd infra/environments/dev \
    && tofu init -backend-config="profile=$profile" \
    && tofu plan
    )
    break
  fi
done
terraform {
  # 1.10+, not the 1.5 inherited from the Locust module: the S3 backend's
  # use_lockfile (native S3 state locking, no DynamoDB table) landed in 1.10, so
  # `terraform init` rejects this backend block on 1.5-1.9.
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Bucket + key supplied via -backend-config at init time (see README).
  #
  # profile is required here, not just on the provider block below: the S3
  # backend resolves credentials through its own AWS SDK credential chain
  # during `terraform init`, which does not reliably inherit AWS_PROFILE the
  # way the AWS CLI or the provider block does. Without it, init can silently
  # fall back to a different credential source and fail state refresh with a
  # 403 on HeadObject — happened on this exact bucket in CI. Matches the
  # proven pattern in tdi-sdet-ia/tdi_ai_testing/locust/terraform/main.tf.
  backend "s3" {
    region       = "us-west-2"
    use_lockfile = true
    encrypt      = true
    profile      = "okta-bt-ia-devprod-cicd"
  }
}

provider "aws" {
  region  = var.aws_region
  profile = "okta-bt-ia-devprod-cicd"
}

data "aws_caller_identity" "current" {}

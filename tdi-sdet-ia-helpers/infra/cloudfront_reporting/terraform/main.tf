terraform {
required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # State lives in the same bucket the distribution serves reports from, under
  # a per-bucket key — mirrors tdi_ai_testing/locust/terraform's convention of
  # storing Terraform state alongside the resource it manages. Bucket/key are
  # supplied at `terraform init` time via -backend-config (see create_distribution.sh).
  backend "s3" {
    region       = "us-west-2"
    use_lockfile = true
    encrypt      = true
    profile      = "okta-bt-ia-devprod-cicd"
  }
}

provider "aws" {
  region  = var.aws_region
  profile = var.aws_profile
}

data "aws_caller_identity" "current" {}

data "aws_s3_bucket" "reports" {
  bucket = var.s3_report_bucket
}

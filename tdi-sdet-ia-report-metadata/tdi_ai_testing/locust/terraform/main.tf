terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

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

# CloudFront requires ACM certs in us-east-1
provider "aws" {
  alias   = "us_east_1"
  region  = "us-east-1"
  profile = "okta-bt-ia-devprod-cicd"
}

data "aws_caller_identity" "current" {}

data "aws_s3_bucket" "reports" {
  bucket = var.s3_report_bucket
}
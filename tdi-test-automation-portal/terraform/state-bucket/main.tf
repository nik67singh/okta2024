# One-time bootstrap: the S3 bucket that ../main.tf's `backend "s3"` block
# reads state from. Applied once, by hand, before anyone runs `terraform init`
# in the parent module. This module's own state is local (see README.md in
# this directory) — it cannot depend on the bucket it creates.
terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-west-2"
}

# Name/encryption/public-access settings match tdi-test-locust-reports, the
# equivalent per-project bucket for the Locust module this repo's Terraform
# was adapted from.
resource "aws_s3_bucket" "terraform_state" {
  bucket = "tdi-portal-terraform-state"

  tags = {
    Name    = "tdi-portal-terraform-state"
    Project = "tdi-test-automation-portal"
    Purpose = "terraform-state"
  }
}

resource "aws_s3_bucket_versioning" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

output "bucket_name" {
  value = aws_s3_bucket.terraform_state.id
}

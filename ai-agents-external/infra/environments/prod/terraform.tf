terraform {
  required_version = ">= 1.6"

  backend "s3" {
    bucket         = "litellm-external-tfstate-prod"
    key            = "ai-agents-external-prod/terraform.tfstate"
    region         = "us-east-1"
    encrypt        = true
    dynamodb_table = "litellm-external-tfstate-lock-prod"
  }

  required_providers {
    opensearch = {
      source = "opensearch-project/opensearch"
    }
  }
}

module "shared" {
  source = "../../shared"

  aws_region   = var.aws_region
  environment  = "prod"
  project_name = var.project_name
  owner        = var.owner
  tags         = var.common_tags
}

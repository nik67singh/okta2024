terraform {
  backend "s3" {
    bucket         = "litellm-external-tfstate-nonprod"
    key            = "ai-agents-external-dev/terraform.tfstate"
    region         = "us-east-1"
    encrypt        = true
    dynamodb_table = "litellm-external-tfstate-lock-dev"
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
  environment  = "dev"
  project_name = var.project_name
  owner        = var.owner
  tags         = var.common_tags
}

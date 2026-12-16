data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# =============================================================================
# LOOKUP PATH (create_ecr_repositories = false)
# Repos already exist in this account (owned by the dev environment state).
# =============================================================================

data "aws_ecr_repository" "api" {
  count = var.create_ecr_repositories ? 0 : 1
  name  = "ai-agents/api"
}

data "aws_ecr_repository" "backend" {
  count = var.create_ecr_repositories ? 0 : 1
  name  = "ai-agents/backend"
}

data "aws_ecr_repository" "cache" {
  count = var.create_ecr_repositories ? 0 : 1
  name  = "ai-agents/cache"
}

data "aws_ecr_repository" "migrations" {
  count = var.create_ecr_repositories ? 0 : 1
  name  = "ai-agents/migrations"
}

data "aws_ecr_repository" "mcp" {
  count = var.create_ecr_repositories ? 0 : 1
  name  = "ai-agents/mcp-server"
}

data "aws_ecr_repository" "idgw" {
  count = var.create_ecr_repositories ? 0 : 1
  name  = "ai-agents/idgw"
}

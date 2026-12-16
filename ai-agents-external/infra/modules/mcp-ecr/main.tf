# =============================================================================
# MCP ECR REPOSITORIES
# =============================================================================
# Owns the ECR repo for websearch-mcp container images.
# =============================================================================

locals {
  common_tags = merge(var.common_tags, {
    Project    = var.project_name
    ManagedBy  = "OpenTofu"
    Repository = "ai-agents-external"
  })
}

resource "aws_ecr_repository" "websearch_mcp" {
  name                 = "mcp/websearch-mcp-server"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = merge(local.common_tags, { Name = "mcp/websearch-mcp-server" })
}

resource "aws_ecr_lifecycle_policy" "websearch_mcp" {
  repository = aws_ecr_repository.websearch_mcp.name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep last 20 images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 20
      }
      action = { type = "expire" }
    }]
  })
}

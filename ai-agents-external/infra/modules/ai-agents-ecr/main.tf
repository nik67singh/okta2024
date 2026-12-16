# =============================================================================
# AI AGENTS ECR MODULE
# =============================================================================
# These repos were previously managed by litellm-infra-external.
# On first apply, import any pre-existing repos to avoid recreation:
#   tofu import module.ai_agents_ecr.aws_ecr_repository.api[0] ai-agents/api
#   tofu import module.ai_agents_ecr.aws_ecr_repository.backend[0] ai-agents/backend
#   tofu import module.ai_agents_ecr.aws_ecr_repository.cache[0] ai-agents/cache
#   tofu import module.ai_agents_ecr.aws_ecr_repository.migrations[0] ai-agents/migrations
#   tofu import module.ai_agents_ecr.aws_ecr_repository.mcp[0] ai-agents/mcp-server
#   tofu import module.ai_agents_ecr.aws_ecr_repository.idgw[0] ai-agents/idgw
# Encryption config is ignored because ECR encryption is immutable after creation.
#
# When create_ecr_repositories = false (e.g. UAT sharing the dev account),
# the repos are looked up via data sources instead of being created.
# =============================================================================

locals {
  # Production repos: keep last 10 images. Sandbox images never land here
  # (they go to the ai-agents/*-sandbox repos below).
  lifecycle_policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep last 10 images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 10
      }
      action = { type = "expire" }
    }]
  })

  # Sandbox repos: all images expire after 7 days.
  # The sandbox destroy workflow (ecr-cleanup step) deletes images for a specific
  # PR when that PR is closed/unlabeled. This lifecycle policy is the backstop for
  # any images that slip through (e.g. abandoned PRs, workflow failures).
  sandbox_lifecycle_policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Expire all sandbox images after 7 days"
      selection = {
        tagStatus   = "any"
        countType   = "sinceImagePushed"
        countUnit   = "days"
        countNumber = 7
      }
      action = { type = "expire" }
    }]
  })
}

# =============================================================================
# CREATE PATH (create_ecr_repositories = true)
# =============================================================================

resource "aws_ecr_repository" "api" {
  count                = var.create_ecr_repositories ? 1 : 0
  name                 = "ai-agents/api"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = var.common_tags

  lifecycle {
    ignore_changes = [encryption_configuration]
  }
}

resource "aws_ecr_lifecycle_policy" "api" {
  count      = var.create_ecr_repositories ? 1 : 0
  repository = aws_ecr_repository.api[0].name
  policy     = local.lifecycle_policy
}

resource "aws_ecr_repository" "backend" {
  count                = var.create_ecr_repositories ? 1 : 0
  name                 = "ai-agents/backend"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = var.common_tags

  lifecycle {
    ignore_changes = [encryption_configuration]
  }
}

resource "aws_ecr_lifecycle_policy" "backend" {
  count      = var.create_ecr_repositories ? 1 : 0
  repository = aws_ecr_repository.backend[0].name
  policy     = local.lifecycle_policy
}

resource "aws_ecr_repository" "cache" {
  count                = var.create_ecr_repositories ? 1 : 0
  name                 = "ai-agents/cache"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = var.common_tags

  lifecycle {
    ignore_changes = [encryption_configuration]
  }
}

resource "aws_ecr_lifecycle_policy" "cache" {
  count      = var.create_ecr_repositories ? 1 : 0
  repository = aws_ecr_repository.cache[0].name
  policy     = local.lifecycle_policy
}

resource "aws_ecr_repository" "migrations" {
  count                = var.create_ecr_repositories ? 1 : 0
  name                 = "ai-agents/migrations"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = var.common_tags

  lifecycle {
    ignore_changes = [encryption_configuration]
  }
}

resource "aws_ecr_lifecycle_policy" "migrations" {
  count      = var.create_ecr_repositories ? 1 : 0
  repository = aws_ecr_repository.migrations[0].name
  policy     = local.lifecycle_policy
}

resource "aws_ecr_repository" "mcp" {
  count                = var.create_ecr_repositories ? 1 : 0
  name                 = "ai-agents/mcp-server"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = var.common_tags

  lifecycle {
    ignore_changes = [encryption_configuration]
  }
}

resource "aws_ecr_lifecycle_policy" "mcp" {
  count      = var.create_ecr_repositories ? 1 : 0
  repository = aws_ecr_repository.mcp[0].name
  policy     = local.lifecycle_policy
}

resource "aws_ecr_repository" "idgw" {
  count                = var.create_ecr_repositories ? 1 : 0
  name                 = "ai-agents/idgw"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = var.common_tags

  lifecycle {
    ignore_changes = [encryption_configuration]
  }
}

resource "aws_ecr_lifecycle_policy" "idgw" {
  count      = var.create_ecr_repositories ? 1 : 0
  repository = aws_ecr_repository.idgw[0].name
  policy     = local.lifecycle_policy
}

# =============================================================================
# SANDBOX ECR REPOSITORIES
# =============================================================================
# Separate repos for ephemeral sandbox PR builds. Keeping them isolated from
# production repos prevents sandbox image churn from evicting dev/uat images
# under the "keep last N" lifecycle policy.
#
# These repos are only used by the sandbox create/deploy pipeline and are only
# needed in the account where sandboxes run (dev account).
# =============================================================================

resource "aws_ecr_repository" "api_sandbox" {
  count                = var.create_sandbox_ecr_repositories ? 1 : 0
  name                 = "ai-agents/api-sandbox"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = var.common_tags

  lifecycle {
    ignore_changes = [encryption_configuration]
  }
}

resource "aws_ecr_lifecycle_policy" "api_sandbox" {
  count      = var.create_sandbox_ecr_repositories ? 1 : 0
  repository = aws_ecr_repository.api_sandbox[0].name
  policy     = local.sandbox_lifecycle_policy
}

resource "aws_ecr_repository" "backend_sandbox" {
  count                = var.create_sandbox_ecr_repositories ? 1 : 0
  name                 = "ai-agents/backend-sandbox"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = var.common_tags

  lifecycle {
    ignore_changes = [encryption_configuration]
  }
}

resource "aws_ecr_lifecycle_policy" "backend_sandbox" {
  count      = var.create_sandbox_ecr_repositories ? 1 : 0
  repository = aws_ecr_repository.backend_sandbox[0].name
  policy     = local.sandbox_lifecycle_policy
}

resource "aws_ecr_repository" "idgw_sandbox" {
  count                = var.create_sandbox_ecr_repositories ? 1 : 0
  name                 = "ai-agents/idgw-sandbox"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = var.common_tags

  lifecycle {
    ignore_changes = [encryption_configuration]
  }
}

resource "aws_ecr_lifecycle_policy" "idgw_sandbox" {
  count      = var.create_sandbox_ecr_repositories ? 1 : 0
  repository = aws_ecr_repository.idgw_sandbox[0].name
  policy     = local.sandbox_lifecycle_policy
}

resource "aws_ecr_repository" "mcp_server_sandbox" {
  count                = var.create_sandbox_ecr_repositories ? 1 : 0
  name                 = "ai-agents/mcp-server-sandbox"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = var.common_tags

  lifecycle {
    ignore_changes = [encryption_configuration]
  }
}

resource "aws_ecr_lifecycle_policy" "mcp_server_sandbox" {
  count      = var.create_sandbox_ecr_repositories ? 1 : 0
  repository = aws_ecr_repository.mcp_server_sandbox[0].name
  policy     = local.sandbox_lifecycle_policy
}

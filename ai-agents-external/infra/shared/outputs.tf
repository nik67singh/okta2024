# =============================================================================
# SHARED MODULE - OUTPUTS
# =============================================================================

output "common_tags" {
  description = "Common tags used across stacks (Project, Environment, ManagedBy, Owner + var.tags)"
  value = merge(
    var.tags,
    {
      Project     = var.project_name
      Environment = var.environment
      ManagedBy   = "OpenTofu"
      Owner       = var.owner
    }
  )
}

output "aws_region" {
  description = "AWS region"
  value       = var.aws_region
}

output "environment" {
  description = "Environment name"
  value       = var.environment
}

output "project_name" {
  description = "Project name"
  value       = var.project_name
}

output "owner" {
  description = "Owner tag value"
  value       = var.owner
}

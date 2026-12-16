# =============================================================================
# AI AGENTS ECR STACK
# =============================================================================

module "ai_agents_ecr" {
  source = "../../modules/ai-agents-ecr"

  project_name                    = var.project_name
  common_tags                     = var.common_tags
  create_ecr_repositories         = var.create_ecr_repositories
  create_sandbox_ecr_repositories = var.create_sandbox_ecr_repositories
}

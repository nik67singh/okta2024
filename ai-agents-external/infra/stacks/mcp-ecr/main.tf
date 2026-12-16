# =============================================================================
# MCP ECR STACK
# =============================================================================

module "mcp_ecr" {
  source = "../../modules/mcp-ecr"

  project_name = var.project_name
  common_tags  = var.common_tags
}

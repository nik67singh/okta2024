# =============================================================================
# DATA SOURCES — PLATFORM RESOURCES FROM litellm-infra-external
# =============================================================================

# Internal NLB created by k8s AWS LBC for ai-agents API (Phase 1 deploy).
# Only looked up when api_nlb_name is set; empty = Phase 1 not yet complete.
data "aws_lb" "ai_agents_nlb" {
  count = var.api_nlb_name != "" ? 1 : 0
  name  = var.api_nlb_name
}

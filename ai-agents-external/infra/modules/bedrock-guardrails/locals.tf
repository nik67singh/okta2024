locals {
  guardrail_name = var.guardrail_name != "" ? var.guardrail_name : "${var.project_name}-guardrail-${var.environment}"

  common_tags = merge(var.common_tags, {
    Repository = "ai-agents-external"
  })
}

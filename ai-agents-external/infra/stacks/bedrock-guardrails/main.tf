module "bedrock_guardrails" {
  source = "../../modules/bedrock-guardrails"

  project_name = var.project_name
  environment  = var.environment
  common_tags  = var.common_tags

  guardrail_name            = var.guardrail_name
  guardrail_description     = var.guardrail_description
  blocked_input_messaging   = var.blocked_input_messaging
  blocked_outputs_messaging = var.blocked_outputs_messaging
}

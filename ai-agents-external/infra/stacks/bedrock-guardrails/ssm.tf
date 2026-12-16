# =============================================================================
# BEDROCK GUARDRAILS SSM PARAMETERS
# =============================================================================
# Writes the guardrail ID and published version number into SSM under the
# backend service prefix so the backend reads them at startup via SSM_PREFIX.
#
# Paths written (example for dev):
#   /CSExternal/Dev/Backend/BedrockGuardrailId      → "abc123xyz"
#   /CSExternal/Dev/Backend/BedrockGuardrailVersion → "1"
# =============================================================================

resource "aws_ssm_parameter" "guardrail_id" {
  count = var.ssm_prefix_backend != "" ? 1 : 0

  #checkov:skip=CKV2_AWS_34:Guardrail ID is a non-sensitive resource identifier, not a secret
  name        = "${var.ssm_prefix_backend}/BedrockGuardrailId"
  description = "Bedrock guardrail ID for the ${var.environment} backend service"
  type        = "String"
  value       = module.bedrock_guardrails.guardrail_id

  tags = merge(var.common_tags, {
    Name    = "bedrock-guardrail-id-${var.environment}"
    Purpose = "Runtime config for backend Bedrock guardrail calls"
  })
}

resource "aws_ssm_parameter" "guardrail_version" {
  count = var.ssm_prefix_backend != "" ? 1 : 0

  #checkov:skip=CKV2_AWS_34:Guardrail version is a non-sensitive resource identifier, not a secret
  name        = "${var.ssm_prefix_backend}/BedrockGuardrailVersion"
  description = "Bedrock guardrail published version for the ${var.environment} backend service"
  type        = "String"
  value       = module.bedrock_guardrails.guardrail_version

  tags = merge(var.common_tags, {
    Name    = "bedrock-guardrail-version-${var.environment}"
    Purpose = "Runtime config for backend Bedrock guardrail calls"
  })
}

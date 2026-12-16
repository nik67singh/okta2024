output "guardrail_id" {
  description = "The Bedrock guardrail ID"
  value       = module.bedrock_guardrails.guardrail_id
}

output "guardrail_arn" {
  description = "The Bedrock guardrail ARN"
  value       = module.bedrock_guardrails.guardrail_arn
}

output "guardrail_version" {
  description = "The published guardrail version number (numeric string, e.g. '1')"
  value       = module.bedrock_guardrails.guardrail_version
}

output "guardrail_name" {
  description = "The Bedrock guardrail name"
  value       = module.bedrock_guardrails.guardrail_name
}

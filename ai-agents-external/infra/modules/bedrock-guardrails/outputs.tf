output "guardrail_id" {
  description = "The Bedrock guardrail ID"
  value       = aws_bedrock_guardrail.main.guardrail_id
}

output "guardrail_arn" {
  description = "The Bedrock guardrail ARN"
  value       = aws_bedrock_guardrail.main.guardrail_arn
}

output "guardrail_version" {
  description = "The published guardrail version number (numeric string, e.g. '1')"
  value       = aws_bedrock_guardrail_version.v1.version
}

output "guardrail_name" {
  description = "The Bedrock guardrail name"
  value       = aws_bedrock_guardrail.main.name
}

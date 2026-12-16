# =============================================================================
# AI AGENTS IAM STACK - OUTPUTS
# =============================================================================

output "api_role_arn" {
  description = "ARN of the IAM role for ai-agents-sa (DB access)"
  value       = length(aws_iam_role.ai_agents_api) > 0 ? aws_iam_role.ai_agents_api[0].arn : ""
}

output "backend_role_arn" {
  description = "ARN of the IAM role for ai-agents-backend-sa (DB + Bedrock access)"
  value       = length(aws_iam_role.ai_agents_backend) > 0 ? aws_iam_role.ai_agents_backend[0].arn : ""
}

output "mcp_role_arn" {
  description = "ARN of the IAM role for ai-agents-mcp-server-sa (Bedrock KB + Secrets Manager + KMS + SSM access)"
  value       = length(aws_iam_role.ai_agents_mcp) > 0 ? aws_iam_role.ai_agents_mcp[0].arn : ""
}

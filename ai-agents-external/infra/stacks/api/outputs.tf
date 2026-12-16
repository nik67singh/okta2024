output "distribution_domain_name" {
  value = module.distribution.distribution_domain_name
}

output "pod_service_role_arn" {
  value = aws_iam_role.pod_service_role.arn
}

output "apigw_origin_secret_arn" {
  description = "Secrets Manager ARN of the API GW origin secret — pods read this to validate X-Origin-Verify"
  value       = aws_secretsmanager_secret.apigw_origin_secret.arn
}

output "ai_agents_app_config_secret_arn" {
  description = "Secrets Manager ARN of the ai-agents app config secret (owned by ai-agents-external)"
  value       = data.aws_secretsmanager_secret.ai_agents_app_config.arn
}

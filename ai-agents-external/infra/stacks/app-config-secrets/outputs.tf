output "app_config_secret_arn" {
  description = "ARN of the app config Secrets Manager secret"
  value       = var.create_app_config_secret ? aws_secretsmanager_secret.app_config[0].arn : ""
}

output "app_config_secret_name" {
  description = "Name of the app config Secrets Manager secret"
  value       = var.create_app_config_secret ? aws_secretsmanager_secret.app_config[0].name : ""
}

output "app_config_kms_key_arn" {
  description = "ARN of the KMS key encrypting the app config secret (platform key alias/litellm-external-<env>)"
  value       = data.aws_kms_alias.platform.target_key_arn
}

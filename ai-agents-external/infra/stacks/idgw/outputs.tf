# =============================================================================
# IDGW STACK - OUTPUTS
# =============================================================================

output "idgw_pod_service_role_arn" {
  description = "IAM role ARN for idgw pods (EKS Pod Identity)"
  value       = var.enabled ? aws_iam_role.idgw_pod_service_role[0].arn : ""
}

output "idgw_cookie_secret_arn" {
  description = "Secrets Manager ARN of the idgw cookie signing secret"
  value       = var.enabled ? aws_secretsmanager_secret.idgw_cookie_secret[0].arn : ""
}

output "idgw_auth_credentials_secret_arn" {
  description = "Secrets Manager ARN of the idgw OAuth client credentials"
  value       = var.enabled ? aws_secretsmanager_secret.idgw_auth_credentials[0].arn : ""
}

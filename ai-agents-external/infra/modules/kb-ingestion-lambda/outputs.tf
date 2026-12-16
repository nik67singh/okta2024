output "lambda_function_arn" {
  description = "ARN of the KB ingestion orchestrator Lambda function"
  value       = var.enabled ? module.lambda_function[0].lambda_function_arn : null
}

output "lambda_function_name" {
  description = "Name of the KB ingestion orchestrator Lambda function"
  value       = var.enabled ? module.lambda_function[0].lambda_function_name : null
}

output "lambda_role_arn" {
  description = "ARN of the Lambda execution role"
  value       = var.enabled ? aws_iam_role.lambda[0].arn : null
}

output "lambda_role_name" {
  description = "Name of the Lambda execution role"
  value       = var.enabled ? aws_iam_role.lambda[0].name : null
}

# Bedrock KB Lambda Transformation Module - Outputs

output "lambda_function_arn" {
  description = "ARN of the Lambda function"
  value       = var.create_lambda ? module.lambda_function[0].lambda_function_arn : null
}

output "lambda_function_name" {
  description = "Name of the Lambda function"
  value       = var.create_lambda ? module.lambda_function[0].lambda_function_name : null
}

output "lambda_function_qualified_arn" {
  description = "Qualified ARN of the Lambda function (with version)"
  value       = var.create_lambda ? module.lambda_function[0].lambda_function_qualified_arn : null
}

output "lambda_role_arn" {
  description = "ARN of the Lambda execution role"
  value       = var.create_lambda ? aws_iam_role.lambda[0].arn : null
}

output "lambda_role_name" {
  description = "Name of the Lambda execution role"
  value       = var.create_lambda ? aws_iam_role.lambda[0].name : null
}

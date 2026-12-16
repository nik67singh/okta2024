output "lambda_function_arn" {
  description = "ARN of the KB ingestion orchestrator Lambda function"
  value       = module.kb_ingestion_lambda.lambda_function_arn
}

output "lambda_function_name" {
  description = "Name of the KB ingestion orchestrator Lambda function"
  value       = module.kb_ingestion_lambda.lambda_function_name
}

output "sqs_queue_url" {
  description = "URL of the SQS queue for KB ingestion jobs"
  value       = var.enabled ? aws_sqs_queue.kb_ingestion[0].url : null
}

output "sqs_queue_arn" {
  description = "ARN of the SQS queue"
  value       = var.enabled ? aws_sqs_queue.kb_ingestion[0].arn : null
}

output "global_ingestion_rule_arn" {
  description = "ARN of the global ingestion EventBridge rule"
  value       = var.enabled ? aws_cloudwatch_event_rule.global_ingestion[0].arn : null
}

output "single_datasource_rule_arn" {
  description = "ARN of the single datasource EventBridge rule"
  value       = var.enabled ? aws_cloudwatch_event_rule.single_datasource[0].arn : null
}

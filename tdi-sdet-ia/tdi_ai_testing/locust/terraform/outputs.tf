output "ecr_repository_url" {
  description = "ECR repository URL for pushing Locust images"
  value       = aws_ecr_repository.locust.repository_url
}

output "locust_web_ui_url" {
  description = "Locust web UI — open in browser to control load tests"
  value       = var.has_cert ? "https://${local.locust_ui_host}" : "http://${aws_lb.locust.dns_name}"
}

output "portal_control_url" {
  description = "Private origin for this project's portal integration; requires portal task SG ingress, matching secret ARN and separately validated VPC/DNS routing. Not a public ALB bypass."
  value       = "http://${aws_service_discovery_service.master.name}.${aws_service_discovery_private_dns_namespace.locust.name}:8089"
}

output "cloudfront_report_base_url" {
  description = "CloudFront base URL for Locust reports. Append /<run_id>/locust_report.html to view a specific run."
  value       = "https://${aws_cloudfront_distribution.reports.domain_name}"
}

output "s3_report_prefix" {
  description = "S3 prefix where reports are uploaded"
  value       = "s3://${var.s3_report_bucket}/${var.s3_report_prefix}/"
}

output "ecs_cluster" {
  value = aws_ecs_cluster.main.name
}

output "scale_workers_command" {
  description = "AWS CLI command to change worker count without redeploying"
  value       = "aws ecs update-service --cluster ${var.cluster_name}${local.slug_suffix} --service tdi-locust-worker${local.slug_suffix} --desired-count <N> --region ${var.aws_region}"
}
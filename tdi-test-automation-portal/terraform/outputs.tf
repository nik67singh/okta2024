output "portal_url" {
  description = "Open this on VPN. Without a certificate the portal serves on the internal ALB's own hostname over HTTP; with one it serves on portal_host over HTTPS (behind Okta OIDC)."
  value       = local.portal_url
}

# Deliberately not exposed as a URL when has_cert is true: the only listener is
# then HTTPS with the OIDC authenticate rule in front of it, so probing it would
# hit an Okta login rather than the app. The target group's health check reaches
# the task directly inside the VPC and is not externally probeable either way —
# use target_group_arn below to read real health status.
output "health_check_url" {
  description = "The URL the ALB target group probes, for manual curl checks. Empty when has_cert is true, since the HTTPS listener is OIDC-gated and cannot be probed unauthenticated — check target_group_arn instead."
  value       = var.has_cert ? "" : "http://${aws_lb.portal.dns_name}${var.health_check_path}"
}

output "ecr_repository_url" {
  description = "ECR repository to push the portal image to"
  value       = aws_ecr_repository.portal.repository_url
}

output "ecs_cluster" {
  value = aws_ecs_cluster.main.name
}

output "ecs_service" {
  value = aws_ecs_service.portal.name
}

output "task_security_group_id" {
  description = "Exact portal task SG to allow on each Locust master's private port 8089. Do not use the ALB SG or axe-runner SG. This trusts the portal task with legacy listener access too."
  value       = aws_security_group.task.id
}

output "target_group_arn" {
  description = "Check target health with: aws elbv2 describe-target-health --target-group-arn <this>"
  value       = aws_lb_target_group.portal.arn
}

output "log_group" {
  description = "CloudWatch log group for container logs"
  value       = aws_cloudwatch_log_group.portal.name
}

output "db_endpoint" {
  description = "Portal Postgres host:port (reachable from the ECS task only)"
  value       = aws_db_instance.portal.endpoint
}

output "db_secret_arn" {
  description = "Secrets Manager secret holding the generated master password"
  value       = aws_db_instance.portal.master_user_secret[0].secret_arn
}

# domain_validation_options is a set (unordered), so index via tolist() rather
# than [0] directly — with a single domain_name on the certificate there is
# only one validation record, but a set still needs converting to a list to
# index at all.
output "cert_validation_cname" {
  description = "DNS validation CNAME for the ACM cert request (var.manage_cert). Paste Name/Value verbatim into the BT Infra DNS intake ticket; AWS won't validate the cert until this record exists in the atko.ai zone."
  value = var.manage_cert ? (
    "Name: ${tolist(aws_acm_certificate.portal[0].domain_validation_options)[0].resource_record_name}\nValue: ${tolist(aws_acm_certificate.portal[0].domain_validation_options)[0].resource_record_value}"
  ) : null
}

output "cert_status" {
  description = "ACM certificate status for portal_host. Stays PENDING_VALIDATION until BT Infra adds the cert_validation_cname record; flip has_cert = true once this reports ISSUED."
  value       = var.manage_cert ? aws_acm_certificate.portal[0].status : null
}

output "axe_runner_ecr_url" {
  description = "ECR repository to push the axe runner image (Dockerfile.axe-runner) to"
  value       = aws_ecr_repository.axe_runner.repository_url
}

output "axe_runner_service" {
  value = aws_ecs_service.axe_runner.name
}

output "scale_axe_runners_command" {
  description = "Change the number of axe runners right away (set axe_runner_count to match, or the next apply puts it back)"
  value       = "aws ecs update-service --cluster ${aws_ecs_cluster.main.name} --service ${aws_ecs_service.axe_runner.name} --desired-count <N> --profile okta-bt-ia-devprod-cicd --region ${var.aws_region}"
}

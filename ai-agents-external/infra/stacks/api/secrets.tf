# =============================================================================
# ORIGIN SECRETS
# Owned by this stack; environments pass no secret values in.
#
# apigw_origin_secret — injected as X-Origin-Verify on the API GW CloudFront origin.
#                       Actively validated by the API GW REGIONAL WAF priority-0 rule;
#                       any caller without the correct value is blocked before the
#                       VPC Link is reached. Backend pods read this from Secrets Manager.
#
# lifecycle ignore_changes = [tags]: prevents the SCP-enforced deny on
# secretsmanager:UntagResource from blocking applies when external systems
# (e.g. AWS Config) add sys_* tags that Terraform did not put there.
# =============================================================================

resource "random_password" "apigw_origin_secret" {
  length  = 32
  special = false
}

resource "aws_secretsmanager_secret" "apigw_origin_secret" {
  name                    = "${var.project_name}/apigw-origin-secret-${var.environment}"
  description             = "Injected as X-Origin-Verify on the API GW CloudFront origin. Actively validated by the API GW REGIONAL WAF priority-0 rule; any caller without the correct value is blocked before the VPC Link is reached. Backend pods read this from Secrets Manager."
  recovery_window_in_days = 7
  tags                    = var.common_tags

  lifecycle {
    ignore_changes = [tags]
  }
}

resource "aws_secretsmanager_secret_version" "apigw_origin_secret" {
  secret_id     = aws_secretsmanager_secret.apigw_origin_secret.id
  secret_string = random_password.apigw_origin_secret.result
}


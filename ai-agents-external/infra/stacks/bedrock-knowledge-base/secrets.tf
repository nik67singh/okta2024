# =============================================================================
# BEDROCK KB SECRETS MANAGER ENTRIES
# =============================================================================
# Empty-placeholder secrets created by Terraform. Actual values are populated
# out-of-band (manual or CI/CD automation) to keep sensitive material out of
# Terraform state and version control.
#
# Salesforce KB credentials — JSON object containing Salesforce OAuth/API credentials:
# {
#   "username": "user@domain.com",
#   "password": "password",
#   "client_id": "consumer_key",
#   "client_secret": "consumer_secret",
#   "security_token": "token"  (optional)
# }
#
# lifecycle ignore_changes = [tags]: prevents the SCP-enforced deny on
# secretsmanager:UntagResource from blocking applies when external systems
# (e.g. AWS Config) add sys_* tags that Terraform did not put there.
# =============================================================================

resource "aws_secretsmanager_secret" "sf_account_creds" {
  count = var.create_sf_account_secret ? 1 : 0

  name                    = var.sf_account_creds_secret_name
  description             = "Salesforce OAuth/API credentials for KB sync (${var.environment}). Value populated out-of-band."
  recovery_window_in_days = 7
  tags = merge(var.common_tags, {
    Name = var.sf_account_creds_secret_name
  })

  lifecycle {
    ignore_changes = [tags]
  }
}

resource "aws_secretsmanager_secret_version" "sf_account_creds" {
  count = var.create_sf_account_secret ? 1 : 0

  secret_id = aws_secretsmanager_secret.sf_account_creds[0].id
  secret_string = jsonencode({
    username       = "CHANGE_ME"
    password       = "CHANGE_ME"
    client_id      = "CHANGE_ME"
    client_secret  = "CHANGE_ME"
    security_token = ""
  })

  # After the real value is set out-of-band, Terraform should not revert it
  # to the placeholder on the next apply.
  lifecycle {
    ignore_changes = [secret_string]
  }
}

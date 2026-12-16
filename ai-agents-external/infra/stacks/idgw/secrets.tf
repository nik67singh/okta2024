# =============================================================================
# IDGW SECRETS MANAGER ENTRIES
# =============================================================================
# Empty-placeholder secrets created by Terraform.  Actual values are populated
# out-of-band (manual or CI/CD automation) to keep sensitive material out of
# Terraform state and version control.
#
# idgw_cookie_secret    — HS256 signing key used to sign/verify session and
#                         state JWT cookies.  Must be a high-entropy random
#                         string (>= 32 bytes recommended).
#
# idgw_auth_credentials — JSON object containing OAuth client credentials:
#                         { "client_secret": "..." }
#                         Extend the JSON payload as needed for additional
#                         provider-specific credentials.
#
# lifecycle ignore_changes = [tags]: prevents the SCP-enforced deny on
# secretsmanager:UntagResource from blocking applies when external systems
# (e.g. AWS Config) add sys_* tags that Terraform did not put there.
# =============================================================================

resource "aws_secretsmanager_secret" "idgw_cookie_secret" {
  count = var.enabled ? 1 : 0

  name                    = "${var.project_name}/idgw-cookie-secret-${var.environment}"
  description             = "HS256 signing key for idgw session and state JWT cookies. Value populated out-of-band."
  recovery_window_in_days = 7
  tags                    = var.common_tags

  lifecycle {
    ignore_changes = [tags]
  }
}

resource "aws_secretsmanager_secret_version" "idgw_cookie_secret" {
  count = var.enabled ? 1 : 0

  secret_id     = aws_secretsmanager_secret.idgw_cookie_secret[0].id
  secret_string = "CHANGE_ME"

  # After the real value is set out-of-band, Terraform should not revert it
  # to the placeholder on the next apply.
  lifecycle {
    ignore_changes = [secret_string]
  }
}

resource "aws_secretsmanager_secret" "idgw_auth_credentials" {
  count = var.enabled ? 1 : 0

  name                    = "${var.project_name}/idgw-auth-credentials-${var.environment}"
  description             = "OAuth client credentials (client_secret, etc.) for idgw. JSON payload populated out-of-band."
  recovery_window_in_days = 7
  tags                    = var.common_tags

  lifecycle {
    ignore_changes = [tags]
  }
}

resource "aws_secretsmanager_secret_version" "idgw_auth_credentials" {
  count = var.enabled ? 1 : 0

  secret_id     = aws_secretsmanager_secret.idgw_auth_credentials[0].id
  secret_string = jsonencode({ client_secret = "CHANGE_ME" })

  lifecycle {
    ignore_changes = [secret_string]
  }
}

resource "aws_secretsmanager_secret" "idgw_agent_client_secret" {
  count = var.enabled ? 1 : 0

  name                    = "${var.project_name}/idgw-agent-client-secret-${var.environment}"
  description             = "OAuth agent client credentials (client_secret, etc.) for idgw. JSON payload populated out-of-band."
  recovery_window_in_days = 7
  tags                    = var.common_tags

  lifecycle {
    ignore_changes = [tags]
  }
}

resource "aws_secretsmanager_secret_version" "idgw_agent_client_secret" {
  count = var.enabled ? 1 : 0

  secret_id     = aws_secretsmanager_secret.idgw_agent_client_secret[0].id
  secret_string = jsonencode({ client_secret = "CHANGE_ME" })

  lifecycle {
    ignore_changes = [secret_string]
  }
}

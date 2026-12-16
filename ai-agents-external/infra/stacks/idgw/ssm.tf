# =============================================================================
# IDGW SSM PARAMETER STORE — NON-SENSITIVE CONFIGURATION
# =============================================================================
# Parameters are stored under the idgw-specific prefix (e.g. /AiAgentsIdgw/Dev).
# The idgw application reads them via the common Env/SSMEnvConfig system when
# SSM_PREFIX is set.
#
# Naming convention: PascalCase parameter names under the prefix path.
# Example full path: /dev/idgw/AuthDomain
#
# Values are supplied per-environment via terraform.tfvars.  Defaults here
# are safe placeholders — override them for each environment.
# =============================================================================

resource "aws_ssm_parameter" "auth_domain" {
  count = var.enabled && var.ssm_auth_domain != "" ? 1 : 0
  #checkov:skip=CKV2_AWS_34:this is not sensitive information
  name        = "${var.ssm_prefix_idgw}/AuthDomain"
  description = "OAuth/OIDC provider domain for idgw"
  type        = "String"
  value       = var.ssm_auth_domain
  tags        = var.common_tags
}

resource "aws_ssm_parameter" "client_id" {
  count = var.enabled && var.ssm_client_id != "" ? 1 : 0
  #checkov:skip=CKV2_AWS_34:this is not sensitive information
  name        = "${var.ssm_prefix_idgw}/ClientId"
  description = "OAuth client ID for the idgw application"
  type        = "String"
  value       = var.ssm_client_id
  tags        = var.common_tags
}

resource "aws_ssm_parameter" "auth_audience" {
  count = var.enabled && var.ssm_auth_audience != "" ? 1 : 0
  #checkov:skip=CKV2_AWS_34:this is not sensitive information
  name        = "${var.ssm_prefix_idgw}/AuthAudience"
  description = "OAuth audience for idgw token validation"
  type        = "String"
  value       = var.ssm_auth_audience
  tags        = var.common_tags
}

resource "aws_ssm_parameter" "auth_issuer" {
  count = var.enabled && var.ssm_auth_issuer != "" ? 1 : 0
  #checkov:skip=CKV2_AWS_34:this is not sensitive information
  name        = "${var.ssm_prefix_idgw}/AuthIssuer"
  description = "OAuth token issuer URL"
  type        = "String"
  value       = var.ssm_auth_issuer
  tags        = var.common_tags
}

resource "aws_ssm_parameter" "auth_cookie_name" {
  count = var.enabled ? 1 : 0
  #checkov:skip=CKV2_AWS_34:this is not sensitive information
  name        = "${var.ssm_prefix_idgw}/AuthCookieName"
  description = "Name of the OAuth state cookie"
  type        = "String"
  value       = var.ssm_auth_cookie_name
  tags        = var.common_tags
}

resource "aws_ssm_parameter" "session_cookie_name" {
  count = var.enabled ? 1 : 0
  #checkov:skip=CKV2_AWS_34:this is not sensitive information
  name        = "${var.ssm_prefix_idgw}/SessionCookieName"
  description = "Name of the session cookie"
  type        = "String"
  value       = var.ssm_session_cookie_name
  tags        = var.common_tags
}

resource "aws_ssm_parameter" "auth_cookie_max_age" {
  count = var.enabled ? 1 : 0
  #checkov:skip=CKV2_AWS_34:this is not sensitive information
  name        = "${var.ssm_prefix_idgw}/AuthCookieMaxAge"
  description = "State cookie TTL in seconds"
  type        = "String"
  value       = var.ssm_auth_cookie_max_age
  tags        = var.common_tags
}

resource "aws_ssm_parameter" "session_cookie_max_age" {
  count = var.enabled ? 1 : 0
  #checkov:skip=CKV2_AWS_34:this is not sensitive information
  name        = "${var.ssm_prefix_idgw}/SessionCookieMaxAge"
  description = "Session cookie TTL in seconds"
  type        = "String"
  value       = var.ssm_session_cookie_max_age
  tags        = var.common_tags
}

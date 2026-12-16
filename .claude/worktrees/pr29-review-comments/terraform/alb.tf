resource "aws_lb" "portal" {
  # CKV_AWS_150: deletion protection is variable-driven (var.enable_deletion_protection),
  #   off for the spike so it can be torn down, on for Phase 1 via phase1.tfvars.
  # CKV_AWS_91: ALB access logs deliberately deferred. They provide best-effort
  #   request diagnostics (IP/path/status), not user identity, so they do not meet
  #   the user-audit need; that should be implemented at app level after SSO.
  # CKV2_AWS_20: an HTTP->HTTPS redirect is impossible until an ACM certificate exists.
  #   The var.has_cert path below provisions the HTTPS listener; until then the only
  #   access control is the VPN CIDR in sg.tf on an internal-only ALB.
  #checkov:skip=CKV_AWS_150:Variable-driven; see var.enable_deletion_protection and phase1.tfvars.example
  #checkov:skip=CKV_AWS_91:ALB request diagnostics are not required for Phase 1; user-level audit is deferred to application logging after SSO
  #checkov:skip=CKV2_AWS_20:No certificate yet, so there is no HTTPS listener to redirect to; gated on var.has_cert
  name               = local.name
  internal           = true
  load_balancer_type = "application"
  security_groups    = [aws_security_group.alb.id]
  subnets            = var.public_subnet_ids

  enable_deletion_protection = var.enable_deletion_protection

  # Reject requests with malformed headers rather than normalising them.
  drop_invalid_header_fields = true

  # The AWS default of 60s would cut Reflex's event WebSocket mid-session.
  idle_timeout = var.alb_idle_timeout

  # NOTE: prevent_destroy cannot reference a variable — Terraform requires a
  # literal because lifecycle rules are evaluated while the dependency graph is
  # built. Left false so the spike is destroyable; Phase 1 must change this to
  # true by hand, alongside setting enable_deletion_protection.
  lifecycle {
    prevent_destroy = false
  }

  tags = local.tags
}

resource "aws_lb_target_group" "portal" {
  #checkov:skip=CKV_AWS_378:Internal target group; HTTP is acceptable inside the VPC, TLS terminates at the ALB
  name        = local.name
  port        = var.container_port
  protocol    = "HTTP"
  vpc_id      = var.vpc_id
  target_type = "ip"

  # 300s (the AWS default) adds five minutes of draining to every deploy.
  deregistration_delay = var.deregistration_delay

  # Reflex serves /_health from its backend; verified returning {"status":true}.
  health_check {
    path                = var.health_check_path
    matcher             = "200"
    interval            = var.health_check_interval
    healthy_threshold   = var.health_check_healthy_threshold
    unhealthy_threshold = var.health_check_unhealthy_threshold
    timeout             = 5
  }

  # Reflex holds a per-client WebSocket to the backend, so a client must keep
  # landing on the same task. Necessary but NOT sufficient for multi-task —
  # see the desired_count guardrail in ecs.tf.
  stickiness {
    type            = "lb_cookie"
    enabled         = true
    cookie_duration = 86400
  }

  tags = local.tags
}

# ---------------------------------------------------------------------------
# Listeners
#
# Two mutually exclusive paths. Without a certificate the ALB serves plain HTTP
# and access is gated only by the VPN CIDR in sg.tf. Once an ACM certificate
# exists for var.portal_host, has_cert = true swaps in HTTPS plus the Okta OIDC
# rule — so Phase 2 SSO becomes a variable flip rather than new code.
#
# The certificate and the atko.ai DNS record are provisioned out-of-band;
# Terraform only looks the certificate up.
# ---------------------------------------------------------------------------

resource "aws_lb_listener" "http" {
  #checkov:skip=CKV_AWS_2:Internal, VPN-restricted ALB; HTTPS is provisioned once a certificate exists
  #checkov:skip=CKV_AWS_103:TLS policy not applicable without an HTTPS listener
  count = var.has_cert ? 0 : 1

  load_balancer_arn = aws_lb.portal.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.portal.arn
  }
}

# Requests the certificate; does not validate it. Not a one-shot request: this
# resource is the cert's lifetime management, so manage_cert must stay true.
# DNS validation needs a CNAME record in the atko.ai zone, which this account cannot write (see
# var.manage_cert's description and outputs.tf's cert_validation_* outputs) —
# that record is added out-of-band by BT Infra from a manual intake ticket.
# Until that happens this resource sits at PENDING_VALIDATION; has_cert stays
# false and the data source below is skipped, so nothing downstream depends on
# this resource reaching ISSUED.
resource "aws_acm_certificate" "portal" {
  count = var.manage_cert ? 1 : 0

  domain_name       = var.portal_host
  validation_method = "DNS"
  key_algorithm     = "RSA_2048"

  # Replacing this cert needs a new BT Infra DNS intake ticket, so a destroy
  # must be deliberate. manage_cert has to stay true once the cert exists;
  # flipping it false fails at plan time here instead of mid-apply with
  # ResourceInUse. A deliberate teardown must edit this literal first
  # (prevent_destroy cannot reference a variable).
  lifecycle {
    create_before_destroy = true
    prevent_destroy       = true
  }

  tags = local.tags
}

# Looked up by domain name rather than referencing aws_acm_certificate.portal
# directly: has_cert flips on only once BT has validated the cert out-of-band
# and ACM reports it ISSUED, which can be days after this resource is created
# and is a separate apply from the one that requested it.
data "aws_acm_certificate" "portal" {
  count = var.has_cert ? 1 : 0

  domain      = var.portal_host
  statuses    = ["ISSUED"]
  most_recent = true
}

resource "aws_lb_listener" "https" {
  count = var.has_cert ? 1 : 0

  load_balancer_arn = aws_lb.portal.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = data.aws_acm_certificate.portal[0].arn

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.portal.arn
  }
}

# `secret_string` is sensitive to the provider, but the value still lands in the
# (S3-backed, encrypted) Terraform state.
data "aws_secretsmanager_secret_version" "oidc" {
  count     = var.has_cert && var.oidc_secret_name != "" ? 1 : 0
  secret_id = var.oidc_secret_name
}

# The ALB performs the Okta login itself, before traffic reaches the container —
# the app never sees an unauthenticated request. Identity only: for role-based
# access the app must read the groups claim from the x-amzn-oidc-data JWT.
locals {
  oidc_secret = var.has_cert && var.oidc_secret_name != "" ? jsondecode(data.aws_secretsmanager_secret_version.oidc[0].secret_string) : {}
  # The secret's ORG_DOMAIN_URL may carry a trailing slash.
  okta_org_url = try(trimsuffix(local.oidc_secret["ORG_DOMAIN_URL"], "/"), "")
  # Optional OKTA_LOGOUT_URL key in the same secret; falls back to var.okta_logout_url.
  okta_logout_url = try(local.oidc_secret["OKTA_LOGOUT_URL"], var.okta_logout_url)
}

resource "aws_lb_listener_rule" "oidc" {
  # HTTPS-only mode (has_cert with no oidc_secret_name) skips the Okta login.
  count = var.has_cert && var.oidc_secret_name != "" ? 1 : 0

  listener_arn = aws_lb_listener.https[0].arn
  priority     = 1

  action {
    type = "authenticate-oidc"

    authenticate_oidc {
      authorization_endpoint     = "${local.okta_org_url}/oauth2/v1/authorize"
      issuer                     = local.okta_org_url
      token_endpoint             = "${local.okta_org_url}/oauth2/v1/token"
      user_info_endpoint         = "${local.okta_org_url}/oauth2/v1/userinfo"
      client_id                  = local.oidc_secret["CLIENT_ID"]
      client_secret              = local.oidc_secret["CLIENT_SECRET"]
      session_cookie_name        = "AWSELBAuthSessionCookie-${local.name}"
      scope                      = "openid profile email groups"
      on_unauthenticated_request = "authenticate"
    }
  }

  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.portal.arn
  }

  condition {
    path_pattern {
      values = ["/*"]
    }
  }
}

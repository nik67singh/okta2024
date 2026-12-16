resource "aws_lb" "locust" {
  name                       = "tdi-locust${local.slug_suffix}"
  internal                   = true
  load_balancer_type         = "application"
  security_groups            = [aws_security_group.alb.id]
  subnets                    = var.public_subnet_ids
  enable_deletion_protection = true

  tags = { Name = "tdi-locust${local.slug_suffix}" }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_lb_target_group" "master" {
  #checkov:skip=CKV_AWS_378:Internal target group; HTTP acceptable within the VPC
  name        = "tdi-locust-master${local.slug_suffix}"
  port        = 8089
  protocol    = "HTTP"
  vpc_id      = var.vpc_id
  target_type = "ip"

  health_check {
    path                = "/"
    interval            = 30
    healthy_threshold   = 2
    unhealthy_threshold = 3
    timeout             = 5
  }

  tags = { Name = "tdi-locust-master${local.slug_suffix}" }
}

resource "aws_lb_listener" "http" {
  #checkov:skip=CKV_AWS_2:Internal ALB; HTTPS listener optionally provisioned when has_cert is true
  #checkov:skip=CKV_AWS_103:Internal ALB; TLS 1.2 enforcement not required for intra-VPC traffic
  count             = var.has_cert ? 0 : 1
  load_balancer_arn = aws_lb.locust.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.master.arn
  }
}

data "aws_acm_certificate" "locust" {
  count       = var.has_cert ? 1 : 0
  domain      = local.locust_ui_host
  statuses    = ["ISSUED"]
  most_recent = true
}

resource "aws_lb_listener" "https" {
  count             = var.has_cert ? 1 : 0
  load_balancer_arn = aws_lb.locust.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = data.aws_acm_certificate.locust[0].arn

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.master.arn
  }
}

# `secret_string` is marked sensitive by the provider; the
# value lands in the (S3, encrypted-at-rest) Terraform state.
#
# Gated on has_sso, not has_cert — a cert can be issued well before the SSO app exists,
# and until oidc_secret_name is filled in this data source would look up a secret
# literally named "" and fail plan/apply for the whole agent, including changes with
# nothing to do with SSO. has_sso's validation rules (variables.tf) enforce that it
# can only be true alongside has_cert and a real secret name.
data "aws_secretsmanager_secret_version" "oidc" {
  count     = var.has_sso ? 1 : 0
  secret_id = var.oidc_secret_name
}

resource "aws_lb_listener_rule" "oidc" {
  count        = var.has_sso ? 1 : 0
  listener_arn = aws_lb_listener.https[0].arn
  priority     = 1

  action {
    type = "authenticate-oidc"

    authenticate_oidc {
      authorization_endpoint     = "https://okta.okta.com/oauth2/default/v1/authorize"
      issuer                     = "https://okta.okta.com/oauth2/default"
      token_endpoint             = "https://okta.okta.com/oauth2/default/v1/token"
      user_info_endpoint         = "https://okta.okta.com/oauth2/default/v1/userinfo"
      client_id                  = jsondecode(data.aws_secretsmanager_secret_version.oidc[0].secret_string)["CLIENT_ID"]
      client_secret              = jsondecode(data.aws_secretsmanager_secret_version.oidc[0].secret_string)["CLIENT_SECRET"]
      session_cookie_name        = "AWSELBAuthSessionCookie${local.slug_suffix}"
      scope                      = "openid"
      on_unauthenticated_request = "authenticate"
    }
  }

  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.master.arn
  }

  condition {
    path_pattern {
      values = ["/*"]
    }
  }
}

# Surface the unprotected window: HTTPS is up but the OIDC rule is not.
#
# With has_sso an explicit input, turning SSO off is now a deliberate act rather than a
# side effect of a blank secret name, so this no longer needs to guard against a silent
# destroy. It still reports the state, because "HTTPS listener serving with no
# authenticate rule" is worth seeing in plan output: the listener's default action
# forwards straight to the target group, so nothing gates access to the Locust UI.
# Expected while an SSO app is pending approval; a surprise otherwise.
#
# A check block rather than a lifecycle precondition: preconditions are evaluated per
# resource instance, so at count = 0 there is no instance and the condition never runs
# — it would be inert in exactly the case worth reporting. Note check blocks emit a
# WARNING, not an error: informational, does not block the apply.
check "locust_ui_has_sso_when_https_enabled" {
  assert {
    condition     = !var.has_cert || var.has_sso
    error_message = "The Locust UI is served over HTTPS with no OIDC authenticate rule (has_cert = true, has_sso = false), so it is reachable without SSO. Expected while the SSO intake form is pending; once the app is approved and its credentials are in Secrets Manager, set oidc_secret_name and has_sso = true."
  }
}

locals {
  # Integration URI hostname: prefer explicit nlb_backend_domain (for TLS SNI match)
  # over raw private NLB DNS (which AWS ACM certs cannot cover).
  nlb_integration_host = var.nlb_backend_domain != "" ? var.nlb_backend_domain : var.nlb_dns_name

  # BTVULN-669/673 — see infra/modules/kb-ingestion-lambda for full context.
  automation_role_boundary_arn = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/litellm-external-automation-role-boundary"
}

locals {
  # Prefix for every named resource. Keep it <= 32 characters: ALB and target
  # group names are capped at 32, and several resources append a suffix.
  name = "tdi-test-automation-portal"

  # Scheme and host both depend on has_cert. In certificate mode there is no HTTP
  # listener, and the ACM certificate is issued for portal_host rather than the
  # ALB's own hostname — so http://<alb-dns> there would be unreachable and
  # would also fail TLS validation.
  portal_url = var.has_cert ? "https://${var.portal_host}" : "http://${aws_lb.portal.dns_name}"

  tags = {
    Name    = local.name
    Project = "tdi-test-automation-portal"
    Ticket  = "DPE-688"
  }
}

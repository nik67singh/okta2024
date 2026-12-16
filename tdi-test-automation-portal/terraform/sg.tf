# This file is the spike's only access control. No SSO yet, so reachability is
# gated purely on the VPN CIDR — verified by loading the ALB on VPN (works) and
# off VPN (times out).
resource "aws_security_group" "alb" {
  name        = "${local.name}-alb"
  description = "Inbound to the TDI portal ALB, restricted to VPN CIDRs"
  vpc_id      = var.vpc_id

  # Must track alb.tf's listener: has_cert = false provisions only the HTTP
  # listener, has_cert = true only the HTTPS one. A fixed port 80 rule would
  # make the portal completely unreachable in certificate mode.
  ingress {
    description = var.has_cert ? "Portal UI over VPN (HTTPS)" : "Portal UI over VPN (HTTP)"
    from_port   = var.has_cert ? 443 : 80
    to_port     = var.has_cert ? 443 : 80
    protocol    = "tcp"
    cidr_blocks = var.allowed_cidr_blocks
  }

  egress {
    #checkov:skip=CKV_AWS_382:ALB must reach the task on an ephemeral port
    description = "To the ECS task"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  lifecycle {
    create_before_destroy = true
  }

  tags = local.tags
}

resource "aws_security_group" "task" {
  name        = "${local.name}-task"
  description = "TDI portal Fargate task"
  vpc_id      = var.vpc_id

  ingress {
    description     = "App traffic from the ALB only"
    from_port       = var.container_port
    to_port         = var.container_port
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }

  # Egress is required: the task pulls its image from ECR and, on start, Reflex
  # rebuilds the frontend (bun/npm registry + the bun binary download).
  egress {
    #checkov:skip=CKV_AWS_382:Needs ECR, CloudWatch Logs and the npm registry
    description = "Outbound for ECR, logs and the frontend build"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = local.tags
}

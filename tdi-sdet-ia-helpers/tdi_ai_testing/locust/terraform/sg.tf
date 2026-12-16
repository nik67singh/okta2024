resource "aws_security_group" "alb" {
  name        = "tdi-locust-alb${local.slug_suffix}"
  description = "Inbound HTTP/HTTPS to Locust web UI via ALB"
  vpc_id      = var.vpc_id

  dynamic "ingress" {
    for_each = var.has_cert ? [] : [1]
    content {
      description = "Locust web UI"
      from_port   = 80
      to_port     = 80
      protocol    = "tcp"
      cidr_blocks = var.allowed_cidr_blocks
    }
  }

  dynamic "ingress" {
    for_each = var.has_cert ? [1] : []
    content {
      description = "Locust web UI (HTTPS)"
      from_port   = 443
      to_port     = 443
      protocol    = "tcp"
      cidr_blocks = var.allowed_cidr_blocks
    }
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  lifecycle {
    create_before_destroy = true
  }

  tags = { Name = "tdi-locust-alb${local.slug_suffix}" }
}

resource "aws_security_group" "master" {
  name        = "tdi-locust-master${local.slug_suffix}"
  description = "Locust master ECS task"
  vpc_id      = var.vpc_id

  ingress {
    description     = "Web UI from ALB"
    from_port       = 8089
    to_port         = 8089
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }

  # This grants the trusted portal backend access to the entire listener,
  # including legacy routes; bearer authentication protects /portal-api only.
  dynamic "ingress" {
    for_each = var.portal_task_security_group_id != "" ? [var.portal_task_security_group_id] : []
    content {
      description     = "Private control from portal task only"
      from_port       = 8089
      to_port         = 8089
      protocol        = "tcp"
      security_groups = [ingress.value]
    }
  }

  ingress {
    description     = "Worker communication"
    from_port       = 5557
    to_port         = 5558
    protocol        = "tcp"
    security_groups = [aws_security_group.worker.id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "tdi-locust-master${local.slug_suffix}" }
}

resource "aws_security_group" "worker" {
  name        = "tdi-locust-worker${local.slug_suffix}"
  description = "Locust worker ECS tasks - egress only"
  vpc_id      = var.vpc_id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "tdi-locust-worker${local.slug_suffix}" }
}
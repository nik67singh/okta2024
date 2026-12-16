# Axe runners: the Accessibility tab's scans, on their own ECS service so
# headless Chromium never shares the portal task's CPU and memory.
#
# No load balancer and no inbound port. The portal queues a scan in its
# Postgres (axe_jobs); each runner claims one job at a time, writes progress
# back, and saves the report (tdi_portal/axe_runner.py). Capacity is the task
# count: var.axe_runner_count scans at once, the rest wait in order. Scale with
# the variable (or, for a quick change, the scale_axe_runners_command output).
#
# The test-user secrets are read here, not by the portal: only this role may
# read them.

resource "aws_ecr_repository" "axe_runner" {
  #checkov:skip=CKV_AWS_51:Mutable tags wanted so the spike can redeploy :latest
  name = "${local.name}-axe-runner"

  force_delete         = true
  image_tag_mutability = "MUTABLE"

  encryption_configuration {
    encryption_type = "KMS"
    kms_key         = aws_kms_key.ecr.arn
  }

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = local.tags
}

resource "aws_cloudwatch_log_group" "axe_runner" {
  #checkov:skip=CKV_AWS_158:KMS encryption not required; the runner logs page names and timings, never credentials
  #checkov:skip=CKV_AWS_338:Retention is variable-driven (var.log_retention_days), as for the portal's logs
  name              = "/ecs/${local.name}-axe-runner"
  retention_in_days = var.log_retention_days

  tags = local.tags
}

resource "aws_iam_role" "axe_runner_task" {
  name = "${local.name}-axe-runner-task"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  tags = local.tags
}

resource "aws_iam_role_policy" "axe_runner_logs" {
  name = "${local.name}-axe-runner-logs"
  role = aws_iam_role.axe_runner_task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
      Resource = "${aws_cloudwatch_log_group.axe_runner.arn}:*"
    }]
  })
}

# Test users for signed-in scans (tdi_portal/axe_scan.py credentials()): read
# at runtime, so the passwords never land in the task definition or
# environment, and never reach the browser. Read-only.
#
# By name pattern, not a fixed list: every test-user secret follows
# <Project>_<ENV>_Credentials, so a new project or environment's secret is
# readable as soon as it's created, with no Terraform change or deploy. Who may
# *use* one is decided in the portal: the Run accessibility scans permission,
# plus membership of the project's team for a signed-in scan. Narrow the
# pattern list (axe_test_user_secret_patterns) to tighten it.
#
# They use the default aws/secretsmanager key, which needs no kms:Decrypt grant.
# A secret with its own resource policy that names other principals only (e.g.
# Okta_One_UAT_Credentials, written for the Locust role) still allows this
# role: an identity policy grant is enough in the same account unless the
# resource policy has an explicit Deny.
resource "aws_iam_role_policy" "axe_runner_test_users" {
  count = length(var.axe_test_user_secret_patterns) > 0 ? 1 : 0

  name = "${local.name}-axe-runner-test-users"
  role = aws_iam_role.axe_runner_task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid    = "ReadAxeTestUserSecrets"
      Effect = "Allow"
      Action = ["secretsmanager:GetSecretValue"]
      # "-??????" is the random six-character suffix Secrets Manager appends to
      # every secret ARN.
      Resource = [for n in var.axe_test_user_secret_patterns :
        "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:${n}-??????"
      ]
    }]
  })
}

# A runner turns on ECS task scale-in protection while it holds a scan
# (tdi_portal/axe_runner.py set_protection) and off when the scan ends, so
# deployments and lower desired counts wait instead of cutting a scan short.
# Only for tasks in this cluster.
resource "aws_iam_role_policy" "axe_runner_task_protection" {
  name = "${local.name}-axe-runner-task-protection"
  role = aws_iam_role.axe_runner_task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "ProtectOwnTaskWhileScanning"
      Effect   = "Allow"
      Action   = ["ecs:UpdateTaskProtection", "ecs:GetTaskProtection"]
      Resource = "arn:aws:ecs:${var.aws_region}:${data.aws_caller_identity.current.account_id}:task/${aws_ecs_cluster.main.name}/*"
    }]
  })
}

resource "aws_security_group" "axe_runner" {
  name        = "${local.name}-axe-runner"
  description = "TDI portal axe runner tasks - no inbound"
  vpc_id      = var.vpc_id

  # Outbound only: the scanned bots (over the VPN routes), Secrets Manager,
  # the database, ECR and logs. In-browser requests are limited further by
  # axe_scan.guard_page (https only, never loopback, metadata or credential addresses).
  egress {
    #checkov:skip=CKV_AWS_382:Scans reach the bots on Okta-internal and public addresses
    description = "Outbound for the scanned pages, AWS APIs and the database"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = local.tags
}

data "aws_ecr_image" "axe_runner" {
  count           = var.axe_runner_count > 0 ? 1 : 0
  repository_name = aws_ecr_repository.axe_runner.name
  image_tag       = var.image_tag
}

resource "aws_ecs_task_definition" "axe_runner" {
  #checkov:skip=CKV_AWS_336:Chromium writes its profile and crash dumps under /tmp and the home directory
  family                   = "${local.name}-axe-runner"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = tostring(var.axe_runner_cpu)
  memory                   = tostring(var.axe_runner_memory)
  # The portal's execution role already pulls from this KMS key and reads the
  # database password secret, which is all the agent needs here too.
  execution_role_arn = aws_iam_role.execution.arn
  task_role_arn      = aws_iam_role.axe_runner_task.arn

  container_definitions = jsonencode([{
    name      = "${local.name}-axe-runner"
    image     = "${aws_ecr_repository.axe_runner.repository_url}:${var.image_tag}"
    essential = true

    # Scale-in protection (below) keeps ECS from choosing a busy runner to stop
    # in a rollout or scale-down; it waits for the scan. This is only the
    # last resort, for a stop ECS doesn't hold off (a host retiring, a manual
    # stop-task): the runner stops claiming and gets 120 s, the Fargate maximum.
    stopTimeout = 120

    environment = [
      { name = "AWS_REGION", value = var.aws_region },
      { name = "TDI_DB_HOST", value = aws_db_instance.portal.address },
      { name = "TDI_DB_PORT", value = tostring(aws_db_instance.portal.port) },
      { name = "TDI_DB_NAME", value = aws_db_instance.portal.db_name },
      { name = "TDI_DB_USER", value = aws_db_instance.portal.username },
    ]

    secrets = [{
      name      = "TDI_DB_PASSWORD"
      valueFrom = "${aws_db_instance.portal.master_user_secret[0].secret_arn}:password::"
    }]

    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.axe_runner.name
        awslogs-region        = var.aws_region
        awslogs-stream-prefix = "axe-runner"
      }
    }
  }])

  tags = local.tags
}

resource "aws_ecs_service" "axe_runner" {
  name            = "${local.name}-axe-runner"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.axe_runner.arn
  launch_type     = "FARGATE"

  desired_count = var.axe_runner_count

  # Keep at least half the runners scanning through a rollout. A runner with a
  # scan in hand is protected from scale-in, so the rollout replaces it only
  # once its scan is saved.
  deployment_minimum_healthy_percent = 50
  deployment_maximum_percent         = 200

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  wait_for_steady_state  = var.wait_for_steady_state
  enable_execute_command = false

  network_configuration {
    subnets          = var.ecs_subnet_ids
    security_groups  = [aws_security_group.axe_runner.id]
    assign_public_ip = false
  }

  propagate_tags = "SERVICE"

  depends_on = [data.aws_ecr_image.axe_runner]

  tags = local.tags
}

resource "aws_ecs_cluster" "main" {
  name = "${var.cluster_name}${local.slug_suffix}"

  setting {
    name  = "containerInsights"
    value = "enabled"
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_cloudwatch_log_group" "locust" {
  #checkov:skip=CKV_AWS_158:KMS encryption not required for internal load-test logs
  name              = "/ecs/tdi-locust${local.slug_suffix}"
  retention_in_days = 365
}

locals {
  log_config = {
    logDriver = "awslogs"
    options = {
      awslogs-group         = aws_cloudwatch_log_group.locust.name
      awslogs-region        = var.aws_region
      awslogs-stream-prefix = "locust"
    }
  }
}

# ---------------------------------------------------------------------------
# Master
# ---------------------------------------------------------------------------

resource "aws_ecs_task_definition" "master" {
  #checkov:skip=CKV_AWS_336:Master writes HTML/CSV reports to /tmp; read-only root filesystem requires a tmpfs volume mount not yet provisioned
  family                   = "tdi-locust-master${local.slug_suffix}"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = tostring(var.master_cpu)
  memory                   = tostring(var.master_memory)
  execution_role_arn       = aws_iam_role.execution_role.arn
  task_role_arn            = aws_iam_role.task_role.arn

  container_definitions = jsonencode([{
    name      = "locust-master${local.slug_suffix}"
    image     = "${aws_ecr_repository.locust.repository_url}:${var.image_tag}"
    essential = true

    portMappings = [
      { containerPort = 8089, protocol = "tcp" },
      { containerPort = 5557, protocol = "tcp" },
      { containerPort = 5558, protocol = "tcp" },
    ]

    command = [
      "-f", "/locustfile.py",
      "--master",
      "--html", "/tmp/locust_report.html",
      "--csv", "/tmp/locust_results",
      "--csv-full-history",
    ]

    environment = concat([
      { name = "AWS_REGION", value = var.aws_region },
      { name = "EXPECTED_WORKERS", value = tostring(var.worker_count) },
      { name = "LOCUST_CONFIG_PATH", value = "/mnt/load_profile.yml" },
      { name = "QUERIES_PATH", value = "/mnt/load_queries.json" },
      { name = "QUERY_METHODS_PATH", value = "/query_methods.py" },
      { name = "SECRET_NAME_LOCATOR", value = var.secret_name_locator },
      ], var.portal_secret_arn != "" ? [
      # Reference only: the master fetches the token through its task role.
      { name = "TDI_LOCUST_PORTAL_SECRET_ARN", value = var.portal_secret_arn },
      ] : [], var.has_cert ? [
      # Browser-reachable console address, for Slack and report links on runs started
      # without anyone opening the console. Same host the ALB certificate covers.
      { name = "LOCUST_PUBLIC_URL", value = "https://${local.locust_ui_host}" },
    ] : [])

    logConfiguration = local.log_config
  }])
}

resource "aws_ecs_service" "master" {
  name            = "tdi-locust-master${local.slug_suffix}"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.master.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  # One authoritative in-memory reservation owner per project. Stop the old
  # master before starting its replacement; never deploy during an active run.
  deployment_minimum_healthy_percent = 0
  deployment_maximum_percent         = 100

  network_configuration {
    subnets          = var.ecs_subnet_ids
    security_groups  = [aws_security_group.master.id]
    assign_public_ip = false
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.master.arn
    container_name   = "locust-master${local.slug_suffix}"
    container_port   = 8089
  }

  service_registries {
    registry_arn = aws_service_discovery_service.master.arn
  }

  depends_on = [aws_lb_listener.http]
}

# ---------------------------------------------------------------------------
# Workers
# ---------------------------------------------------------------------------

resource "aws_ecs_task_definition" "worker" {
  family                   = "tdi-locust-worker${local.slug_suffix}"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = tostring(var.worker_cpu)
  memory                   = tostring(var.worker_memory)
  execution_role_arn       = aws_iam_role.execution_role.arn
  task_role_arn            = aws_iam_role.task_role.arn

  container_definitions = jsonencode([{
    name      = "locust-worker${local.slug_suffix}"
    image     = "${aws_ecr_repository.locust.repository_url}:${var.image_tag}"
    essential = true

    command = [
      "-f", "/locustfile.py",
      "--worker",
      "--master-host", "master.locust${local.slug_suffix}.internal",
    ]

    environment = [
      { name = "LOCUST_CONFIG_PATH", value = "/mnt/load_profile.yml" },
      { name = "QUERIES_PATH", value = "/mnt/load_queries.json" },
      { name = "QUERY_METHODS_PATH", value = "/query_methods.py" },
      { name = "SECRET_NAME_LOCATOR", value = var.secret_name_locator },
    ]

    readonlyRootFilesystem = true

    logConfiguration = local.log_config
  }])
}

resource "aws_ecs_service" "worker" {
  name            = "tdi-locust-worker${local.slug_suffix}"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.worker.arn
  desired_count   = var.worker_count
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = var.ecs_subnet_ids
    security_groups  = [aws_security_group.worker.id]
    assign_public_ip = false
  }

  depends_on = [aws_ecs_service.master]
}
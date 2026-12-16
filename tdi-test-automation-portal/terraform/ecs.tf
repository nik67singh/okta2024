resource "aws_ecs_cluster" "main" {
  name = local.name

  setting {
    name  = "containerInsights"
    value = "enabled"
  }

  tags = local.tags
}

resource "aws_cloudwatch_log_group" "portal" {
  #checkov:skip=CKV_AWS_158:KMS encryption not required for internal portal logs; revisit if the portal ever logs report contents
  #checkov:skip=CKV_AWS_338:Retention is variable-driven (var.log_retention_days) — 7 days for the spike, 30 for Phase 1. A year of hello-world container logs is pure cost; raise the variable if the portal ever logs anything worth auditing.
  name              = "/ecs/${local.name}"
  retention_in_days = var.log_retention_days

  tags = local.tags
}

# GUARDRAIL — if a caller sets desired_count > 0 (the bootstrap default is 0),
# confirm the image actually exists in ECR before the service tries to use it.
# Without this, creating the service with wait_for_steady_state = true against
# a tag that was never pushed leaves the apply hanging until ECS gives up on
# the task's failed image pull, rather than failing fast with a clear cause.
data "aws_ecr_image" "portal" {
  count           = var.desired_count > 0 ? 1 : 0
  repository_name = aws_ecr_repository.portal.name
  image_tag       = var.image_tag
}

resource "aws_ecs_task_definition" "portal" {
  #checkov:skip=CKV_AWS_336:Reflex recompiles its frontend into /app/.web on start, so the root filesystem cannot be read-only
  family                   = local.name
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = tostring(var.task_cpu)
  memory                   = tostring(var.task_memory)
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn

  container_definitions = jsonencode([{
    name      = local.name
    image     = "${aws_ecr_repository.portal.repository_url}:${var.image_tag}"
    essential = true

    # Single port: `reflex run --env prod` serves the static frontend and the
    # backend (event websocket, /ping, /_upload, /_health) together on 3000.
    portMappings = [
      { containerPort = var.container_port, protocol = "tcp" },
    ]

    # Only the non-secret, no-auth Redis endpoint may use a plain environment
    # entry. Authenticated URLs are supplied via ECS `secrets` below; Terraform
    # state contains the Secrets Manager ARN, never the secret value.
    environment = concat(
      [
        { name = "TDI_DB_HOST", value = aws_db_instance.portal.address },
        { name = "TDI_DB_PORT", value = tostring(aws_db_instance.portal.port) },
        { name = "TDI_DB_NAME", value = aws_db_instance.portal.db_name },
        # auth.py verifies the x-amzn-oidc-data JWT's signer against this. Without
        # it every request is treated as anonymous (fail closed), never as an
        # unverified identity. TDI_ALLOW_UNSIGNED_DEV must never be set here.
        { name = "AWS_REGION", value = var.aws_region },
        { name = "TDI_ALB_ARN", value = aws_lb.portal.arn },
        { name = "TDI_DB_USER", value = aws_db_instance.portal.username },
      ],
      # Without this the frontend connects to ws://<alb-host>:3000/_event: Reflex
      # defaults api_url to localhost:3000 and only swaps the hostname for the
      # page's, keeping :3000. The ALB listens on 80/443, so the event WebSocket
      # never connects and no event (including the reports on_load) runs.
      # Read at container start, when `reflex run --env prod` rebuilds the frontend.
      [{ name = "REFLEX_API_URL", value = local.portal_url }],
      var.redis_url != "" ? [{ name = "REFLEX_REDIS_URL", value = var.redis_url }] : [],
      # The ARN is not secret; the value is fetched at runtime via the task role.
      local.okta_logout_url != "" ? [{ name = "TDI_OKTA_LOGOUT_URL", value = local.okta_logout_url }] : [],
      var.github_app_secret_arn != "" ? [{ name = "TDI_GITHUB_APP_SECRET_ARN", value = var.github_app_secret_arn }] : [],
      # Private origins and ARN references only; bearer tokens stay server-side.
      length(var.locust_runners) > 0 ? [{ name = "TDI_LOCUST_RUNNERS", value = jsonencode(var.locust_runners) }] : [],
      var.jira_secret_arn != "" ? [
        { name = "TDI_JIRA_SECRET_ARN", value = var.jira_secret_arn },
        { name = "TDI_JIRA_PROJECT_KEY", value = var.jira_project_key },
      ] : [],
      var.grafana_secret_arn != "" ? [{ name = "TDI_GRAFANA_SECRET_ARN", value = var.grafana_secret_arn }] : [],
      var.github_actions_dispatch ? [{ name = "GITHUB_ACTIONS_DISPATCH", value = "1" }] : [],
    )

    secrets = concat(
      [
        # RDS-managed secret is JSON; "password::" selects that key.
        {
          name      = "TDI_DB_PASSWORD"
          valueFrom = "${aws_db_instance.portal.master_user_secret[0].secret_arn}:password::"
        },
      ],
      var.redis_url_secret_arn != "" ? [{
        name      = "REFLEX_REDIS_URL"
        valueFrom = var.redis_url_secret_arn
      }] : [],
    )

    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.portal.name
        awslogs-region        = var.aws_region
        awslogs-stream-prefix = "portal"
      }
    }
  }])

  tags = local.tags
}

resource "aws_ecs_service" "portal" {
  name            = local.name
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.portal.arn
  launch_type     = "FARGATE"

  # GUARDRAIL — enforced at plan time by the precondition below, not just
  # documented. Reflex defaults to state_manager_mode = DISK
  # (reflex_base/config.py:249), keeping per-session state on the container's
  # local disk. On Fargate that is per-task ephemeral storage, so task B cannot
  # see task A's sessions, and ALB stickiness only hides that until a task is
  # replaced. Provision Redis (redis.tf) and set var.redis_url first.
  lifecycle {
    precondition {
      condition = (
        # Either exactly one Redis connection form is configured, OR this is a
        # single fixed task and neither is needed. Never allow both URL forms.
        (var.redis_url != "" && var.redis_url_secret_arn == "") ||
        (var.redis_url == "" && var.redis_url_secret_arn != "") ||
        (var.redis_url == "" && var.redis_url_secret_arn == "" && var.desired_count <= 1 && !var.enable_autoscaling)
      )
      error_message = <<-EOT
        Running more than one task requires shared session state, supplied by
        exactly one of redis_url (no-auth internal endpoint) or
        redis_url_secret_arn (Secrets Manager reference to an authenticated URL).

        You set desired_count=${var.desired_count} / enable_autoscaling=${var.enable_autoscaling}
        with either neither or both Redis values configured. Reflex stores
        session state on the container's local disk by default, so a second task
        cannot see the first task's sessions.

        Provision Redis (uncomment terraform/redis.tf), then configure exactly
        one Redis URL form. For auth-token URLs use redis_url_secret_arn so the
        value is not exposed in the task definition or Terraform state. Otherwise
        keep desired_count = 1 with autoscaling off.
      EOT
    }
  }

  # No `ignore_changes = [desired_count]` here. It cannot be made conditional
  # (lifecycle takes literals only), and unconditionally ignoring it would make
  # var.desired_count a permanent no-op in the default, non-autoscaled case.
  #
  # desired_count is an explicit operator-controlled knob. If autoscaling is
  # enabled, keep it equal to autoscaling_min_capacity; the target-tracking
  # policy scales within [min_capacity,max_capacity] after this baseline.
  desired_count = var.desired_count

  deployment_minimum_healthy_percent = var.deployment_minimum_healthy_percent
  deployment_maximum_percent         = var.deployment_maximum_percent

  # Without this, a rollout whose task never becomes healthy sits IN_PROGRESS
  # indefinitely — no downtime, but no rollback and no alert either.
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  wait_for_steady_state  = var.wait_for_steady_state
  enable_execute_command = var.enable_execute_command

  # Reflex recompiles the frontend on start (30-60s observed locally), so the
  # task needs time to bind its port before failed health checks count.
  health_check_grace_period_seconds = 180

  network_configuration {
    subnets          = var.ecs_subnet_ids
    security_groups  = [aws_security_group.task.id]
    assign_public_ip = false
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.portal.arn
    container_name   = local.name
    container_port   = var.container_port
  }

  propagate_tags = "SERVICE"

  depends_on = [aws_lb_listener.http, aws_lb_listener.https]

  tags = local.tags
}

# ---------------------------------------------------------------------------
# Autoscaling (off by default — see the desired_count guardrail above)
#
# ECS desired count is owned by Terraform as the baseline (desired_count should
# equal autoscaling_min_capacity). Application Auto Scaling adjusts it within
# the registered min/max range. Avoid ignore_changes here: it is unconditional
# in Terraform lifecycle and would also suppress deliberate desired_count
# changes when autoscaling is off.
# ---------------------------------------------------------------------------

resource "aws_appautoscaling_target" "portal" {
  count = var.enable_autoscaling ? 1 : 0

  service_namespace  = "ecs"
  resource_id        = "service/${aws_ecs_cluster.main.name}/${aws_ecs_service.portal.name}"
  scalable_dimension = "ecs:service:DesiredCount"
  min_capacity       = var.autoscaling_min_capacity
  max_capacity       = var.autoscaling_max_capacity
}

resource "aws_appautoscaling_policy" "portal_cpu" {
  count = var.enable_autoscaling ? 1 : 0

  name               = "${local.name}-cpu-target-tracking"
  policy_type        = "TargetTrackingScaling"
  service_namespace  = aws_appautoscaling_target.portal[0].service_namespace
  resource_id        = aws_appautoscaling_target.portal[0].resource_id
  scalable_dimension = aws_appautoscaling_target.portal[0].scalable_dimension

  target_tracking_scaling_policy_configuration {
    target_value = var.autoscaling_cpu_target

    predefined_metric_specification {
      predefined_metric_type = "ECSServiceAverageCPUUtilization"
    }

    # Scale out readily, scale in slowly: a new task takes ~1 min to compile and
    # pass health checks, so thrashing is more expensive than a spare task.
    scale_out_cooldown = 60
    scale_in_cooldown  = 300
  }
}

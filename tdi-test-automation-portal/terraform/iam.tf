# Deliberately tighter than the Locust module this was copied from: that one
# attaches AmazonS3FullAccess and Secrets Manager read/write. The task role gets
# its own logs plus read-only access to the one reports bucket — no S3 writes,
# no other buckets, no secrets.
resource "aws_iam_role" "task" {
  name = "${local.name}-task"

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

resource "aws_iam_role_policy" "task_logs" {
  name = "${local.name}-task-logs"
  role = aws_iam_role.task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "logs:CreateLogStream",
        "logs:PutLogEvents",
      ]
      Resource = "${aws_cloudwatch_log_group.portal.arn}:*"
    }]
  })
}

# The dashboard lists every report in the bucket and reads the first 64 KB of
# each (tdi_portal/s3_reports.py). The /api/report links are presigned URLs
# signed with these same task-role credentials, so GetObject is also what lets
# a user's browser open a report. The bucket uses SSE-S3 (AES256), so no KMS
# permission is needed; a move to SSE-KMS would need kms:Decrypt here too.
resource "aws_iam_role_policy" "task_reports_read" {
  name = "${local.name}-task-reports-read"
  role = aws_iam_role.task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ListReportsBucket"
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = "arn:aws:s3:::${var.reports_bucket}"
      },
      {
        Sid      = "ReadReports"
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = "arn:aws:s3:::${var.reports_bucket}/*"
      },
    ]
  })
}

# The Performance tab lists each project's Locust runs (results.json) and links
# their HTML reports (tdi_portal/locust_reports.py). Those are in the projects'
# own Locust buckets, so this is separate from the dashboard's reports bucket,
# and read-only like it. Presigned report links are signed by this same role.
resource "aws_iam_role_policy" "task_locust_reports_read" {
  count = length(var.locust_report_buckets) > 0 ? 1 : 0

  name = "${local.name}-task-locust-reports-read"
  role = aws_iam_role.task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ListLocustReportBuckets"
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = [for b in var.locust_report_buckets : "arn:aws:s3:::${b}"]
      },
      {
        Sid      = "ReadLocustRuns"
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = [for b in var.locust_report_buckets : "arn:aws:s3:::${b}/*"]
      },
    ]
  })
}

# Native performance controls read one bearer-token secret per project at
# runtime. Separate from report access and from the runners' writable target
# cookie secrets. Uses the default aws/secretsmanager key; no secret values in TF.
resource "aws_iam_role_policy" "task_locust_control" {
  for_each = var.locust_runners

  name = "${local.name}-locust-control-${each.key}"
  role = aws_iam_role.task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "ReadLocustControlSecret"
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = each.value.secret_arn
    }]
  })
}

# GitHub App credentials (app id, installation id, private key) are read at
# runtime by tdi_portal/github_app.py, so this is the task role, not the
# execution role: the key never lands in the task definition or environment.
resource "aws_iam_role_policy" "task_github_app" {
  count = var.github_app_secret_arn != "" ? 1 : 0

  name = "${local.name}-task-github-app"
  role = aws_iam_role.task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [{
        Sid      = "ReadGithubAppSecret"
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = var.github_app_secret_arn
      }],
      var.github_app_secret_kms_key_arn != "" ? [{
        Sid      = "DecryptGithubAppSecret"
        Effect   = "Allow"
        Action   = ["kms:Decrypt"]
        Resource = var.github_app_secret_kms_key_arn
      }] : [],
    )
  })
}

# Jira service-account credentials are read at runtime by tdi_portal/jira.py
# (task role, not execution role): the API token never lands in the task
# definition or environment. The secret uses the default aws/secretsmanager key,
# which needs no kms:Decrypt grant.
resource "aws_iam_role_policy" "task_jira" {
  count = var.jira_secret_arn != "" ? 1 : 0

  name = "${local.name}-task-jira"
  role = aws_iam_role.task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "ReadJiraSecret"
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = var.jira_secret_arn
    }]
  })
}

# The Metrics tab's read-only Grafana Cloud token, read at runtime by
# tdi_portal/grafana.py, the same way as the Jira credentials above.
resource "aws_iam_role_policy" "task_grafana" {
  count = var.grafana_secret_arn != "" ? 1 : 0

  name = "${local.name}-task-grafana"
  role = aws_iam_role.task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "ReadGrafanaSecret"
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = var.grafana_secret_arn
    }]
  })
}

# The Dashboard's "AI analysis" of a frequently failing test calls Claude on
# Bedrock (tdi_portal/failure_analysis.py) through the global inference profile;
# keep this in step with failure_analysis.MODEL_ID. A profile call is checked
# against the profile and against each model ARN it routes to: the global
# profile lists a region-less one as well as the regional ones.
resource "aws_iam_role_policy" "task_bedrock" {
  name = "${local.name}-task-bedrock"
  role = aws_iam_role.task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid    = "InvokeFailureAnalysisModel"
      Effect = "Allow"
      Action = ["bedrock:InvokeModel"]
      Resource = [
        "arn:aws:bedrock:${var.aws_region}:${data.aws_caller_identity.current.account_id}:inference-profile/global.anthropic.claude-sonnet-5-5",
        "arn:aws:bedrock:*::foundation-model/anthropic.claude-sonnet-5-5",
        "arn:aws:bedrock:::foundation-model/anthropic.claude-sonnet-5-5",
      ]
    }]
  })
}

# ECS Exec (`aws ecs execute-command`) needs the task to open an SSM channel.
# This grants a shell into the running container to anyone holding the
# ecs:ExecuteCommand IAM permission — worth re-reviewing before the portal
# handles anything sensitive, not just left on by default indefinitely.
resource "aws_iam_role_policy" "task_exec" {
  count = var.enable_execute_command ? 1 : 0

  name = "${local.name}-task-exec"
  role = aws_iam_role.task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "ssmmessages:CreateControlChannel",
        "ssmmessages:CreateDataChannel",
        "ssmmessages:OpenControlChannel",
        "ssmmessages:OpenDataChannel",
      ]
      Resource = "*"
    }]
  })
}

# Separate role for the agent that pulls the image and writes the log stream,
# as distinct from what the running container itself may do.
resource "aws_iam_role" "execution" {
  name = "${local.name}-execution"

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

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# The execution role must decrypt the ECR repository's KMS key to pull the image.
resource "aws_iam_role_policy" "execution_kms" {
  name = "${local.name}-execution-kms"
  role = aws_iam_role.execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [
        {
          Effect   = "Allow"
          Action   = ["kms:Decrypt", "kms:DescribeKey"]
          Resource = aws_kms_key.ecr.arn
        }
      ],
      [
        {
          Sid      = "ReadDbPassword"
          Effect   = "Allow"
          Action   = ["secretsmanager:GetSecretValue"]
          Resource = aws_db_instance.portal.master_user_secret[0].secret_arn
        }
      ],
      var.redis_url_secret_arn != "" ? [
        {
          Effect   = "Allow"
          Action   = ["secretsmanager:GetSecretValue"]
          Resource = var.redis_url_secret_arn
        }
      ] : [],
      # ECS resolves the secret by calling Secrets Manager, which in turn calls
      # KMS on the caller's behalf. GetSecretValue above is not sufficient when
      # the secret is encrypted with a customer-managed key: the execution role
      # also needs kms:Decrypt on that specific key (the account's default
      # aws/secretsmanager key grants this implicitly, a CMK does not).
      var.redis_url_secret_arn != "" && var.redis_secret_kms_key_arn != "" ? [
        {
          Effect   = "Allow"
          Action   = ["kms:Decrypt"]
          Resource = var.redis_secret_kms_key_arn
        }
      ] : [],
    )
  })
}

resource "aws_iam_role" "task_role" {
  name = "tdi-load-task-role${local.slug_suffix}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "task_role_s3" {
  role       = aws_iam_role.task_role.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonS3FullAccess"
}

resource "aws_iam_role_policy" "task_role_secrets" {
  name  = "tdi-load-task-secrets-read${local.slug_suffix}"
  role  = aws_iam_role.task_role.name
  count = length(var.secret_name_locators) > 0 ? 1 : 0

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "secretsmanager:GetSecretValue",
        "secretsmanager:DescribeSecret",
      ]
      Resource = [
        for name in var.secret_name_locators :
        "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:${name}-*"
      ]
    }]
  })
}

resource "aws_iam_role_policy" "task_role_secrets_write" {
  name  = "tdi-load-task-secrets-write${local.slug_suffix}"
  role  = aws_iam_role.task_role.name
  count = length(var.secret_name_locators) > 0 ? 1 : 0

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "secretsmanager:PutSecretValue",
      ]
      Resource = [
        for name in var.secret_name_locators :
        "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:${name}-*"
      ]
    }]
  })
}

# Project-specific portal bearer token: runtime read-only, deliberately separate
# from the target login/cookie policies above, which also permit writes.
resource "aws_iam_role_policy" "task_role_portal_secret" {
  count = var.portal_secret_arn != "" ? 1 : 0

  name = "tdi-load-portal-secret${local.slug_suffix}"
  role = aws_iam_role.task_role.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = var.portal_secret_arn
    }]
  })
}

resource "aws_iam_role_policy_attachment" "task_role_logs" {
  role       = aws_iam_role.task_role.name
  policy_arn = "arn:aws:iam::aws:policy/CloudWatchLogsFullAccess"
}

resource "aws_iam_role" "execution_role" {
  name = "ecsTaskExecutionRole${local.slug_suffix}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "execution_role_policy" {
  role       = aws_iam_role.execution_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}
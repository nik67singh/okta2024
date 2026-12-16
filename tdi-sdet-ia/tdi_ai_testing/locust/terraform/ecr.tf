resource "aws_kms_key" "ecr" {
  description             = "KMS key for tdi-locust${local.slug_suffix} ECR repository"
  deletion_window_in_days = 30
  enable_key_rotation     = true

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "EnableIAMUserPermissions"
        Effect = "Allow"
        Principal = {
          AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root"
        }
        Action   = "kms:*"
        Resource = "*"
      },
      {
        Sid    = "AllowECRAccess"
        Effect = "Allow"
        Principal = {
          AWS = [
            aws_iam_role.execution_role.arn,
            aws_iam_role.task_role.arn,
            var.cicd_role_arn,
          ]
        }
        Action = [
          "kms:Encrypt",
          "kms:Decrypt",
          "kms:ReEncrypt*",
          "kms:GenerateDataKey*",
          "kms:DescribeKey",
        ]
        Resource = "*"
        Condition = {
          StringEquals = {
            "kms:CalledVia" = "ecr.amazonaws.com"
          }
        }
      },
    ]
  })

  tags = { Name = "tdi-locust-ecr${local.slug_suffix}" }
}

resource "aws_ecr_repository" "locust" {
  #checkov:skip=CKV_AWS_51:Mutable tags are currently desired for compatibility across deployments
  name                 = "tdi-locust${local.slug_suffix}"
  force_delete         = false
  image_tag_mutability = "MUTABLE"

  encryption_configuration {
    encryption_type = "KMS"
    kms_key         = aws_kms_key.ecr.arn
  }

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = { Name = "tdi-locust${local.slug_suffix}" }

  lifecycle {
    prevent_destroy = true
  }
}

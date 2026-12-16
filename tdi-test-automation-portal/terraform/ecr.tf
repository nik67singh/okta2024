resource "aws_kms_key" "ecr" {
  description             = "KMS key for the ${local.name} ECR repository"
  deletion_window_in_days = 7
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
            aws_iam_role.execution.arn,
            aws_iam_role.task.arn,
            aws_iam_role.axe_runner_task.arn,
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
        # kms:ViaService, NOT kms:CalledVia — the latter is not a KMS condition
        # key at all (the global one is aws:CalledVia), so it never matched and
        # this whole statement was silently inert. Inherited from
        # tdi-sdet-ia/tdi_ai_testing/locust/terraform/ecr.tf:38, which has the
        # same bug and should be fixed there too.
        Condition = {
          StringEquals = {
            "kms:ViaService" = "ecr.${var.aws_region}.amazonaws.com"
          }
        }
      },
      # ECR itself calls KMS for repository-level encryption/decryption, not only
      # the IAM roles above. Scoped to this account via kms:CallerAccount so the
      # service principal cannot be used as a confused deputy from elsewhere.
      # The repository creator (CI role) needs CreateGrant during ECR repo
      # creation. Restrict to AWS-resource grants issued by this account through
      # this region's ECR endpoint, and require ECR as grantee/retiring principal.
      # DescribeKey is granted separately below. ECR docs additionally require
      # RetireGrant on the caller's IAM policy when deleting a repository.
      {
        Sid    = "AllowCICDRoleToCreateECRGrants"
        Effect = "Allow"
        Principal = {
          AWS = var.cicd_role_arn
        }
        Action   = "kms:CreateGrant"
        Resource = "*"
        Condition = {
          Bool = {
            "kms:GrantIsForAWSResource" = "true"
          }
          StringEquals = {
            "kms:ViaService"    = "ecr.${var.aws_region}.amazonaws.com"
            "kms:CallerAccount" = data.aws_caller_identity.current.account_id
          }
        }
      },
      {
        Sid    = "AllowCICDRoleToDescribeAndRetireECRKey"
        Effect = "Allow"
        Principal = {
          AWS = var.cicd_role_arn
        }
        Action = [
          "kms:DescribeKey",
          "kms:RetireGrant",
        ]
        Resource = "*"
        Condition = {
          StringEquals = {
            "kms:CallerAccount" = data.aws_caller_identity.current.account_id
          }
        }
      },
      # ECR service performs data-key crypto using grants it creates on the key
      # above. ECR creates the grant during repository creation; kms:ViaService
      # confines crypto to this region's ECR endpoint.
      {
        Sid    = "AllowECRServiceUseOfTheKey"
        Effect = "Allow"
        Principal = {
          Service = "ecr.amazonaws.com"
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
            "kms:CallerAccount" = data.aws_caller_identity.current.account_id
            "kms:ViaService"    = "ecr.${var.aws_region}.amazonaws.com"
          }
        }
      },
    ]
  })

  tags = local.tags
}

resource "aws_ecr_repository" "portal" {
  #checkov:skip=CKV_AWS_51:Mutable tags wanted so the spike can redeploy :latest
  name = local.name

  # Unlike the Locust module, force_delete is on and there is no prevent_destroy
  # lifecycle block — this repository is meant to be torn down with the spike.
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

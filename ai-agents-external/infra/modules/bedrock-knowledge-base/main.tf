# =============================================================================
# BEDROCK KNOWLEDGE BASE + OPENSEARCH SERVERLESS
# =============================================================================
# Creates:
#   - OpenSearch Serverless vector collection (VECTORSEARCH)
#   - Vector index inside the collection (via opensearch provider)
#   - Bedrock Knowledge Base backed by the AOSS collection
#   - Data source: S3 bucket OR Web Crawler (configurable via data_source_type)
#   - IAM roles/policies for Bedrock <-> AOSS (and Bedrock <-> S3 when S3)
#
# Everything is managed by Terraform — no post-apply scripts needed.
# =============================================================================

locals {
  name_prefix = "${var.project_name}-${var.knowledge_base_name}-${var.environment}"

  # AOSS policy/collection names are capped at 32 chars — use a shorter form.
  aoss_name = "${var.project_name}-kb-${var.environment}"

  common_tags = merge(var.common_tags, {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "OpenTofu"
    Repository  = "ai-agents-external"
  })

  account_id = data.aws_caller_identity.current.account_id
  region     = data.aws_region.current.region

  # BTVULN-669/673 — every aws_iam_role created from under the litellm-external
  # automation role MUST set permissions_boundary to this ARN, or
  # iam:CreateRole returns 403. Constructed by name + account-id (the
  # automation role lacks iam:ListPolicies, so data "aws_iam_policy" is out).
  automation_role_boundary_arn = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/litellm-external-automation-role-boundary"

  embedding_model_arn = "arn:aws:bedrock:${local.region}::foundation-model/${var.embedding_model_id}"

  # Primary cosine index/KB naming (always created)
  cosine_vector_index_name = "${var.vector_index_name}-cosine"
  cosine_name_prefix       = "${local.name_prefix}-cosine"

  # Backup cosine index/KB naming (optional redundancy for UAT/PROD)
  backup_vector_index_name = "${var.vector_index_name}-cosine-backup"
  backup_name_prefix       = "${local.name_prefix}-cosine-backup"
  create_backup_cosine     = var.create_knowledge_base && var.create_cosine_knowledge_base

  # Legacy single data source support (backward compatibility)
  use_legacy_data_source = var.data_source_type != "" && length(var.data_sources) == 0

  # If legacy vars are set, create a single data source from them
  legacy_data_source = local.use_legacy_data_source ? [{
    name                           = "${local.name_prefix}-${lower(var.data_source_type)}-source"
    description                    = "${var.data_source_type} data source"
    type                           = var.data_source_type
    s3_bucket_arn                  = ""
    s3_inclusion_prefix            = ""
    web_seed_urls                  = var.web_crawler_seed_urls
    web_crawler_scope              = var.web_crawler_scope
    web_rate_limit                 = var.web_crawler_rate_limit
    web_inclusion_filters          = var.web_crawler_inclusion_filters
    web_exclusion_filters          = var.web_crawler_exclusion_filters
    chunking_strategy              = var.chunking_strategy != "" ? var.chunking_strategy : "HIERARCHICAL"
    hierarchical_parent_max_tokens = var.hierarchical_parent_max_tokens
    hierarchical_child_max_tokens  = var.hierarchical_child_max_tokens
    hierarchical_overlap_tokens    = var.hierarchical_overlap_tokens
    fixed_size_max_tokens          = var.fixed_size_max_tokens
    fixed_size_overlap_percentage  = var.fixed_size_overlap_percentage
    enable_lambda_transformation   = var.enable_lambda_transformation
  }] : []

  # Final data sources list: use new data_sources variable or fall back to legacy
  data_sources_list = length(var.data_sources) > 0 ? var.data_sources : local.legacy_data_source

  # Check if any data source needs S3 access (any S3 type data source)
  has_s3_data_sources = length([for ds in local.data_sources_list : ds if ds.type == "S3"]) > 0

  # Check if we need to create the managed KB documents bucket (S3 data sources without external bucket)
  needs_kb_documents_bucket = length([for ds in local.data_sources_list : ds if ds.type == "S3" && ds.s3_bucket_arn == ""]) > 0

  # Collect all external S3 bucket ARNs from data sources
  external_s3_bucket_arns = distinct([
    for ds in local.data_sources_list : ds.s3_bucket_arn
    if ds.type == "S3" && ds.s3_bucket_arn != ""
  ])

  # Check if any data source has Lambda hook enabled
  has_lambda_hooks = length([for ds in local.data_sources_list : ds if ds.enable_lambda_transformation]) > 0

  intermediate_storage_uri = local.has_lambda_hooks ? (
    "s3://${var.intermediate_storage_bucket_name}/${trim(var.intermediate_storage_prefix, "/")}/"
  ) : ""

  transformation_lambda_base_arn = local.has_lambda_hooks && var.transformation_lambda_arn != "" ? (
    length(regexall(":", var.transformation_lambda_arn)) > 6
    ? join(":", slice(split(":", var.transformation_lambda_arn), 0, 7))
    : var.transformation_lambda_arn
  ) : ""
}

# =============================================================================
# S3 BUCKET — document storage (only when data source type = S3 without bucket_arn)
# =============================================================================

resource "aws_s3_bucket" "kb_documents" {
  count = var.create_knowledge_base && local.needs_kb_documents_bucket ? 1 : 0

  bucket = "${local.name_prefix}-documents"

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-documents"
  })
}

resource "aws_s3_bucket_versioning" "kb_documents" {
  count  = var.create_knowledge_base && local.needs_kb_documents_bucket ? 1 : 0
  bucket = aws_s3_bucket.kb_documents[0].id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "kb_documents" {
  count  = var.create_knowledge_base && local.needs_kb_documents_bucket ? 1 : 0
  bucket = aws_s3_bucket.kb_documents[0].id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "kb_documents" {
  count  = var.create_knowledge_base && local.needs_kb_documents_bucket ? 1 : 0
  bucket = aws_s3_bucket.kb_documents[0].id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# =============================================================================
# OPENSEARCH SERVERLESS — Encryption policy
# =============================================================================

resource "aws_opensearchserverless_security_policy" "encryption" {
  count = var.create_knowledge_base ? 1 : 0

  name        = "${local.aoss_name}-enc"
  type        = "encryption"
  description = "Encryption policy for ${local.aoss_name} vector collection"

  policy = jsonencode({
    Rules = [{
      ResourceType = "collection"
      Resource     = ["collection/${local.aoss_name}"]
    }]
    AWSOwnedKey = true
  })
}

# =============================================================================
# OPENSEARCH SERVERLESS — Network policy
# =============================================================================

resource "aws_opensearchserverless_security_policy" "network" {
  count = var.create_knowledge_base ? 1 : 0

  name        = "${local.aoss_name}-net"
  type        = "network"
  description = "Network policy for ${local.aoss_name} vector collection"

  policy = jsonencode([{
    Rules = [
      {
        ResourceType = "collection"
        Resource     = ["collection/${local.aoss_name}"]
      },
      {
        ResourceType = "dashboard"
        Resource     = ["collection/${local.aoss_name}"]
      }
    ]
    # AllowFromPublic must be the literal true in AOSS network policies — the API rejects false.
    # To restrict to VPC-only access, replace AllowFromPublic with SourceVPCEs (a different
    # policy shape) and provision an AOSS VPC endpoint. Changing an existing public collection
    # to private requires collection recreation.
    AllowFromPublic = true
  }])
}

# =============================================================================
# OPENSEARCH SERVERLESS — Data access policy
# =============================================================================

resource "aws_opensearchserverless_access_policy" "bedrock_kb" {
  count = var.create_knowledge_base ? 1 : 0

  name        = "${local.aoss_name}-acc"
  type        = "data"
  description = "Data access for Bedrock KB role, Terraform deployer, and additional principals"

  policy = jsonencode([{
    Rules = [
      {
        ResourceType = "collection"
        Resource     = ["collection/${local.aoss_name}"]
        Permission = [
          "aoss:CreateCollectionItems",
          "aoss:DeleteCollectionItems",
          "aoss:UpdateCollectionItems",
          "aoss:DescribeCollectionItems"
        ]
      },
      {
        ResourceType = "index"
        Resource     = ["index/${local.aoss_name}/*"]
        Permission = [
          "aoss:CreateIndex",
          "aoss:DeleteIndex",
          "aoss:UpdateIndex",
          "aoss:DescribeIndex",
          "aoss:ReadDocument",
          "aoss:WriteDocument"
        ]
      }
    ]
    # Bedrock KB role (runtime) + explicitly listed principals via aoss_additional_data_access_principals.
    # Do NOT include data.aws_iam_session_context.current.issuer_arn here — it evaluates to the
    # local SSO role when applied manually and to the CI automation role when applied by Argo, causing
    # a perpetual plan diff between local and CI runs. Add any required principals to tfvars instead.
    Principal = distinct(concat(
      [aws_iam_role.bedrock_kb[0].arn],
      var.aoss_additional_data_access_principals,
    ))
  }])
}

# =============================================================================
# OPENSEARCH SERVERLESS — Vector collection
# =============================================================================

resource "aws_opensearchserverless_collection" "main" {
  count = var.create_knowledge_base ? 1 : 0

  name        = local.aoss_name
  type        = "VECTORSEARCH"
  description = "Vector store for ${var.knowledge_base_description}"

  tags = merge(local.common_tags, {
    Name = local.aoss_name
  })

  depends_on = [
    aws_opensearchserverless_security_policy.encryption,
    aws_opensearchserverless_security_policy.network,
  ]
}

# =============================================================================
# CLOUDWATCH — Log group for KB ingestion sync logs
# =============================================================================

resource "aws_cloudwatch_log_group" "kb_ingestion" {
  count = var.create_knowledge_base ? 1 : 0

  name              = "/aws/bedrock/knowledge-base/${local.name_prefix}"
  retention_in_days = var.log_retention_days

  tags = merge(local.common_tags, {
    Name = "/aws/bedrock/knowledge-base/${local.name_prefix}"
  })
}

# =============================================================================
# IAM — Bedrock Knowledge Base service role
# =============================================================================

resource "aws_iam_role" "bedrock_kb" {
  count = var.create_knowledge_base ? 1 : 0

  name                 = "${local.name_prefix}-kb-role"
  permissions_boundary = local.automation_role_boundary_arn

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "bedrock.amazonaws.com"
      }
      Action = "sts:AssumeRole"
      Condition = {
        StringEquals = {
          "aws:SourceAccount" = local.account_id
        }
        ArnLike = {
          "aws:SourceArn" = "arn:aws:bedrock:${local.region}:${local.account_id}:knowledge-base/*"
        }
      }
    }]
  })

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-kb-role"
  })
}

# Base permissions: embedding model + AOSS access + CloudWatch Logs (always needed)
resource "aws_iam_role_policy" "bedrock_kb_base" {
  count = var.create_knowledge_base ? 1 : 0

  name = "${local.name_prefix}-kb-base-policy"
  role = aws_iam_role.bedrock_kb[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "BedrockEmbeddingModel"
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel",
          "bedrock:GetFoundationModel"
        ]
        Resource = [local.embedding_model_arn]
      },
      {
        Sid      = "OpenSearchServerlessAccess"
        Effect   = "Allow"
        Action   = ["aoss:APIAccessAll"]
        Resource = [aws_opensearchserverless_collection.main[0].arn]
      },
      {
        # Bedrock KB writes ingestion sync logs to CloudWatch Logs.
        Sid    = "CloudWatchLogs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:${local.region}:${local.account_id}:log-group:/aws/bedrock/knowledge-base/*"
      }
    ]
  })
}

# S3 permissions (for any S3 data sources - managed or external bucket)
resource "aws_iam_role_policy" "bedrock_kb_s3" {
  count = var.create_knowledge_base && local.has_s3_data_sources ? 1 : 0

  name = "${local.name_prefix}-kb-s3-policy"
  role = aws_iam_role.bedrock_kb[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "S3DocumentAccess"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:ListBucket"
        ]
        Resource = concat(
          # Include managed KB documents bucket if it exists
          local.needs_kb_documents_bucket ? [
            aws_s3_bucket.kb_documents[0].arn,
            "${aws_s3_bucket.kb_documents[0].arn}/*"
          ] : [],
          # Add external S3 buckets (e.g., app bucket)
          flatten([
            for bucket_arn in local.external_s3_bucket_arns : [
              bucket_arn,
              "${bucket_arn}/*"
            ]
          ])
        )
        Condition = {
          StringEquals = {
            "aws:ResourceAccount" = local.account_id
          }
        }
      }
    ]
  })
}

# =============================================================================
# INTERMEDIATE S3 STORAGE — Lambda transformation hook staging
# =============================================================================
# Uses existing app bucket with a prefix (e.g., bedrock-kb-intermediate/).
# Bedrock writes POST_CHUNKING output here, Lambda reads/transforms it,
# and writes the result back for Bedrock to re-ingest.
# Bucket and permissions managed by s3-app-bucket and ai-agents-iam stacks.
# =============================================================================

# =============================================================================
# IAM — Bedrock KB permissions for Lambda hook + intermediate S3 access
# =============================================================================
# Granted to the KB service role so Bedrock can (a) invoke the transformation
# Lambda and (b) read/write the hand-off JSON in the intermediate bucket.
# =============================================================================

resource "aws_iam_role_policy" "bedrock_kb_lambda_hook" {
  count = var.create_knowledge_base && local.has_lambda_hooks ? 1 : 0

  name = "${local.name_prefix}-kb-lambda-hook-policy"
  role = aws_iam_role.bedrock_kb[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "InvokeLambdaHook"
        Effect = "Allow"
        Action = ["lambda:InvokeFunction"]
        Resource = [
          local.transformation_lambda_base_arn,
          "${local.transformation_lambda_base_arn}:*",
        ]
      },
      {
        Sid    = "IntermediateStorageAccess"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject",
          "s3:ListBucket",
        ]
        Resource = [
          "arn:aws:s3:::${var.intermediate_storage_bucket_name}",
          "arn:aws:s3:::${var.intermediate_storage_bucket_name}/${trim(var.intermediate_storage_prefix, "/")}/*",
        ]
        Condition = {
          StringEquals = {
            "aws:ResourceAccount" = local.account_id
          }
        }
      },
    ]
  })
}

# =============================================================================
# EMBEDDING MODEL TRACKER — forces KB replacement when embedding_model_id changes
# =============================================================================

resource "terraform_data" "embedding_model_tracker" {
  count = var.create_knowledge_base ? 1 : 0
  input = local.embedding_model_arn
}

# =============================================================================
# BEDROCK KNOWLEDGE BASE
# =============================================================================

resource "aws_bedrockagent_knowledge_base" "main" {
  count = var.create_knowledge_base ? 1 : 0

  name        = local.cosine_name_prefix
  description = "${var.knowledge_base_description} (cosine similarity)"
  role_arn    = aws_iam_role.bedrock_kb[0].arn

  knowledge_base_configuration {
    type = "VECTOR"
    vector_knowledge_base_configuration {
      embedding_model_arn = local.embedding_model_arn
    }
  }

  storage_configuration {
    type = "OPENSEARCH_SERVERLESS"
    opensearch_serverless_configuration {
      collection_arn    = aws_opensearchserverless_collection.main[0].arn
      vector_index_name = local.cosine_vector_index_name
      field_mapping {
        vector_field   = var.vector_field_name
        text_field     = var.text_field_name
        metadata_field = var.metadata_field_name
      }
    }
  }

  tags = merge(local.common_tags, {
    Name      = local.cosine_name_prefix
    SpaceType = "cosinesimil"
  })

  # embedding_model_arn is immutable — AWS deletes/recreates the KB when it changes.
  # create_before_destroy=false avoids a 409 ConflictException (old KB name still exists during destroy).
  lifecycle {
    create_before_destroy = false
    replace_triggered_by  = [terraform_data.embedding_model_tracker_cosine[0]]
  }

  depends_on = [
    opensearch_index.vector_cosine,
    aws_iam_role_policy.bedrock_kb_base,
    aws_iam_role_policy.bedrock_kb_lambda_hook,
    aws_opensearchserverless_access_policy.bedrock_kb,
  ]
}

# =============================================================================
# DATA SOURCES — multiple S3 and/or Web sources per KB
# =============================================================================

resource "aws_bedrockagent_data_source" "main" {
  for_each = var.create_knowledge_base ? { for ds in local.data_sources_list : ds.name => ds } : {}

  knowledge_base_id = aws_bedrockagent_knowledge_base.main[0].id
  name              = each.value.name
  description       = each.value.description != "" ? each.value.description : "${each.value.type} data source"

  data_source_configuration {
    type = each.value.type

    dynamic "s3_configuration" {
      for_each = each.value.type == "S3" ? [1] : []
      content {
        bucket_arn         = each.value.s3_bucket_arn != "" ? each.value.s3_bucket_arn : aws_s3_bucket.kb_documents[0].arn
        inclusion_prefixes = each.value.s3_inclusion_prefix != "" ? [each.value.s3_inclusion_prefix] : []
      }
    }

    dynamic "web_configuration" {
      for_each = each.value.type == "WEB" ? [1] : []
      content {
        source_configuration {
          url_configuration {
            dynamic "seed_urls" {
              for_each = each.value.web_seed_urls
              content {
                url = seed_urls.value
              }
            }
          }
        }
        crawler_configuration {
          crawler_limits {
            rate_limit = each.value.web_rate_limit
          }
          scope             = each.value.web_crawler_scope
          inclusion_filters = length(each.value.web_inclusion_filters) > 0 ? each.value.web_inclusion_filters : null
          exclusion_filters = length(each.value.web_exclusion_filters) > 0 ? each.value.web_exclusion_filters : null
        }
      }
    }
  }

  vector_ingestion_configuration {
    chunking_configuration {
      chunking_strategy = each.value.chunking_strategy

      dynamic "hierarchical_chunking_configuration" {
        for_each = each.value.chunking_strategy == "HIERARCHICAL" ? [1] : []
        content {
          level_configuration {
            max_tokens = each.value.hierarchical_parent_max_tokens
          }
          level_configuration {
            max_tokens = each.value.hierarchical_child_max_tokens
          }
          overlap_tokens = each.value.hierarchical_overlap_tokens
        }
      }

      dynamic "fixed_size_chunking_configuration" {
        for_each = each.value.chunking_strategy == "FIXED_SIZE" ? [1] : []
        content {
          max_tokens         = each.value.fixed_size_max_tokens
          overlap_percentage = each.value.fixed_size_overlap_percentage
        }
      }
    }

    dynamic "custom_transformation_configuration" {
      for_each = each.value.enable_lambda_transformation ? [1] : []
      content {
        intermediate_storage {
          s3_location {
            uri = local.intermediate_storage_uri
          }
        }
        transformation {
          step_to_apply = var.transformation_step
          transformation_function {
            transformation_lambda_configuration {
              lambda_arn = var.transformation_lambda_arn
            }
          }
        }
      }
    }
  }

  # Replace whenever the parent KB is replaced (e.g. embedding model change).
  lifecycle {
    replace_triggered_by = [aws_bedrockagent_knowledge_base.main[0]]
  }

  depends_on = [
    aws_iam_role_policy.bedrock_kb_lambda_hook,
  ]
}

# =============================================================================
# PRIMARY COSINE INDEX + KNOWLEDGE BASE
# =============================================================================
# Primary OpenSearch vector index using cosinesimil space type, plus the
# primary Bedrock Knowledge Base. This is the main production index.
# =============================================================================

# --- Primary cosine vector index --------------------------------------------

resource "opensearch_index" "vector_cosine" {
  count = var.create_knowledge_base ? 1 : 0

  name                           = local.cosine_vector_index_name
  number_of_shards               = "2"
  number_of_replicas             = "0"
  index_knn                      = true
  index_knn_algo_param_ef_search = "512"
  force_destroy                  = var.vector_index_force_destroy

  mappings = jsonencode({
    properties = {
      "${var.vector_field_name}" = {
        type      = "knn_vector"
        dimension = var.vector_dimensions
        method = {
          name       = "hnsw"
          engine     = "faiss"
          space_type = "cosinesimil"
          parameters = {
            m               = 16
            ef_construction = 512
          }
        }
      }
      "${var.text_field_name}" = {
        type = "text"
      }
      "${var.metadata_field_name}" = {
        type = "text"
      }
    }
  })

  lifecycle {
    ignore_changes = [mappings]
  }

  depends_on = [
    aws_opensearchserverless_collection.main,
    aws_opensearchserverless_access_policy.bedrock_kb,
  ]
}

# --- CloudWatch log group for cosine KB ingestion ---------------------------

resource "aws_cloudwatch_log_group" "kb_ingestion_cosine" {
  count = var.create_knowledge_base ? 1 : 0

  name              = "/aws/bedrock/knowledge-base/${local.cosine_name_prefix}"
  retention_in_days = var.log_retention_days

  tags = merge(local.common_tags, {
    Name = "/aws/bedrock/knowledge-base/${local.cosine_name_prefix}"
  })
}

# --- Embedding model tracker for cosine KB ----------------------------------

resource "terraform_data" "embedding_model_tracker_cosine" {
  count = var.create_knowledge_base ? 1 : 0
  input = local.embedding_model_arn
}

# =============================================================================
# BACKUP COSINE INDEX + KNOWLEDGE BASE (Optional Redundancy)
# =============================================================================
# Identical backup of the primary cosine index and KB for UAT/PROD redundancy.
# Controlled by create_cosine_knowledge_base variable (disabled in DEV).
# =============================================================================

# --- Backup cosine vector index ---------------------------------------------

resource "opensearch_index" "vector_cosine_backup" {
  count = local.create_backup_cosine ? 1 : 0

  name                           = local.backup_vector_index_name
  number_of_shards               = "2"
  number_of_replicas             = "0"
  index_knn                      = true
  index_knn_algo_param_ef_search = "512"
  force_destroy                  = var.vector_index_force_destroy

  mappings = jsonencode({
    properties = {
      "${var.vector_field_name}" = {
        type      = "knn_vector"
        dimension = var.vector_dimensions
        method = {
          name       = "hnsw"
          engine     = "faiss"
          space_type = "cosinesimil"
          parameters = {
            m               = 16
            ef_construction = 512
          }
        }
      }
      "${var.text_field_name}" = {
        type = "text"
      }
      "${var.metadata_field_name}" = {
        type = "text"
      }
    }
  })

  lifecycle {
    ignore_changes = [mappings]
  }

  depends_on = [
    aws_opensearchserverless_collection.main,
    aws_opensearchserverless_access_policy.bedrock_kb,
  ]
}

# --- CloudWatch log group for backup KB ingestion ---------------------------

resource "aws_cloudwatch_log_group" "kb_ingestion_backup" {
  count = local.create_backup_cosine ? 1 : 0

  name              = "/aws/bedrock/knowledge-base/${local.backup_name_prefix}"
  retention_in_days = var.log_retention_days

  tags = merge(local.common_tags, {
    Name = "/aws/bedrock/knowledge-base/${local.backup_name_prefix}"
  })
}

# --- Embedding model tracker for backup KB ----------------------------------

resource "terraform_data" "embedding_model_tracker_backup" {
  count = local.create_backup_cosine ? 1 : 0
  input = local.embedding_model_arn
}

# --- Backup Bedrock Knowledge Base ------------------------------------------

resource "aws_bedrockagent_knowledge_base" "backup" {
  count = local.create_backup_cosine ? 1 : 0

  name        = local.backup_name_prefix
  description = "${var.knowledge_base_description} (backup - cosine similarity)"
  role_arn    = aws_iam_role.bedrock_kb[0].arn

  knowledge_base_configuration {
    type = "VECTOR"
    vector_knowledge_base_configuration {
      embedding_model_arn = local.embedding_model_arn
    }
  }

  storage_configuration {
    type = "OPENSEARCH_SERVERLESS"
    opensearch_serverless_configuration {
      collection_arn    = aws_opensearchserverless_collection.main[0].arn
      vector_index_name = opensearch_index.vector_cosine_backup[0].name
      field_mapping {
        vector_field   = var.vector_field_name
        text_field     = var.text_field_name
        metadata_field = var.metadata_field_name
      }
    }
  }

  tags = merge(local.common_tags, {
    Name        = local.backup_name_prefix
    Environment = var.environment
    SpaceType   = "cosinesimil"
    Role        = "backup"
  })

  depends_on = [
    opensearch_index.vector_cosine_backup,
    aws_iam_role_policy.bedrock_kb_base,
    aws_opensearchserverless_access_policy.bedrock_kb,
    terraform_data.embedding_model_tracker_backup,
  ]

  lifecycle {
    replace_triggered_by = [terraform_data.embedding_model_tracker_backup[0]]
  }
}

# --- Backup KB data sources -------------------------------------------------

resource "aws_bedrockagent_data_source" "backup" {
  for_each = local.create_backup_cosine ? { for ds in local.data_sources_list : ds.name => ds } : {}

  knowledge_base_id = aws_bedrockagent_knowledge_base.backup[0].id
  name              = each.value.name
  description       = each.value.description != "" ? each.value.description : "${each.value.type} data source"

  data_source_configuration {
    type = each.value.type

    dynamic "s3_configuration" {
      for_each = each.value.type == "S3" ? [1] : []
      content {
        bucket_arn         = each.value.s3_bucket_arn != "" ? each.value.s3_bucket_arn : aws_s3_bucket.kb_documents[0].arn
        inclusion_prefixes = each.value.s3_inclusion_prefix != "" ? [each.value.s3_inclusion_prefix] : []
      }
    }

    dynamic "web_configuration" {
      for_each = each.value.type == "WEB" ? [1] : []
      content {
        source_configuration {
          url_configuration {
            dynamic "seed_urls" {
              for_each = each.value.web_seed_urls
              content {
                url = seed_urls.value
              }
            }
          }
        }
        crawler_configuration {
          crawler_limits {
            rate_limit = each.value.web_rate_limit
          }
          scope             = each.value.web_crawler_scope
          inclusion_filters = length(each.value.web_inclusion_filters) > 0 ? each.value.web_inclusion_filters : null
          exclusion_filters = length(each.value.web_exclusion_filters) > 0 ? each.value.web_exclusion_filters : null
        }
      }
    }
  }

  vector_ingestion_configuration {
    chunking_configuration {
      chunking_strategy = each.value.chunking_strategy

      dynamic "hierarchical_chunking_configuration" {
        for_each = each.value.chunking_strategy == "HIERARCHICAL" ? [1] : []
        content {
          level_configuration {
            max_tokens = each.value.hierarchical_parent_max_tokens
          }
          level_configuration {
            max_tokens = each.value.hierarchical_child_max_tokens
          }
          overlap_tokens = each.value.hierarchical_overlap_tokens
        }
      }

      dynamic "fixed_size_chunking_configuration" {
        for_each = each.value.chunking_strategy == "FIXED_SIZE" ? [1] : []
        content {
          max_tokens         = each.value.fixed_size_max_tokens
          overlap_percentage = each.value.fixed_size_overlap_percentage
        }
      }
    }

    dynamic "custom_transformation_configuration" {
      for_each = each.value.enable_lambda_transformation ? [1] : []
      content {
        intermediate_storage {
          s3_location {
            uri = local.intermediate_storage_uri
          }
        }
        transformation {
          step_to_apply = var.transformation_step
          transformation_function {
            transformation_lambda_configuration {
              lambda_arn = var.transformation_lambda_arn
            }
          }
        }
      }
    }
  }

  lifecycle {
    replace_triggered_by = [aws_bedrockagent_knowledge_base.backup[0]]
  }

  depends_on = [
    aws_iam_role_policy.bedrock_kb_lambda_hook,
  ]
}

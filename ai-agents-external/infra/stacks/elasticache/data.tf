# =============================================================================
# ELASTICACHE STACK - DATA SOURCES
# =============================================================================
# Look up shared platform resources by well-known tags/names rather than
# coupling to litellm-infra-external remote state.
#
# Same naming conventions as langgraph-database stack:
#   VPC:         genai-external-<env>
#   Subnets:     genai-external-<env>-internal-*   (primary CIDRs, not pod subnets)
#   EKS node SG: litellm-external-eks-nodes-sg-<env>
#   KMS alias:   alias/litellm-external-<env>
# =============================================================================

locals {
  vpc_name = coalesce(var.vpc_name, "genai-external-${var.environment}")
}

data "aws_vpc" "platform" {
  filter {
    name   = "tag:Name"
    values = [local.vpc_name]
  }
}

# Private (internal) subnets for the ElastiCache subnet group.
# Use only primary VPC CIDR subnets (-1, -2, -3), not CNI pod subnets (100.64.x/18).
data "aws_subnets" "internal" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.platform.id]
  }
  filter {
    name = "tag:Name"
    values = [
      "${local.vpc_name}-internal-1",
      "${local.vpc_name}-internal-2",
      "${local.vpc_name}-internal-3",
    ]
  }
}

data "aws_security_group" "eks_nodes" {
  filter {
    name   = "tag:Name"
    values = ["litellm-external-eks-nodes-sg-${var.environment}"]
  }
  vpc_id = data.aws_vpc.platform.id
}

data "aws_kms_alias" "platform" {
  name = "alias/litellm-external-${var.environment}"
}

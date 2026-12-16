# =============================================================================
# LANGRAPH DATABASE STACK - DATA SOURCES
# =============================================================================
# Look up shared platform resources by well-known tags/names rather than
# coupling to litellm-infra-external remote state.
#
# Naming conventions in this account:
#   VPC:        genai-external-<env>              (provisioner-managed)
#   Subnets:    genai-external-<env>-internal-*   (private subnets)
#   EKS cluster: litellm-external-eks-cluster-<env>
#   EKS node SG: litellm-external-eks-nodes-sg-<env>
#   KMS alias:   alias/litellm-external-<env>
#
# If the VPC Name tag does not follow the default convention, set
# var.vpc_name to the exact tag value (e.g. in terraform.tfvars).
# =============================================================================

locals {
  vpc_name = coalesce(var.vpc_name, "genai-external-${var.environment}")
}

# VPC (named by the manage-vpc provisioner, not project_name)
# Dev and UAT share the same VPC (genai-external-dev) in the same AWS account.
data "aws_vpc" "platform" {
  filter {
    name   = "tag:Name"
    values = [local.vpc_name]
  }
}

# Private (internal) subnets — used for the DB subnet group.
# Explicitly match only the primary VPC CIDR subnets (-1, -2, -3).
# The VPC also has secondary CNI subnets (-4, -5, -6) in 100.64.0.0/16 used
# for pod IP allocation via VPC CNI custom networking; those must NOT be used
# for RDS because Aurora ENIs placed there would be assigned 100.64.x.x IPs,
# which are reserved for pod use and are not appropriate for database resources.
data "aws_subnets" "database" {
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

# EKS node security group (tagged by litellm-infra-external)
data "aws_security_group" "eks_nodes" {
  filter {
    name   = "tag:Name"
    values = ["litellm-external-eks-nodes-sg-${var.environment}"]
  }
  vpc_id = data.aws_vpc.platform.id
}

# Platform KMS key (created by litellm-infra-external core stack)
data "aws_kms_alias" "platform" {
  name = "alias/litellm-external-${var.environment}"
}

# EKS cluster (managed by litellm-infra-external, follows litellm-external-eks-cluster-<env> convention)
data "aws_eks_cluster" "platform" {
  name = "litellm-external-eks-cluster-${var.environment}"
}


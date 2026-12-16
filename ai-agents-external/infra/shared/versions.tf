# =============================================================================
# SHARED MODULE - TERRAFORM & PROVIDER VERSION CONSTRAINTS
# =============================================================================

terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 6.34"
    }
    random = {
      source  = "hashicorp/random"
      version = ">= 3.0"
    }
    helm = {
      source  = "hashicorp/helm"
      version = ">= 3.1"
    }
    opensearch = {
      source  = "opensearch-project/opensearch"
      version = ">= 2.3"
    }
  }
}

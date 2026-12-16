provider "aws" {
  region  = var.aws_region
  profile = "okta-bt-bt-genai-infra-prod"
}

variable "aws_region" {
  default = "us-west-2"
}

variable "aws_profile" {
  default = "okta-bt-bt-genai-infra-prod"
}






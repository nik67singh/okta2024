data "aws_kms_alias" "platform" {
  name = "alias/litellm-external-${var.environment}"
}

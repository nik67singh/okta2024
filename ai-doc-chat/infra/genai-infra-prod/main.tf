terraform {
  backend "s3" {
    bucket = "tf-sfbedrockchathelper-prod"
    key    = "tf-SfBedrockChatHelper/state"
    region = "us-west-2"
    profile = "okta-bt-bt-genai-infra-prod"
  }
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

locals {
  env = "prod"
}

variable "tags" {
  type = map(string)
  default = {
    Environment = "prod"
    Project = "ai-doc-chat"
  }
}

module "secrets_manager" {
  source = "../modules/secrets_manager"
  secret_name_open_api_key = "tf-open-ai-api_key-secrets-${local.env}"
  secret_name_confluence_key = "tf-Kendra-confluence-key-${local.env}"
  tags = var.tags
}

module "dynamodb" {
  source = "../modules/dynamodb"
  feedback_table_name = "tf-feedback_chat_data"
  prompt_table_name = "tf-Gen-AI-Chat-Prompts"
}

module "lambda" {
  source = "../modules/lambda_function"
  function_name = "tf-sf-bedrock-chat-helper-${local.env}"
  description = "Lambda"
  create_empty_function = true
  environment_variables = {
  }
  environment = "-prod"


  timeout = 90
  memory_size = 128
  tags = var.tags
  feedback_function_name = "tf-feedback-${local.env}"
  prompt_function_name = "tf-prompt-llm-${local.env}"
  subnet_ids = ["subnet-0b0bfe8257bcbb762", "subnet-0f7fdd58c9f57fc6b"]
  security_group_ids = ["sg-0adcf119f2d8715c7"]
  auth_function_name = "tf-sf-auth-controller"

}

module "apigateway" {
  source = "../modules/apigateway"
  lambda_arn = module.lambda.lambda_arn
  chat_function_invoke_arn = module.lambda.chat_function_invoke_arn
  lambda_iam_role = module.lambda.lambda_iam_role_arn
  feedback_function_invoke_arn = module.lambda.feedback_function_invoke_arn
  feedback_lambda_arn = module.lambda.feedback_lambda_arn
  prompt_function_invoke_arn = module.lambda.prompt_function_invoke_arn
  prompt_lambda_arn = module.lambda.prompt_lambda_arn
  auth_function_invoke_arn=module.lambda.auth_function_invoke_arn
  api_gateway_name = "tf-sf-chat-ai-${local.env}"
  tags = var.tags
}

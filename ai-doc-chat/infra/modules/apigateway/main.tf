data "aws_caller_identity" "current" {}

data "aws_region" "current" {}

resource "aws_apigatewayv2_api" "sf-chat-ai-http" {
  name        = var.api_gateway_name
  description = "gateway for lambda"
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_stage" "default_stage" {
  api_id = aws_apigatewayv2_api.sf-chat-ai-http.id
  name = "$default"
  auto_deploy = true
}

resource "aws_apigatewayv2_stage" "prod_stage" {
  api_id = aws_apigatewayv2_api.sf-chat-ai-http.id
  name = "prod"
  auto_deploy = true
}

resource "aws_apigatewayv2_authorizer" "sf-chat-ai-lambda-authorizer" {
  name       = "tf-auth0-lambda-authorizer"
  api_id     = aws_apigatewayv2_api.sf-chat-ai-http.id
  authorizer_type = "REQUEST"
  identity_sources = ["$request.header.Authorization"]

  authorizer_uri = var.auth_function_invoke_arn

  authorizer_payload_format_version = "2.0"
  authorizer_result_ttl_in_seconds   = 60
  enable_simple_responses = true
}

# Doc chat

resource "aws_apigatewayv2_integration" "sf-chat-ai-integration" {
  api_id = aws_apigatewayv2_api.sf-chat-ai-http.id
  integration_type = "AWS_PROXY"
  integration_method = "POST"
  integration_uri = var.chat_function_invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "sf-chat-ai-route" {
  api_id = aws_apigatewayv2_api.sf-chat-ai-http.id
  authorizer_id = aws_apigatewayv2_authorizer.sf-chat-ai-lambda-authorizer.id
  authorization_type = "CUSTOM"
  route_key = "POST /sf-bedrock-chat-helper"
  target = "integrations/${aws_apigatewayv2_integration.sf-chat-ai-integration.id}"
}

resource "aws_lambda_permission" "api_gateway_invoke_lambda" {
  statement_id = "AllowAPIGatewayInvoke"
  action = "lambda:InvokeFunction"
  function_name = var.lambda_arn
  principal = "apigateway.amazonaws.com"
  source_account = data.aws_caller_identity.current.account_id
  source_arn = "${aws_apigatewayv2_api.sf-chat-ai-http.execution_arn}/*/*/sf-bedrock-chat-helper"
}

# feedback Gateway

resource "aws_apigatewayv2_integration" "sf-feedback-ai-integration" {
  api_id = aws_apigatewayv2_api.sf-chat-ai-http.id
  integration_type = "AWS_PROXY"
  integration_method = "POST"
  integration_uri = var.feedback_function_invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "sf-feedback-ai-route" {
  api_id = aws_apigatewayv2_api.sf-chat-ai-http.id
  authorizer_id = aws_apigatewayv2_authorizer.sf-chat-ai-lambda-authorizer.id
  authorization_type = "CUSTOM"
  route_key = "POST /sf-feedback"
  target = "integrations/${aws_apigatewayv2_integration.sf-feedback-ai-integration.id}"
}

resource "aws_lambda_permission" "feedback_invoke_lambda" {
  statement_id = "AllowAPIGatewayInvoke"
  action = "lambda:InvokeFunction"
  function_name = var.feedback_lambda_arn
  principal = "apigateway.amazonaws.com"
  source_account = data.aws_caller_identity.current.account_id
  source_arn = "${aws_apigatewayv2_api.sf-chat-ai-http.execution_arn}/*/*/sf-feedback"
}

# Prompt LLM

resource "aws_apigatewayv2_integration" "sf-prompt-ai-integration" {
  api_id = aws_apigatewayv2_api.sf-chat-ai-http.id
  integration_type = "AWS_PROXY"
  integration_method = "POST"
  integration_uri = var.prompt_function_invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "sf-prompt-ai-route" {
  api_id = aws_apigatewayv2_api.sf-chat-ai-http.id
  authorizer_id = aws_apigatewayv2_authorizer.sf-chat-ai-lambda-authorizer.id
  authorization_type = "CUSTOM"
  route_key = "POST /prompt"
  target = "integrations/${aws_apigatewayv2_integration.sf-prompt-ai-integration.id}"
}

resource "aws_lambda_permission" "prompt_invoke_lambda" {
  statement_id = "AllowAPIGatewayInvoke"
  action = "lambda:InvokeFunction"
  function_name = var.prompt_lambda_arn
  principal = "apigateway.amazonaws.com"
  source_account = data.aws_caller_identity.current.account_id
  source_arn = "${aws_apigatewayv2_api.sf-chat-ai-http.execution_arn}/*/*/prompt"
}

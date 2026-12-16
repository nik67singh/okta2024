# =============================================================================
# API GATEWAY REST API + VPC LINK
# Routes /api/* (and other configured path patterns) from CloudFront through a
# REST API VPC Link to the internal NLB, which targets ai-agents backend pods.
#
# Architecture:
#   CloudFront (/api/* behavior) → custom HTTPS origin (API GW invoke URL)
#   → REST API VPC Link → NLB:443 (TLS, ACM cert) → ai-agents backend pods
#
# Two-phase deploy:
#   Phase 1: k8s NLB LoadBalancer Service created; NLB provisioned by AWS LBC.
#   Phase 2: nlb_arn != "" → VPC Link + REST API created; CloudFront wired.
# =============================================================================

# REST API VPC Link (targets NLB ARN — no customer ENIs, no security group needed)
resource "aws_api_gateway_vpc_link" "api" {
  count = var.nlb_arn != "" ? 1 : 0

  name        = "${var.project_name}-api-vpc-link-${var.environment}"
  target_arns = [var.nlb_arn]
  tags        = var.common_tags
}

# REST API (REGIONAL endpoint)
resource "aws_api_gateway_rest_api" "api" {
  count = var.nlb_arn != "" ? 1 : 0

  name        = "${var.project_name}-api-${var.environment}"
  description = "API Gateway REST API for ai-agents (internal NLB via REST API VPC Link)"

  endpoint_configuration {
    types = ["REGIONAL"]
  }

  tags = var.common_tags
}

# /{proxy+} greedy resource — catches all paths forwarded by CloudFront
resource "aws_api_gateway_resource" "proxy" {
  count = var.nlb_arn != "" ? 1 : 0

  rest_api_id = aws_api_gateway_rest_api.api[0].id
  parent_id   = aws_api_gateway_rest_api.api[0].root_resource_id
  path_part   = "{proxy+}"
}

# Require X-Origin-Verify header to be present at the API GW layer.
# The REGIONAL WAF (priority 0) validates the value; this validator ensures
# the header exists before the request reaches the integration at all.
# authorization = "NONE" is intentional: CloudFront cannot sign requests to
# custom origins with AWS IAM — the WAF X-Origin-Verify check is the auth layer.
resource "aws_api_gateway_request_validator" "origin_header" {
  count = var.nlb_arn != "" ? 1 : 0

  name                        = "require-origin-verify-header"
  rest_api_id                 = aws_api_gateway_rest_api.api[0].id
  validate_request_parameters = true
  validate_request_body       = false
}

# ANY /{proxy+} — forwards all HTTP methods to the NLB
resource "aws_api_gateway_method" "proxy_any" {
  count = var.nlb_arn != "" ? 1 : 0

  rest_api_id          = aws_api_gateway_rest_api.api[0].id
  resource_id          = aws_api_gateway_resource.proxy[0].id
  http_method          = "ANY"
  authorization        = "NONE"
  request_validator_id = aws_api_gateway_request_validator.origin_header[0].id

  request_parameters = {
    "method.request.path.proxy"             = true
    "method.request.header.X-Origin-Verify" = true
  }
}

# HTTP_PROXY integration → NLB via VPC Link (HTTPS — encryption in transit)
# The integration_uri hostname sets TLS SNI; DNS resolution is bypassed (VPC Link routes by NLB ARN).
resource "aws_api_gateway_integration" "proxy" {
  count = var.nlb_arn != "" ? 1 : 0

  rest_api_id = aws_api_gateway_rest_api.api[0].id
  resource_id = aws_api_gateway_resource.proxy[0].id
  http_method = aws_api_gateway_method.proxy_any[0].http_method

  type                    = "HTTP_PROXY"
  integration_http_method = "ANY"
  uri                     = "https://${local.nlb_integration_host}/{proxy}"
  connection_type         = "VPC_LINK"
  connection_id           = aws_api_gateway_vpc_link.api[0].id

  timeout_milliseconds = 29000

  request_parameters = {
    "integration.request.path.proxy" = "method.request.path.proxy"
  }

  lifecycle {
    precondition {
      condition     = var.nlb_arn == "" || var.nlb_dns_name != "" || var.nlb_backend_domain != ""
      error_message = "nlb_dns_name or nlb_backend_domain must be set when nlb_arn is provided"
    }
  }
}

# Deployment — triggered when resource/method/integration attributes change
resource "aws_api_gateway_deployment" "api" {
  count = var.nlb_arn != "" ? 1 : 0

  rest_api_id = aws_api_gateway_rest_api.api[0].id

  triggers = {
    redeployment = sha1(jsonencode([
      aws_api_gateway_resource.proxy[0].path_part,
      aws_api_gateway_method.proxy_any[0].http_method,
      aws_api_gateway_integration.proxy[0].uri,
      aws_api_gateway_integration.proxy[0].type,
      aws_api_gateway_integration.proxy[0].connection_type,
    ]))
  }

  lifecycle {
    create_before_destroy = true
  }

  depends_on = [
    aws_api_gateway_method.proxy_any,
    aws_api_gateway_integration.proxy,
    aws_api_gateway_account.this, # empty list when manage_api_gateway_account = false; that's fine
  ]
}

# Stage — named after environment (dev/uat/prod)
resource "aws_api_gateway_stage" "api" {
  count = var.nlb_arn != "" ? 1 : 0

  rest_api_id   = aws_api_gateway_rest_api.api[0].id
  deployment_id = aws_api_gateway_deployment.api[0].id
  stage_name    = var.environment

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_gw[0].arn
    format = jsonencode({
      requestId         = "$context.requestId"
      ip                = "$context.identity.sourceIp"
      caller            = "$context.identity.caller"
      user              = "$context.identity.user"
      requestTime       = "$context.requestTime"
      httpMethod        = "$context.httpMethod"
      resourcePath      = "$context.resourcePath"
      status            = "$context.status"
      protocol          = "$context.protocol"
      responseLength    = "$context.responseLength"
      integrationStatus = "$context.integration.status"
      integrationError  = "$context.integration.error"
    })
  }

  tags = var.common_tags
}

resource "aws_cloudwatch_log_group" "api_gw" {
  count = var.nlb_arn != "" ? 1 : 0

  name              = "/aws/apigateway/${var.project_name}-api-${var.environment}"
  retention_in_days = 30

  tags = var.common_tags
}

resource "aws_lambda_function" "feedback_lambda" {
  filename      = "${path.module}/feedback_lambda.zip"
  function_name = var.feedback_function_name
  role          = "${aws_iam_role.lambda.arn}"
  handler       = "app.lambda_handler"
  runtime       = "python3.12"
  timeout       = "${var.timeout}"
  memory_size   = "${var.memory_size}"
  reserved_concurrent_executions = "${var.reserved_concurrent_executions}"

  ephemeral_storage {
    size = 512
  }
  environment {
    variables = {
      dynamoDb_feedback_name = "tf-feedback_chat_data${var.environment}"
      dynamoDb_name = "tf-Gen-AI-Chat-Prompts${var.environment}"
    }
  }

  vpc_config {
    subnet_ids         = var.subnet_ids
    security_group_ids = var.security_group_ids
  }

    lifecycle {
    ignore_changes = [
      filename,
      environment
    ]
  }

  source_code_hash = filebase64sha256("${path.module}/feedback_lambda.zip")
}

resource "aws_cloudwatch_log_group" "feedback-log-group" {
  name = "/aws/lambda/${aws_lambda_function.feedback_lambda.function_name}"

  retention_in_days = 30
}

resource "aws_s3_bucket" "lambda_layers" {
  bucket = "doc-chat-lambda-layer${var.environment}"  # Ensure this bucket exists
}

resource "aws_s3_object" "lambda_layer_zip" {
  bucket = aws_s3_bucket.lambda_layers.bucket
  key    = "lambda_layer.zip"
  source = "${path.module}/lambda_layer.zip"
  metadata = {
    "last_modified" = timestamp()
  }
}

resource "aws_lambda_layer_version" "lambda_layer" {
  layer_name          = "tf_docchat_layer${var.environment}"
  compatible_runtimes = ["python3.12"]
  s3_bucket          = aws_s3_bucket.lambda_layers.bucket
  s3_key             = aws_s3_object.lambda_layer_zip.key  # Correct usage
  description        = "Lambda layer having langchain as packages"

  source_code_hash = filebase64sha256("${path.module}/lambda_layer.zip")
}

resource "aws_lambda_function" "prompt_lambda" {
  filename      = "${path.module}/prompt_lambda.zip"
  function_name = var.prompt_function_name
  role          = "${aws_iam_role.lambda.arn}"
  handler       = "app.lambda_handler"
  runtime       = "python3.12"
  timeout       = "${var.timeout}"
  memory_size   = "${var.memory_size}"
  reserved_concurrent_executions = "${var.reserved_concurrent_executions}"
  source_code_hash = filebase64sha256("${path.module}/prompt_lambda.zip")

  ephemeral_storage {
    size = 512
  }
  environment {
    variables = {
      dynamoDb_name = "tf-Gen-AI-Chat-Prompts${var.environment}"
      SECRET_NAME = "OpenAI_APIKey"
    }
  }

    lifecycle {
    ignore_changes = [
      filename,
      environment
    ]
  }

  vpc_config {
    subnet_ids         = var.subnet_ids
    security_group_ids = var.security_group_ids
  }

  layers = [aws_lambda_layer_version.lambda_layer.arn, "arn:aws:lambda:us-west-2:345057560386:layer:AWS-Parameters-and-Secrets-Lambda-Extension:12"]
}

resource "aws_cloudwatch_log_group" "prompt-log-group" {
  name = "/aws/lambda/${aws_lambda_function.prompt_lambda.function_name}"

  retention_in_days = 30
}

resource "aws_lambda_function" "chat-helper" {
  filename      = "${path.module}/docchat_lambda.zip"
  function_name                  = "${var.function_name}"
  description                    = "${var.description}"
  role                           = "${aws_iam_role.lambda.arn}"
  timeout                        = "${var.timeout}"
  memory_size                    = "${var.memory_size}"
  handler       = "app.lambda_handler"
  runtime       = "python3.12"
  reserved_concurrent_executions = "${var.reserved_concurrent_executions}"
  tags = "${var.tags}"

  ephemeral_storage {
    size = 512
  }
  lifecycle {
    ignore_changes = [
      filename,
      environment
    ]
  }

  vpc_config {
    subnet_ids         = var.subnet_ids
    security_group_ids = var.security_group_ids
  }

  source_code_hash = filebase64sha256("${path.module}/docchat_lambda.zip")

  layers = [aws_lambda_layer_version.lambda_layer.arn,"arn:aws:lambda:us-west-2:345057560386:layer:AWS-Parameters-and-Secrets-Lambda-Extension:12"]
}

resource "aws_cloudwatch_log_group" "chat-helper-log-group" {
  name = "/aws/lambda/${aws_lambda_function.chat-helper.function_name}"
  retention_in_days = 30
}

resource "aws_lambda_function" "auth_lambda" {
  filename      = "${path.module}/auth_lambda.zip"
  function_name = var.auth_function_name
  role          = "${aws_iam_role.lambda.arn}"
  handler       = "index.handler"
  runtime       = "nodejs20.x"
  timeout       = "${var.timeout}"
  memory_size   = "${var.memory_size}"
  reserved_concurrent_executions = "${var.reserved_concurrent_executions}"
  source_code_hash = filebase64sha256("${path.module}/auth_lambda.zip")

  ephemeral_storage {
    size = 512
  }
  environment {
    variables = {
      AUDIENCE = "<URL>"
      IP_RANGE = "[ \"3.146.43.224/28\", \"13.56.32.176/28\", \"13.58.135.64/28\", \"13.108.0.0/14\", \"34.211.108.32/28\", \"34.226.36.48/28\", \"35.182.14.32/28\", \"66.231.80.0/20\", \"68.232.192.0/20\", \"96.43.144.0/20\", \"128.17.0.0/16\", \"128.245.0.0/16\", \"136.146.0.0/15\", \"198.245.80.0/20\", \"199.122.120.0/21\", \"204.14.232.0/21\", \"3.225.151.145\", \"3.225.240.254/32\", \"18.204.28.162/32\", \"18.211.105.61\", \"34.197.58.108\", \"34.204.111.166/32\", \"52.3.16.30\", \"52.22.251.194\", \"52.70.135.185\" ]"
      JWKS_URI = "https://bt-integration-services.us.auth0.com/.well-known/jwks.json"
      TOKEN_ISSUER = "https://bt-integration-services.us.auth0.com/"
    }
  }

  vpc_config {
    subnet_ids         = var.subnet_ids
    security_group_ids = var.security_group_ids
  }

  lifecycle {
    ignore_changes = [
      filename,
      environment
    ]
  }

}

resource "aws_cloudwatch_log_group" "auth-log-group" {
  name = "/aws/lambda/${aws_lambda_function.auth_lambda.function_name}"

  retention_in_days = 30
}
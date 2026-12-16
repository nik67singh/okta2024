data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

// Lambda role for function
resource "aws_iam_role" "lambda" {
  name = "${var.function_name}-lambda-role"

  assume_role_policy = <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "",
      "Effect": "Allow",
      "Principal": {
        "Service": [
          "lambda.amazonaws.com"
        ]
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
EOF
}

resource "aws_iam_role_policy" "lambda_policy" {
  count = "${length(var.policies) == 0 ? 0 : 1}"
  name  = "${var.function_name}-lambda-policy"
  role  = "${aws_iam_role.lambda.id}"

  policy = <<EOF
{
  "Version": "2012-10-17",
  "Statement": ${jsonencode(var.policies)}
}
EOF
}

resource "aws_iam_role_policy_attachment" "lambda_role_policy_attachment" {
  role       = "${aws_iam_role.lambda.name}"
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

//secret Manager policy
resource "aws_iam_policy" "lambda_secretsManager_policy" {
  name = "${var.function_name}-lambda-secretsManager-policy"
  policy = <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
      {
          "Effect": "Allow",
          "Action": [
              "secretsmanager:GetSecretValue",
              "ec2:CreateNetworkInterface",
              "ec2:DescribeNetworkInterfaces",
              "ec2:DeleteNetworkInterface",
              "ec2:AttachNetworkInterface",
              "ec2:DetachNetworkInterface"
          ],
          "Resource": "*"
      }
  ]
}
EOF
}

resource "aws_iam_role_policy_attachment" "secrestsManager_role_policy_attachment" {
  role       = "${aws_iam_role.lambda.name}"
  policy_arn = "${aws_iam_policy.lambda_secretsManager_policy.arn}"
}

// Amazon Bedrock Full Access
resource "aws_iam_role_policy_attachment" "lambda_bedrock_policy_attachment" {
  role       = "${aws_iam_role.lambda.name}"
  policy_arn = "arn:aws:iam::aws:policy/AmazonBedrockFullAccess"
}

// Amazon Kendra Full Access
resource "aws_iam_role_policy_attachment" "lambda_kendra_policy_attachment" {
  role       = "${aws_iam_role.lambda.name}"
  policy_arn = "arn:aws:iam::aws:policy/AmazonKendraFullAccess"
}






output "lambda_arn" {
  value = "${aws_lambda_function.chat-helper.arn}"
}

output "chat_function_invoke_arn" {
  value = "${aws_lambda_function.chat-helper.invoke_arn}"
}

output "feedback_lambda_arn" {
  value = "${aws_lambda_function.feedback_lambda.arn}"
}

output "feedback_function_invoke_arn" {
  value = "${aws_lambda_function.feedback_lambda.invoke_arn}"
}

output "auth_lambda_arn" {
  value = "${aws_lambda_function.auth_lambda.arn}"
}

output "auth_function_invoke_arn" {
  value = "${aws_lambda_function.auth_lambda.invoke_arn}"
}

output "prompt_lambda_arn" {
  value = "${aws_lambda_function.prompt_lambda.arn}"
}

output "prompt_function_invoke_arn" {
  value = "${aws_lambda_function.prompt_lambda.invoke_arn}"
}

output "invo_arn" {
  value = "${aws_lambda_function.chat-helper.invoke_arn}"
}

output "lambda_iam_role_arn" {
  value = "${aws_iam_role.lambda.name}"
}

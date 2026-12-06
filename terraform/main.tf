provider "aws" {
  region = var.aws_region
}

data "aws_caller_identity" "current" {}

#  SNS Topic for Alerts
resource "aws_sns_topic" "alerts" {
  name = "CloudPhoenix-Alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

#  IAM Role for Lambda
resource "aws_iam_role" "lambda_exec" {
  name = "cloudphoenix_lambda_exec_role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
    }]
  })
}

resource "aws_iam_role_policy" "lambda_permissions" {
  name = "cloudphoenix_lambda_permissions"
  role = aws_iam_role.lambda_exec.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action   = ["ec2:DescribeInstances"]
        Effect   = "Allow"
        Resource = "*"
      },
      {
        Action   = ["ec2:StartInstances"]
        Effect   = "Allow"
        Resource = "arn:aws:ec2:${var.aws_region}:${data.aws_caller_identity.current.account_id}:instance/*"
      },
      {
        Action = [
          "sns:Publish"
        ]
        Effect   = "Allow"
        Resource = aws_sns_topic.alerts.arn
      },
      {
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Effect   = "Allow"
        Resource = "arn:aws:logs:${var.aws_region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.lambda_function_name}:*"
      }
    ]
  })
}

#  Lambda Function
resource "aws_lambda_function" "monitor" {
  filename         = "${path.module}/lambda/function.zip"
  function_name    = var.lambda_function_name
  role             = aws_iam_role.lambda_exec.arn
  handler          = "monitor.engine.lambda_handler"
  source_code_hash = filebase64sha256("${path.module}/lambda/function.zip")
  runtime          = "python3.11"
  timeout          = 15

  environment {
    variables = {
      CLOUDPHOENIX_AWS_REGION    = var.aws_region
      CLOUDPHOENIX_SNS_TOPIC_ARN = aws_sns_topic.alerts.arn
    }
  }
}

#  EventBridge Rule to Trigger Lambda on EC2 State Change (stopped)
resource "aws_cloudwatch_event_rule" "ec2_stopped" {
  name        = "cloudphoenix-ec2-stopped"
  description = "Trigger Lambda when an EC2 instance stops"

  event_pattern = jsonencode({
    source        = ["aws.ec2"]
    "detail-type" = ["EC2 Instance State-change Notification"]
    detail = {
      state = ["stopped"]
    }
  })
}

resource "aws_cloudwatch_event_target" "lambda_target" {
  rule      = aws_cloudwatch_event_rule.ec2_stopped.name
  target_id = "TriggerLambda"
  arn       = aws_lambda_function.monitor.arn
}

resource "aws_lambda_permission" "allow_eventbridge" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.monitor.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.ec2_stopped.arn
}

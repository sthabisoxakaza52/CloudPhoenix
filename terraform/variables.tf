variable "aws_region" {
  description = "The AWS region to deploy the infrastructure in."
  type        = string
  default     = "us-east-1"
}

variable "alert_email" {
  description = "The email address to send SNS alerts to."
  type        = string
}

variable "lambda_function_name" {
  description = "The name of the Lambda function."
  type        = string
  default     = "CloudPhoenix-Monitor"
}

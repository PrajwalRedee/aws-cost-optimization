# CloudWise Terraform Variables

variable "aws_region" {
  description = "AWS region for resources"
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  description = "Project name for resource naming"
  type        = string
  default     = "cloudwise"
}

variable "environment" {
  description = "Environment name (dev, test, prod)"
  type        = string
  default     = "test"
}

variable "owner_email" {
  description = "Email of the resource owner"
  type        = string
  default     = "prajwalpraju0077@gmail.com"
}

variable "alert_email" {
  description = "Email address for SNS alerts"
  type        = string
  default     = ""
}

variable "create_test_resources" {
  description = "Whether to create test resources for cost analysis"
  type        = bool
  default     = true
}

variable "enable_lambda" {
  description = "Whether to deploy Lambda function for auto-optimization"
  type        = bool
  default     = false
}

variable "lambda_schedule" {
  description = "CloudWatch Events schedule for Lambda (cron expression)"
  type        = string
  default     = "cron(0 9 * * ? *)"  # Daily at 9 AM UTC
}
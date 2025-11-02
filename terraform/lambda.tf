# Lambda Function for Automated Cost Optimization
# Enable with: terraform apply -var="enable_lambda=true"

# IAM Role for Lambda
resource "aws_iam_role" "cloudwise_lambda" {
  count = var.enable_lambda ? 1 : 0
  
  name = "${var.project_name}-lambda-role"
  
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
  
  tags = {
    Name = "${var.project_name}-lambda-role"
  }
}

# IAM Policy for Lambda
resource "aws_iam_role_policy" "cloudwise_lambda" {
  count = var.enable_lambda ? 1 : 0
  
  name = "${var.project_name}-lambda-policy"
  role = aws_iam_role.cloudwise_lambda[0].id
  
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "ec2:DescribeInstances",
          "ec2:DescribeVolumes",
          "ec2:DescribeSnapshots",
          "ec2:DescribeAddresses",
          "ec2:StopInstances",
          "ec2:DeleteVolume",
          "ec2:DeleteSnapshot",
          "ec2:CreateSnapshot",
          "ec2:CreateImage",
          "ec2:CreateTags"
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "cloudwatch:GetMetricStatistics",
          "cloudwatch:PutMetricData"
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "ce:GetCostAndUsage",
          "ce:GetCostForecast"
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "rds:DescribeDBInstances"
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "s3:ListBucket",
          "s3:GetBucketAcl",
          "s3:GetBucketPublicAccessBlock",
          "s3:PutObject"
        ]
        Resource = [
          "arn:aws:s3:::*",
          "${aws_s3_bucket.reports.arn}",
          "${aws_s3_bucket.reports.arn}/*"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "sns:Publish"
        ]
        Resource = aws_sns_topic.cloudwise_alerts.arn
      },
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:*:*:*"
      }
    ]
  })
}

# Lambda Function
resource "aws_lambda_function" "cloudwise_optimizer" {
  count = var.enable_lambda ? 1 : 0
  
  filename      = data.archive_file.lambda_zip[0].output_path
  function_name = "${var.project_name}-optimizer"
  role          = aws_iam_role.cloudwise_lambda[0].arn
  handler       = "auto_optimizer.lambda_handler"
  runtime       = "python3.9"
  timeout       = 300
  memory_size   = 256
  
  source_code_hash = data.archive_file.lambda_zip[0].output_base64sha256
  
  environment {
    variables = {
      AWS_REGION                      = var.aws_region
      SNS_TOPIC_ARN                   = aws_sns_topic.cloudwise_alerts.arn
      REPORTS_BUCKET                  = aws_s3_bucket.reports.bucket
      AUTO_STOP_IDLE_INSTANCES        = "false"  # Safety: disabled by default
      AUTO_DELETE_UNATTACHED_VOLUMES  = "false"
      AUTO_DELETE_OLD_SNAPSHOTS       = "false"
      CREATE_SNAPSHOT_BEFORE_DELETE   = "true"
      IDLE_CPU_THRESHOLD              = "5.0"
      COST_ANALYSIS_DAYS              = "30"
    }
  }
  
  tags = {
    Name = "${var.project_name}-optimizer"
  }
}

# Package Lambda code
data "archive_file" "lambda_zip" {
  count = var.enable_lambda ? 1 : 0
  
  type        = "zip"
  output_path = "${path.module}/lambda_package.zip"
  
  source {
    content  = file("${path.module}/../src/auto_optimizer.py")
    filename = "auto_optimizer.py"
  }
  
  source {
    content  = file("${path.module}/../src/analyzer.py")
    filename = "analyzer.py"
  }
  
  source {
    content  = file("${path.module}/../src/utils.py")
    filename = "utils.py"
  }
}

# CloudWatch Events Rule (Schedule)
resource "aws_cloudwatch_event_rule" "cloudwise_schedule" {
  count = var.enable_lambda ? 1 : 0
  
  name                = "${var.project_name}-schedule"
  description         = "Trigger CloudWise optimizer daily"
  schedule_expression = var.lambda_schedule
  
  tags = {
    Name = "${var.project_name}-schedule"
  }
}

# CloudWatch Events Target
resource "aws_cloudwatch_event_target" "cloudwise_lambda" {
  count = var.enable_lambda ? 1 : 0
  
  rule      = aws_cloudwatch_event_rule.cloudwise_schedule[0].name
  target_id = "CloudWiseLambda"
  arn       = aws_lambda_function.cloudwise_optimizer[0].arn
}

# Lambda Permission for CloudWatch Events
resource "aws_lambda_permission" "cloudwatch_invoke" {
  count = var.enable_lambda ? 1 : 0
  
  statement_id  = "AllowExecutionFromCloudWatch"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.cloudwise_optimizer[0].function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.cloudwise_schedule[0].arn
}

# CloudWatch Log Group
resource "aws_cloudwatch_log_group" "cloudwise_lambda" {
  count = var.enable_lambda ? 1 : 0
  
  name              = "/aws/lambda/${aws_lambda_function.cloudwise_optimizer[0].function_name}"
  retention_in_days = 14
  
  tags = {
    Name = "${var.project_name}-lambda-logs"
  }
}

# Outputs
output "lambda_function_arn" {
  description = "ARN of Lambda function"
  value       = try(aws_lambda_function.cloudwise_optimizer[0].arn, "")
}

output "lambda_function_name" {
  description = "Name of Lambda function"
  value       = try(aws_lambda_function.cloudwise_optimizer[0].function_name, "")
}

output "cloudwatch_schedule" {
  description = "CloudWatch Events schedule expression"
  value       = var.enable_lambda ? var.lambda_schedule : "Not enabled"
}
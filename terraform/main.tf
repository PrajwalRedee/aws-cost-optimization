#########################################
# CloudWise Terraform Configuration
# Fully dynamic, region-agnostic version
#########################################

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.5"
    }
  }
}

#########################################
# Provider Configuration
#########################################

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project_name
      Environment = var.environment
      ManagedBy   = "Terraform"
      Owner       = var.owner_email
      CostCenter  = "DevOps"
    }
  }
}

#########################################
# Data Sources (Dynamic discovery)
#########################################

# Account and region info
data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# Random suffix for resource uniqueness
resource "random_id" "suffix" {
  byte_length = 4
}

# Latest Amazon Linux 2 AMI
data "aws_ami" "amazon_linux_2" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["amzn2-ami-hvm-*-x86_64-gp2"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

# Available AZs
data "aws_availability_zones" "available" {
  state = "available"
}

# Default VPC and subnets
data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

#########################################
# Derive Availability Zones for EBS
#########################################

# Fetch metadata for first two default subnets
data "aws_subnet" "subnet_1" {
  id = element(data.aws_subnets.default.ids, 0)
}

data "aws_subnet" "subnet_2" {
  id = element(data.aws_subnets.default.ids, 1)
}

locals {
  az_1 = data.aws_subnet.subnet_1.availability_zone
  az_2 = data.aws_subnet.subnet_2.availability_zone
}

#########################################
# Security Group for Test Instances
#########################################

resource "aws_security_group" "cloudwise_test" {
  name_prefix = "${var.project_name}-test-"
  description = "Security group for CloudWise test resources"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
    description = "SSH access (test only - will be flagged by security audit)"
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
    description = "Allow all outbound traffic"
  }

  tags = {
    Name = "${var.project_name}-test-sg"
  }
}

#########################################
# EC2 Instances (Idle Instances)
#########################################

resource "aws_instance" "idle_instance_1" {
  count = var.create_test_resources ? 1 : 0

  ami                         = data.aws_ami.amazon_linux_2.id
  instance_type               = "t2.micro"
  subnet_id                   = element(data.aws_subnets.default.ids, 0)
  vpc_security_group_ids      = [aws_security_group.cloudwise_test.id]
  associate_public_ip_address = true

  user_data = <<-EOF
              #!/bin/bash
              echo "CloudWise Test Instance - Idle 1" > /tmp/cloudwise.txt
              EOF

  tags = {
    Name        = "${var.project_name}-idle-instance-1"
    Environment = var.environment
    Purpose     = "CloudWise Cost Testing"
  }
}

resource "aws_instance" "idle_instance_2" {
  count = var.create_test_resources ? 1 : 0

  ami                         = data.aws_ami.amazon_linux_2.id
  instance_type               = "t3.small"
  subnet_id                   = element(data.aws_subnets.default.ids, 1)
  vpc_security_group_ids      = [aws_security_group.cloudwise_test.id]
  associate_public_ip_address = true

  user_data = <<-EOF
              #!/bin/bash
              echo "CloudWise Test Instance - Idle 2" > /tmp/cloudwise.txt
              EOF

  tags = {
    Name        = "${var.project_name}-idle-instance-2"
    Environment = var.environment
    Purpose     = "CloudWise Cost Testing"
  }
}

#########################################
# EBS Volumes (Unattached)
#########################################

resource "aws_ebs_volume" "unattached_1" {
  count = var.create_test_resources ? 1 : 0

  availability_zone = local.az_1
  size              = 10
  type              = "gp3"
  encrypted         = false  # intentionally unencrypted for audit

  tags = {
    Name        = "${var.project_name}-unattached-volume-1"
    Environment = var.environment
    Purpose     = "CloudWise Cost Testing"
  }
}

resource "aws_ebs_volume" "unattached_2" {
  count = var.create_test_resources ? 1 : 0

  availability_zone = local.az_2
  size              = 5
  type              = "gp2"
  encrypted         = false

  tags = {
    Name        = "${var.project_name}-unattached-volume-2"
    Environment = var.environment
    Purpose     = "CloudWise Cost Testing"
  }
}

#########################################
# EBS Snapshot (Old Snapshot)
#########################################

resource "aws_ebs_snapshot" "old_snapshot" {
  count = var.create_test_resources ? 1 : 0

  volume_id   = aws_ebs_volume.unattached_1[0].id
  description = "CloudWise test snapshot - ${timestamp()}"

  tags = {
    Name        = "${var.project_name}-old-snapshot"
    Environment = var.environment
    Created     = timestamp()
  }

  depends_on = [aws_ebs_volume.unattached_1]
}

#########################################
# S3 Buckets (Public for testing)
#########################################

resource "aws_s3_bucket" "test_bucket" {
  count = var.create_test_resources ? 1 : 0

  bucket_prefix = "${var.project_name}-test-"
  force_destroy = true

  tags = {
    Name        = "${var.project_name}-test-bucket"
    Environment = var.environment
  }
}

resource "aws_s3_bucket_public_access_block" "test_bucket" {
  count = var.create_test_resources ? 1 : 0

  bucket = aws_s3_bucket.test_bucket[0].id

  block_public_acls       = false
  block_public_policy     = false
  ignore_public_acls      = false
  restrict_public_buckets = false
}

#########################################
# Elastic IPs (Unassociated)
#########################################

resource "aws_eip" "unused_eip_1" {
  count  = var.create_test_resources ? 1 : 0
  domain = "vpc"

  tags = {
    Name        = "${var.project_name}-unused-eip-1"
    Environment = var.environment
  }
}

resource "aws_eip" "unused_eip_2" {
  count  = var.create_test_resources ? 1 : 0
  domain = "vpc"

  tags = {
    Name        = "${var.project_name}-unused-eip-2"
    Environment = var.environment
  }
}

#########################################
# SNS Topic for Alerts
#########################################

resource "aws_sns_topic" "cloudwise_alerts" {
  name = "${var.project_name}-alerts"

  tags = {
    Name        = "${var.project_name}-alerts"
    Environment = var.environment
  }
}

resource "aws_sns_topic_subscription" "cloudwise_email" {
  count = var.alert_email != "" ? 1 : 0

  topic_arn = aws_sns_topic.cloudwise_alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

#########################################
# Reports S3 Bucket (Secure)
#########################################

resource "aws_s3_bucket" "reports" {
  bucket_prefix = "${var.project_name}-reports-"
  force_destroy = true

  tags = {
    Name        = "${var.project_name}-reports"
    Environment = var.environment
  }
}

resource "aws_s3_bucket_public_access_block" "reports" {
  bucket = aws_s3_bucket.reports.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "reports" {
  bucket = aws_s3_bucket.reports.id

  versioning_configuration {
    status = "Enabled"
  }
}

#########################################
# Outputs
#########################################

output "test_instances" {
  description = "IDs of test EC2 instances"
  value = concat(
    aws_instance.idle_instance_1[*].id,
    aws_instance.idle_instance_2[*].id
  )
}

output "unattached_volumes" {
  description = "IDs of unattached EBS volumes"
  value = concat(
    aws_ebs_volume.unattached_1[*].id,
    aws_ebs_volume.unattached_2[*].id
  )
}

output "test_bucket_name" {
  description = "Test S3 bucket name"
  value       = try(aws_s3_bucket.test_bucket[0].bucket, "")
}

output "reports_bucket_name" {
  description = "Reports S3 bucket name"
  value       = aws_s3_bucket.reports.bucket
}

output "sns_topic_arn" {
  description = "SNS topic ARN"
  value       = aws_sns_topic.cloudwise_alerts.arn
}

output "security_group_id" {
  description = "Security Group ID"
  value       = aws_security_group.cloudwise_test.id
}

output "account_id" {
  description = "AWS Account ID"
  value       = data.aws_caller_identity.current.account_id
}

output "region" {
  description = "AWS Region"
  value       = data.aws_region.current.name
}

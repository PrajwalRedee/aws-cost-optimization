# ☁️ CloudOptimization - AWS Cost Intelligence 

[![AWS](https://img.shields.io/badge/AWS-Cost%20Optimization-FF9900?logo=amazon-aws)](https://aws.amazon.com/)
[![Python](https://img.shields.io/badge/Python-3.9+-3776AB?logo=python)](https://www.python.org/)
[![Terraform](https://img.shields.io/badge/Terraform-IaC-7B42BC?logo=terraform)](https://www.terraform.io/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## 🚀 Project Overview

CloudOptimization is an end-to-end AWS Cost Intelligence Platform that:
- 🔍 **Analyzes** multi-service cost data across EC2, S3, RDS, EBS
- 📊 **Visualizes** cost trends with interactive Streamlit dashboard
- 🔒 **Audits** security misconfigurations (public S3, unencrypted volumes)
- 📧 **Alerts** stakeholders via SNS when thresholds are exceeded
- 💰 **Saves** money by identifying idle/underutilized resources

---
## Dashboard
![CloudOptimization Dashboard](screenshots/dashboard_homepage.png)
---
## 🏗️ Architecture

![Architecture](screenshots/architecture.png)

---

## ✨ Key Features

| Feature | Description | Impact |
|---------|-------------|--------|
| 💰 **Cost Optimization** | Idle EC2, Unattached EBS, Old Snapshots, Unused EIPs | $200-800/mo savings |
| 🔒 **Security Audit** | Public S3 buckets, Unencrypted volumes, IAM no-MFA | Compliance ready |
| 📊 **Live Dashboard** | Streamlit with charts, filters, drill-downs | Executive-ready |
| 📧 **Smart Alerts** | SNS notifications for cost spikes > $100/day | Proactive |
| 🏷️ **Tag Intelligence** | Cost allocation by team/project/environment | FinOps best practice |
| 📄 **Executive Reports** | HTML reports | Stakeholder-ready |

---

## 🛠️ Tech Stack

- **Languages**: Python 3.9+, HCL (Terraform)
- **AWS Services**: EC2, S3, RDS, EBS, Lambda, CloudWatch, Cost Explorer, SNS, IAM
- **IaC**: Terraform 1.5+
- **Frontend**: Streamlit
- **Libraries**: boto3, pandas, plotly, jinja2, pytest

---

## 📦 Project Structure

```
aws-cost-optimization/
├── terraform/
│   ├── main.tf                       # Core infrastructure
│   ├── lambda.tf                     # Lambda functions
│   ├── iam.tf                        # IAM roles & policies
│   ├── sns.tf                        # SNS topics for alerts
│   ├── variables.tf                  # Input variables
│   └── outputs.tf                    # Output values
├── src/
│   ├── analyzer.py                   # Core cost analysis engine
│   ├── security_auditor.py           # Security checks
│   ├── auto_optimizer.py             # Auto-remediation logic
│   ├── dashboard.py                  # Streamlit dashboard
│   ├── report_generator.py           # HTML/PDF reports
│   ├── lambda_handler.py             # AWS Lambda entry point
│   └── utils.py                      # Helper functions
├── screenshots/                      # output images
├── reports/                          # Generated reports
├── requirements.txt                  # Python dependencies
├── .env.example                      # Environment template
└── README.md                         
```

---

## 🚦 Quick Start (5 Minutes)

### Prerequisites
- AWS Account with programmatic access
- AWS CLI configured (`aws configure`)
- Terraform 1.5+ installed
- Python 3.9+ installed
- Docker (optional)

### 1️⃣ Clone & Setup

```bash
git clone https://github.com/yourusername/cloudwise.git
cd cloudwise

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure AWS credentials
cp .env.example .env
# Edit .env with your AWS credentials
```

### 2️⃣ Deploy Infrastructure

```bash
cd terraform
terraform init
terraform plan
terraform apply -auto-approve

# Outputs will show:
# - Lambda function ARN
# - SNS topic ARN
# - S3 bucket for reports
```

### 3️⃣ Run Analysis

```bash
cd ..
python src/analyzer.py

# Output:
# 🔍 Starting CloudWise analysis...
# 💰 Found 3 idle EC2 instances → $240/mo savings
# 📦 Found 5 unattached EBS volumes → $50/mo savings
# 🔒 Found 2 public S3 buckets → SECURITY RISK
# ✅ Total potential savings: $290/month
```

### 4️⃣ Launch Dashboard

```bash
streamlit run src/dashboard.py

# Opens browser at http://localhost:8501
# Interactive dashboard with:
# - Cost trend charts
# - Resource inventory
# - Savings recommendations
# - One-click remediation
```

### 5️⃣ Generate Report

```bash
python src/report_generator.py

# Creates reports/cloudwise_report_20241101.pdf
# Professional PDF with:
# - Executive summary
# - Cost breakdown by service
# - Top 10 offenders
# - Security findings
# - 30-day trend analysis
```

---

## 📸 Screenshots 

### Terraform deployment
![Terraform deployment](screenshots/terraform_deployment.png)

### Dashboard Homepage
![Dashboard Homepage](screenshots/dashboard_homepage.png)

### Cost Analysis
![Cost Analysis](screenshots/dashboard_cost_analysis_tab.png)

### Security Audit
![Security Tab](screenshots/security_audit.png)

### Cost Trends
![Cost Trends](screenshots/cost_trends.png)

### HTML Report
![HTML Report](screenshots/html_report.png)

---
## Contact
**K Prajwal**  
Associate Devops Engineer | AWS & DevOps Enthusiast  

📧 [prajwalredee@gmail.com](mailto:prajwalredee@gmail.com)  
🔗 [linkedin.com/in/prajwalredee](https://www.linkedin.com/in/prajwalredee)  
🐙 [github.com/PrajwalRedee](https://github.com/PrajwalRedee)  
📍 Bangalore, India  

---

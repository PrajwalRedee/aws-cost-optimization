"""
CloudWise Report Generator v2.0
Generates detailed HTML and PDF-like cost & security reports.
"""

import os
import sys
from datetime import datetime
from pathlib import Path
from jinja2 import Template

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


from src.analyzer import CloudWiseAnalyzer
from src.security_auditor import SecurityAuditor
from src.utils import log, currency, percentage

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>CloudWise AWS Cost & Security Report</title>
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: #f3f6fc;
            margin: 0;
            padding: 40px;
            color: #333;
        }
        .container {
            background: #fff;
            border-radius: 10px;
            max-width: 1200px;
            margin: 0 auto;
            box-shadow: 0 3px 12px rgba(0,0,0,0.1);
            padding: 40px;
        }
        h1, h2, h3 {
            color: #334;
        }
        .header {
            text-align: center;
            margin-bottom: 40px;
        }
        .header h1 {
            font-size: 2.6em;
            color: #4b6cb7;
            margin-bottom: 10px;
        }
        .header p {
            color: #777;
        }
        .summary {
            background: linear-gradient(120deg, #4b6cb7, #182848);
            color: white;
            border-radius: 10px;
            padding: 30px;
            margin-bottom: 40px;
        }
        .metrics {
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            gap: 15px;
        }
        .metric {
            background: #fff;
            color: #333;
            flex: 1;
            padding: 20px;
            border-left: 6px solid #4b6cb7;
            border-radius: 8px;
            min-width: 200px;
            box-shadow: 0 2px 5px rgba(0,0,0,0.05);
        }
        .metric h3 {
            color: #4b6cb7;
            font-size: 0.9rem;
            text-transform: uppercase;
            margin-bottom: 8px;
        }
        .metric .value {
            font-size: 1.8rem;
            font-weight: bold;
        }
        .section {
            margin-top: 50px;
        }
        .section h2 {
            border-bottom: 3px solid #4b6cb7;
            padding-bottom: 8px;
            margin-bottom: 20px;
        }
        .finding {
            background: #fdfdfd;
            border: 1px solid #e0e0e0;
            border-radius: 8px;
            padding: 20px;
            margin-bottom: 20px;
        }
        .finding-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .finding-title {
            font-size: 1.2rem;
            font-weight: bold;
        }
        .badge {
            padding: 5px 15px;
            border-radius: 15px;
            font-weight: bold;
            color: white;
            font-size: 0.85rem;
        }
        .badge-critical { background: #e74c3c; }
        .badge-high { background: #ff6b6b; }
        .badge-medium { background: #f39c12; }
        .badge-low { background: #17a2b8; }
        .badge-ok { background: #2ecc71; }
        .savings {
            font-size: 1.6rem;
            font-weight: bold;
            color: #2ecc71;
            text-align: center;
            margin: 10px 0;
        }
        .recommendation {
            background: #eef7ff;
            border-left: 4px solid #2196F3;
            padding: 10px;
            border-radius: 4px;
            margin-top: 15px;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 10px;
        }
        th, td {
            padding: 10px 12px;
            text-align: left;
            border-bottom: 1px solid #e0e0e0;
        }
        th {
            background: #f3f6fc;
            color: #4b6cb7;
        }
        tr:hover { background: #fafafa; }
        .footer {
            margin-top: 50px;
            text-align: center;
            color: #777;
            font-size: 0.9rem;
            border-top: 1px solid #ddd;
            padding-top: 15px;
        }
    </style>
</head>
<body>
<div class="container">
    <div class="header">
        <h1>CloudWise</h1>
        <p>AWS Cost Intelligence & Security Optimization Report</p>
        <p style="font-size:0.9rem;">Generated on {{ report_date }} | Region: {{ region }} | Account: {{ account_id }}</p>
    </div>

    <div class="summary">
        <h2>Executive Summary</h2>
        <p>CloudWise identified <b>{{ total_findings }}</b> cost optimization opportunities with potential monthly savings of <b>{{ potential_savings }}</b>.</p>
        <p>Current monthly spend: <b>{{ monthly_cost }}</b> | Savings opportunity: <b>{{ savings_percentage }}</b></p>
        <p>Security audit discovered <b>{{ security_issues }}</b> compliance risks requiring attention.</p>
    </div>

    <div class="metrics">
        <div class="metric"><h3>Monthly Spend</h3><div class="value">{{ monthly_cost }}</div></div>
        <div class="metric"><h3>Potential Savings</h3><div class="value">{{ potential_savings }}</div></div>
        <div class="metric"><h3>Savings %</h3><div class="value">{{ savings_percentage }}</div></div>
        <div class="metric"><h3>Security Issues</h3><div class="value" style="color:#e74c3c">{{ security_issues }}</div></div>
    </div>

    <div class="section">
        <h2>Cost Optimization Findings</h2>

        {% if idle_ec2.count > 0 %}
        <div class="finding">
            <div class="finding-header">
                <div class="finding-title">Idle EC2 Instances</div>
                <div class="badge badge-high">{{ idle_ec2.count }} Found</div>
            </div>
            <p>Instances with CPU utilization below 5% over the last 7 days.</p>
            <div class="savings">{{ idle_ec2.savings }}/month</div>
            <div class="recommendation"><b>Recommendation:</b> Stop or downsize instances using AWS Instance Scheduler.</div>
        </div>
        {% endif %}

        {% if unattached_volumes.count > 0 %}
        <div class="finding">
            <div class="finding-header">
                <div class="finding-title">Unattached EBS Volumes</div>
                <div class="badge badge-medium">{{ unattached_volumes.count }} Found</div>
            </div>
            <div class="savings">{{ unattached_volumes.savings }}/month</div>
            <div class="recommendation"><b>Recommendation:</b> Delete unattached volumes after snapshot backup.</div>
        </div>
        {% endif %}

        {% if old_snapshots.count > 0 %}
        <div class="finding">
            <div class="finding-header">
                <div class="finding-title">Old Snapshots</div>
                <div class="badge badge-low">{{ old_snapshots.count }} Found</div>
            </div>
            <div class="savings">{{ old_snapshots.savings }}/month</div>
            <div class="recommendation"><b>Recommendation:</b> Review snapshots older than 90 days and clean up unused ones.</div>
        </div>
        {% endif %}

        {% if unused_eips.count > 0 %}
        <div class="finding">
            <div class="finding-header">
                <div class="finding-title">Unused Elastic IPs</div>
                <div class="badge badge-medium">{{ unused_eips.count }} Found</div>
            </div>
            <div class="savings">{{ unused_eips.savings }}/month</div>
            <div class="recommendation"><b>Recommendation:</b> Release unassociated Elastic IPs to avoid hourly cost.</div>
        </div>
        {% endif %}

        {% if rds_underutilized.count > 0 %}
        <div class="finding">
            <div class="finding-header">
                <div class="finding-title">Underutilized RDS Instances</div>
                <div class="badge badge-medium">{{ rds_underutilized.count }} Found</div>
            </div>
            <div class="savings">{{ rds_underutilized.savings }}/month</div>
            <div class="recommendation"><b>Recommendation:</b> Downsize or pause RDS instances during idle hours.</div>
        </div>
        {% endif %}
    </div>

    <div class="section">
        <h2>Security Compliance Findings</h2>

        {% if public_buckets.count > 0 %}
        <div class="finding">
            <div class="finding-header">
                <div class="finding-title">Public S3 Buckets</div>
                <div class="badge badge-critical">{{ public_buckets.count }} Critical</div>
            </div>
            <div class="recommendation"><b>Recommendation:</b> Enable S3 Block Public Access.</div>
        </div>
        {% endif %}

        {% if unencrypted_volumes.count > 0 %}
        <div class="finding">
            <div class="finding-header">
                <div class="finding-title">Unencrypted EBS Volumes</div>
                <div class="badge badge-high">{{ unencrypted_volumes.count }} Found</div>
            </div>
            <div class="recommendation"><b>Recommendation:</b> Encrypt all volumes using AWS KMS.</div>
        </div>
        {% endif %}

        {% if open_security_groups.count > 0 %}
        <div class="finding">
            <div class="finding-header">
                <div class="finding-title">Open Security Groups</div>
                <div class="badge badge-critical">{{ open_security_groups.count }} Critical</div>
            </div>
            <div class="recommendation"><b>Recommendation:</b> Restrict inbound rules from 0.0.0.0/0.</div>
        </div>
        {% endif %}

        {% if iam_wildcard_policies.count > 0 %}
        <div class="finding">
            <div class="finding-header">
                <div class="finding-title">IAM Policies with Wildcards</div>
                <div class="badge badge-high">{{ iam_wildcard_policies.count }} Found</div>
            </div>
            <div class="recommendation"><b>Recommendation:</b> Replace '*' with least-privilege actions and resources.</div>
        </div>
        {% endif %}
    </div>

    <div class="footer">
        <p><b>CloudWise v2.0</b> — AWS Cost Intelligence & Optimization Platform</p>
        <p>Generated on {{ report_date }}</p>
    </div>
</div>
</body>
</html>
"""


class ReportGenerator:
    def __init__(self, output_dir="reports"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        log("Report Generator v2 initialized")

    def generate_full_report(self, region=None):
        log("Running CloudWise Analyzer and Security Auditor...")
        analyzer = CloudWiseAnalyzer(region=region)
        cost_data = analyzer.analyze_all()
        auditor = SecurityAuditor(region=region)
        security_data = auditor.audit_all()

        report_data = self._prepare_report_data(cost_data, security_data)
        html_path = self._generate_html(report_data)
        log(f"Report generated successfully: {html_path}", "success")
        return {"html": html_path}

    def _prepare_report_data(self, cost_data, security_data):
        findings = cost_data.get("findings", {})
        total_findings = sum(f.get("count", 0) for f in findings.values() if isinstance(f, dict))
        security_issues = sum(s.get("count", 0) for s in security_data.values() if isinstance(s, dict))

        potential_savings = cost_data.get("potential_savings", 0)
        monthly_cost = cost_data.get("total_monthly_cost", 1)
        savings_pct = (potential_savings / monthly_cost * 100) if monthly_cost > 0 else 0

        return {
            "report_date": datetime.now().strftime("%B %d, %Y at %I:%M %p"),
            "region": cost_data.get("region", "unknown"),
            "account_id": cost_data.get("account_id", "unknown"),
            "monthly_cost": currency(monthly_cost),
            "potential_savings": currency(potential_savings),
            "savings_percentage": percentage(savings_pct),
            "total_findings": total_findings,
            "security_issues": security_issues,
            "idle_ec2": findings.get("idle_ec2", {"count": 0, "savings": "$0"}),
            "unattached_volumes": findings.get("unattached_volumes", {"count": 0, "savings": "$0"}),
            "old_snapshots": findings.get("old_snapshots", {"count": 0, "savings": "$0"}),
            "unused_eips": findings.get("unused_eips", {"count": 0, "savings": "$0"}),
            "rds_underutilized": findings.get("rds_underutilized", {"count": 0, "savings": "$0"}),
            "public_buckets": security_data.get("public_s3_buckets", {"count": 0}),
            "unencrypted_volumes": security_data.get("unencrypted_volumes", {"count": 0}),
            "open_security_groups": security_data.get("open_security_groups", {"count": 0}),
            "iam_wildcard_policies": security_data.get("iam_wildcard_policies", {"count": 0})
        }

    def _generate_html(self, data):
        template = Template(HTML_TEMPLATE)
        html_content = template.render(**data)
        filename = f"cloudwise_detailed_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
        filepath = self.output_dir / filename
        filepath.write_text(html_content, encoding="utf-8")
        return filepath


if __name__ == "__main__":
    generator = ReportGenerator()
    report = generator.generate_full_report()
    print("\n" + "=" * 80)
    print("CLOUDWISE DETAILED REPORT COMPLETE")
    print("=" * 80)
    print(f"HTML Report: {report['html']}")
    print("=" * 80 + "\n")

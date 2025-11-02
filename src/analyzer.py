"""
CloudWise Cost Analyzer
Core cost analysis engine for AWS resources
"""

import os
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Any
import boto3
from botocore.exceptions import ClientError
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.utils import (
    log, currency, percentage, get_date_range, 
    retry_on_throttle, get_aws_client, get_resource_tags,
    calculate_monthly_cost, get_instance_pricing, resource_cache
)


class CloudWiseAnalyzer:
    """Main cost analysis engine"""
    
    def __init__(self, region: str = None):
        self.region = region or os.getenv('AWS_REGION', 'ap-south-1')
        self.ec2 = get_aws_client('ec2', self.region)
        self.cloudwatch = get_aws_client('cloudwatch', self.region)
        self.ce = get_aws_client('ce', 'ap-south-1')  # Cost Explorer only in ap-south-1
        self.rds = get_aws_client('rds', self.region)
        self.s3 = get_aws_client('s3', self.region)
        
        self.idle_cpu_threshold = float(os.getenv('IDLE_CPU_THRESHOLD', 5.0))
        self.idle_network_threshold = int(os.getenv('IDLE_NETWORK_THRESHOLD', 100000))
        self.cost_analysis_days = int(os.getenv('COST_ANALYSIS_DAYS', 30))
        
        log(f"CloudWise Analyzer initialized for region: {self.region}")
    
    def analyze_all(self) -> Dict[str, Any]:
        """Run complete cost analysis"""
        log("Starting comprehensive CloudWise analysis...")
        
        results = {
            'timestamp': datetime.utcnow().isoformat(),
            'region': self.region,
            'account_id': self._get_account_id(),
            'total_monthly_cost': 0,
            'potential_savings': 0,
            'findings': {}
        }
        
        # Parallel analysis for speed
        with ThreadPoolExecutor(max_workers=int(os.getenv('MAX_WORKERS', 5))) as executor:
            futures = {
                executor.submit(self.analyze_idle_ec2): 'idle_ec2',
                executor.submit(self.analyze_unattached_ebs): 'unattached_ebs',
                executor.submit(self.analyze_old_snapshots): 'old_snapshots',
                executor.submit(self.analyze_unused_eips): 'unused_eips',
                executor.submit(self.analyze_underutilized_rds): 'underutilized_rds',
                executor.submit(self.get_cost_explorer_data): 'cost_trends'
            }
            
            for future in as_completed(futures):
                finding_type = futures[future]
                try:
                    results['findings'][finding_type] = future.result()
                except Exception as e:
                    log(f"Error in {finding_type}: {str(e)}", "error")
                    results['findings'][finding_type] = {'error': str(e)}
        
        # Calculate totals
        results['potential_savings'] = self._calculate_total_savings(results['findings'])
        results['total_monthly_cost'] = self._get_total_monthly_cost()
        
        log(f"Analysis complete. Potential savings: {currency(results['potential_savings'])}/month", "success")
        
        return results
    
    @retry_on_throttle()
    def analyze_idle_ec2(self) -> Dict[str, Any]:
        """Find idle EC2 instances"""
        log("Analyzing EC2 instances for idle resources...")
        
        try:
            instances = self.ec2.describe_instances(
                Filters=[{'Name': 'instance-state-name', 'Values': ['running']}]
            )
            
            idle_instances = []
            total_savings = 0
            
            for reservation in instances['Reservations']:
                for instance in reservation['Instances']:
                    instance_id = instance['InstanceId']
                    instance_type = instance['InstanceType']
                    
                    # Get CPU utilization
                    cpu_avg = self._get_cpu_utilization(instance_id)
                    network_avg = self._get_network_utilization(instance_id)
                    
                    if cpu_avg < self.idle_cpu_threshold and network_avg < self.idle_network_threshold:
                        hourly_cost = get_instance_pricing(instance_type, self.region)
                        monthly_cost = calculate_monthly_cost(hourly_cost)
                        
                        tags = get_resource_tags(self.ec2, instance_id, 'instance')
                        
                        idle_instances.append({
                            'instance_id': instance_id,
                            'instance_type': instance_type,
                            'cpu_avg': round(cpu_avg, 2),
                            'network_avg': network_avg,
                            'monthly_cost': round(monthly_cost, 2),
                            'launch_time': instance['LaunchTime'].isoformat(),
                            'tags': tags,
                            'name': tags.get('Name', 'N/A')
                        })
                        
                        total_savings += monthly_cost
            
            result = {
                'count': len(idle_instances),
                'instances': idle_instances,
                'total_savings': round(total_savings, 2),
                'recommendation': 'Stop or terminate idle instances'
            }
            
            log(f"Found {len(idle_instances)} idle EC2 instances -> {currency(total_savings)}/mo savings", 
                "warning" if len(idle_instances) > 0 else "success")
            
            return result
            
        except ClientError as e:
            log(f"Error analyzing EC2: {str(e)}", "error")
            return {'error': str(e)}
    
    @retry_on_throttle()
    def analyze_unattached_ebs(self) -> Dict[str, Any]:
        """Find unattached EBS volumes"""
        log("Analyzing EBS volumes...")
        
        try:
            volumes = self.ec2.describe_volumes(
                Filters=[{'Name': 'status', 'Values': ['available']}]
            )
            
            unattached = []
            total_savings = 0
            ebs_cost_per_gb = 0.10  # GP3 pricing
            
            for vol in volumes['Volumes']:
                size_gb = vol['Size']
                monthly_cost = size_gb * ebs_cost_per_gb
                
                age_days = (datetime.utcnow().replace(tzinfo=None) - 
                           vol['CreateTime'].replace(tzinfo=None)).days
                
                unattached.append({
                    'volume_id': vol['VolumeId'],
                    'size_gb': size_gb,
                    'volume_type': vol['VolumeType'],
                    'monthly_cost': round(monthly_cost, 2),
                    'age_days': age_days,
                    'availability_zone': vol['AvailabilityZone'],
                    'encrypted': vol['Encrypted']
                })
                
                total_savings += monthly_cost
            
            result = {
                'count': len(unattached),
                'volumes': unattached,
                'total_savings': round(total_savings, 2),
                'recommendation': 'Delete unattached volumes after creating snapshots'
            }
            
            log(f"Found {len(unattached)} unattached EBS volumes -> {currency(total_savings)}/mo savings",
                "warning" if len(unattached) > 0 else "success")
            
            return result
            
        except ClientError as e:
            log(f"Error analyzing EBS: {str(e)}", "error")
            return {'error': str(e)}
    
    @retry_on_throttle()
    def analyze_old_snapshots(self) -> Dict[str, Any]:
        """Find old EBS snapshots"""
        log("Analyzing EBS snapshots...")
        
        try:
            snapshots = self.ec2.describe_snapshots(OwnerIds=['self'])
            
            threshold_days = int(os.getenv('VOLUME_AGE_THRESHOLD_DAYS', 90))
            threshold_date = datetime.utcnow() - timedelta(days=threshold_days)
            
            old_snapshots = []
            total_savings = 0
            snapshot_cost_per_gb = 0.05  # Snapshot pricing
            
            for snap in snapshots['Snapshots']:
                snap_date = snap['StartTime'].replace(tzinfo=None)
                
                if snap_date < threshold_date:
                    size_gb = snap['VolumeSize']
                    monthly_cost = size_gb * snapshot_cost_per_gb
                    age_days = (datetime.utcnow() - snap_date).days
                    
                    old_snapshots.append({
                        'snapshot_id': snap['SnapshotId'],
                        'size_gb': size_gb,
                        'age_days': age_days,
                        'monthly_cost': round(monthly_cost, 2),
                        'description': snap.get('Description', 'N/A')
                    })
                    
                    total_savings += monthly_cost
            
            result = {
                'count': len(old_snapshots),
                'snapshots': old_snapshots[:50],
                'total_savings': round(total_savings, 2),
                'recommendation': f'Delete snapshots older than {threshold_days} days'
            }
            
            log(f"Found {len(old_snapshots)} old snapshots -> {currency(total_savings)}/mo savings",
                "warning" if len(old_snapshots) > 0 else "success")
            
            return result
            
        except ClientError as e:
            log(f"Error analyzing snapshots: {str(e)}", "error")
            return {'error': str(e)}
    
    @retry_on_throttle()
    def analyze_unused_eips(self) -> Dict[str, Any]:
        """Find unused Elastic IPs"""
        log("Analyzing Elastic IPs...")
        
        try:
            addresses = self.ec2.describe_addresses()
            
            unused_eips = []
            eip_monthly_cost = 3.60  # $0.005/hour
            
            for addr in addresses['Addresses']:
                if 'InstanceId' not in addr:
                    unused_eips.append({
                        'allocation_id': addr['AllocationId'],
                        'public_ip': addr['PublicIp'],
                        'monthly_cost': eip_monthly_cost
                    })
            
            total_savings = len(unused_eips) * eip_monthly_cost
            
            result = {
                'count': len(unused_eips),
                'eips': unused_eips,
                'total_savings': round(total_savings, 2),
                'recommendation': 'Release unused Elastic IPs'
            }
            
            log(f"Found {len(unused_eips)} unused EIPs -> {currency(total_savings)}/mo savings",
                "warning" if len(unused_eips) > 0 else "success")
            
            return result
            
        except ClientError as e:
            log(f"Error analyzing EIPs: {str(e)}", "error")
            return {'error': str(e)}
    
    @retry_on_throttle()
    def analyze_underutilized_rds(self) -> Dict[str, Any]:
        """Find underutilized RDS instances"""
        log("Analyzing RDS instances...")
        
        try:
            dbs = self.rds.describe_db_instances()
            
            underutilized = []
            total_savings = 0
            
            for db in dbs['DBInstances']:
                db_id = db['DBInstanceIdentifier']
                
                cpu_avg = self._get_rds_cpu_utilization(db_id)
                
                if cpu_avg < 10:
                    instance_class = db['DBInstanceClass']
                    estimated_cost = 50
                    
                    underutilized.append({
                        'db_identifier': db_id,
                        'instance_class': instance_class,
                        'engine': db['Engine'],
                        'cpu_avg': round(cpu_avg, 2),
                        'estimated_monthly_cost': estimated_cost,
                        'recommendation': 'Downsize or consider Aurora Serverless'
                    })
                    
                    total_savings += estimated_cost * 0.5
            
            result = {
                'count': len(underutilized),
                'databases': underutilized,
                'total_savings': round(total_savings, 2),
                'recommendation': 'Rightsize RDS instances or migrate to Aurora Serverless'
            }
            
            log(f"Found {len(underutilized)} underutilized RDS instances -> {currency(total_savings)}/mo savings",
                "warning" if len(underutilized) > 0 else "success")
            
            return result
            
        except ClientError as e:
            log(f"Error analyzing RDS: {str(e)}", "error")
            return {'error': str(e)}
    
    @retry_on_throttle()
    def get_cost_explorer_data(self) -> Dict[str, Any]:
        """Get cost trends from Cost Explorer"""
        log("Fetching Cost Explorer data...")
        
        try:
            start_date, end_date = get_date_range(self.cost_analysis_days)
            
            response = self.ce.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Granularity='DAILY',
                Metrics=['UnblendedCost'],
                GroupBy=[{'Type': 'DIMENSION', 'Key': 'SERVICE'}]
            )
            
            daily_costs = []
            service_totals = {}
            
            for result in response['ResultsByTime']:
                date = result['TimePeriod']['Start']
                groups = result['Groups']
                
                daily_total = 0
                for group in groups:
                    service = group['Keys'][0]
                    cost = float(group['Metrics']['UnblendedCost']['Amount'])
                    daily_total += cost
                    
                    service_totals[service] = service_totals.get(service, 0) + cost
                
                daily_costs.append({'date': date, 'cost': round(daily_total, 2)})
            
            top_services = sorted(
                [{'service': k, 'cost': round(v, 2)} for k, v in service_totals.items()],
                key=lambda x: x['cost'],
                reverse=True
            )[:10]
            
            total_cost = sum(service_totals.values())
            
            result = {
                'total_cost_period': round(total_cost, 2),
                'daily_costs': daily_costs,
                'top_services': top_services,
                'period_days': self.cost_analysis_days
            }
            
            log(f"Cost Explorer: {currency(total_cost)} spent over {self.cost_analysis_days} days", "info")
            
            return result
            
        except ClientError as e:
            log(f"Error fetching Cost Explorer data: {str(e)}", "error")
            return {'error': str(e)}
    
    def _get_cpu_utilization(self, instance_id: str) -> float:
        """Get average CPU utilization for EC2 instance"""
        try:
            end_time = datetime.utcnow()
            start_time = end_time - timedelta(days=7)
            
            response = self.cloudwatch.get_metric_statistics(
                Namespace='AWS/EC2',
                MetricName='CPUUtilization',
                Dimensions=[{'Name': 'InstanceId', 'Value': instance_id}],
                StartTime=start_time,
                EndTime=end_time,
                Period=86400,
                Statistics=['Average']
            )
            
            if response['Datapoints']:
                return sum(dp['Average'] for dp in response['Datapoints']) / len(response['Datapoints'])
            return 0
            
        except ClientError:
            return 0
    
    def _get_network_utilization(self, instance_id: str) -> int:
        """Get average network bytes for EC2 instance"""
        try:
            end_time = datetime.utcnow()
            start_time = end_time - timedelta(days=7)
            
            response = self.cloudwatch.get_metric_statistics(
                Namespace='AWS/EC2',
                MetricName='NetworkIn',
                Dimensions=[{'Name': 'InstanceId', 'Value': instance_id}],
                StartTime=start_time,
                EndTime=end_time,
                Period=86400,
                Statistics=['Average']
            )
            
            if response['Datapoints']:
                return int(sum(dp['Average'] for dp in response['Datapoints']) / len(response['Datapoints']))
            return 0
            
        except ClientError:
            return 0
    
    def _get_rds_cpu_utilization(self, db_id: str) -> float:
        """Get average CPU for RDS instance"""
        try:
            end_time = datetime.utcnow()
            start_time = end_time - timedelta(days=7)
            
            response = self.cloudwatch.get_metric_statistics(
                Namespace='AWS/RDS',
                MetricName='CPUUtilization',
                Dimensions=[{'Name': 'DBInstanceIdentifier', 'Value': db_id}],
                StartTime=start_time,
                EndTime=end_time,
                Period=86400,
                Statistics=['Average']
            )
            
            if response['Datapoints']:
                return sum(dp['Average'] for dp in response['Datapoints']) / len(response['Datapoints'])
            return 0
            
        except ClientError:
            return 0
    
    def _get_account_id(self) -> str:
        """Get AWS account ID"""
        try:
            sts = get_aws_client('sts')
            return sts.get_caller_identity()['Account']
        except:
            return 'unknown'
    
    def _calculate_total_savings(self, findings: Dict) -> float:
        """Calculate total potential savings from all findings"""
        total = 0
        for finding_type, data in findings.items():
            if isinstance(data, dict) and 'total_savings' in data:
                total += data['total_savings']
        return round(total, 2)
    
    def _get_total_monthly_cost(self) -> float:
        """Get estimated total monthly cost"""
        try:
            start_date, end_date = get_date_range(30)
            
            response = self.ce.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Granularity='MONTHLY',
                Metrics=['UnblendedCost']
            )
            
            if response['ResultsByTime']:
                return float(response['ResultsByTime'][0]['Total']['UnblendedCost']['Amount'])
            return 0
            
        except:
            return 0


if __name__ == '__main__':
    analyzer = CloudWiseAnalyzer()
    results = analyzer.analyze_all()
    
    print("\n" + "="*80)
    print("CLOUDWISE COST ANALYSIS SUMMARY")
    print("="*80)
    print(f"Region: {results['region']}")
    print(f"Account: {results['account_id']}")
    print(f"Total Monthly Cost: {currency(results['total_monthly_cost'])}")
    print(f"Potential Savings: {currency(results['potential_savings'])}")
    print(f"Savings Percentage: {percentage(results['potential_savings'] / results['total_monthly_cost'] * 100 if results['total_monthly_cost'] > 0 else 0)}")
    print("="*80 + "\n")

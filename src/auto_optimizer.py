"""
CloudWise Auto-Optimizer
Automated cost optimization actions (with safety checks)
"""

import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


from typing import Dict, List, Any
from datetime import datetime
from botocore.exceptions import ClientError
from src.utils import log, currency, send_sns_notification, get_aws_client
from src.analyzer import CloudWiseAnalyzer


class AutoOptimizer:
    """Automated cost optimization engine"""
    
    def __init__(self, region: str = None, dry_run: bool = True):
        self.region = region or os.getenv('AWS_REGION', 'ap-south-1')
        self.dry_run = dry_run
        self.ec2 = get_aws_client('ec2', self.region)
        
        # Safety flags from environment
        self.auto_stop_instances = os.getenv('AUTO_STOP_IDLE_INSTANCES', 'false').lower() == 'true'
        self.auto_delete_volumes = os.getenv('AUTO_DELETE_UNATTACHED_VOLUMES', 'false').lower() == 'true'
        self.auto_delete_snapshots = os.getenv('AUTO_DELETE_OLD_SNAPSHOTS', 'false').lower() == 'true'
        self.create_snapshot_before_delete = os.getenv('CREATE_SNAPSHOT_BEFORE_DELETE', 'true').lower() == 'true'
        
        self.sns_topic_arn = os.getenv('SNS_TOPIC_ARN')
        
        log(f"Auto-Optimizer initialized (dry_run={dry_run})")
    
    def optimize_all(self, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
        """Run all automated optimizations"""
        log("Starting automated optimizations...")
        
        results = {
            'timestamp': datetime.utcnow().isoformat(),
            'dry_run': self.dry_run,
            'actions_taken': [],
            'total_savings': 0,
            'errors': []
        }
        
        # Optimize idle EC2 instances
        if self.auto_stop_instances:
            ec2_results = self.stop_idle_instances(
                analysis_results['findings']['idle_ec2']
            )
            results['actions_taken'].extend(ec2_results)
        
        # Optimize unattached volumes
        if self.auto_delete_volumes:
            volume_results = self.delete_unattached_volumes(
                analysis_results['findings']['unattached_ebs']
            )
            results['actions_taken'].extend(volume_results)
        
        # Optimize old snapshots
        if self.auto_delete_snapshots:
            snapshot_results = self.delete_old_snapshots(
                analysis_results['findings']['old_snapshots']
            )
            results['actions_taken'].extend(snapshot_results)
        
        # Calculate total savings
        results['total_savings'] = sum(
            action.get('savings', 0) for action in results['actions_taken']
        )
        
        # Send notification
        if self.sns_topic_arn and not self.dry_run:
            self._send_optimization_report(results)
        
        log(f"Optimization complete. Total savings: {currency(results['total_savings'])}", "success")
        
        return results
    
    def stop_idle_instances(self, idle_instances_data: Dict) -> List[Dict]:
        """Stop idle EC2 instances"""
        actions = []
        
        if not idle_instances_data or 'instances' not in idle_instances_data:
            return actions
        
        instances = idle_instances_data['instances']
        
        log(f"Stopping {len(instances)} idle EC2 instances...")
        
        for instance in instances:
            instance_id = instance['instance_id']
            monthly_cost = instance['monthly_cost']
            
            try:
                if self.dry_run:
                    log(f"[DRY RUN] Would stop instance {instance_id}", "info")
                    action = {
                        'action': 'stop_instance',
                        'resource_id': instance_id,
                        'status': 'dry_run',
                        'savings': monthly_cost
                    }
                else:
                    # Create snapshot first (optional)
                    if self.create_snapshot_before_delete:
                        snapshot_id = self._create_instance_snapshot(instance_id)
                        log(f"Created snapshot {snapshot_id} for {instance_id}", "info")
                    
                    # Stop instance
                    self.ec2.stop_instances(InstanceIds=[instance_id])
                    log(f"Stopped instance {instance_id} saving {currency(monthly_cost)}/month", "success")
                    
                    action = {
                        'action': 'stop_instance',
                        'resource_id': instance_id,
                        'status': 'success',
                        'savings': monthly_cost,
                        'timestamp': datetime.utcnow().isoformat()
                    }
                
                actions.append(action)
                
            except ClientError as e:
                log(f"Failed to stop {instance_id}: {str(e)}", "error")
                actions.append({
                    'action': 'stop_instance',
                    'resource_id': instance_id,
                    'status': 'error',
                    'error': str(e)
                })
        
        return actions
    
    def delete_unattached_volumes(self, volumes_data: Dict) -> List[Dict]:
        """Delete unattached EBS volumes"""
        actions = []
        
        if not volumes_data or 'volumes' not in volumes_data:
            return actions
        
        volumes = volumes_data['volumes']
        
        log(f"Deleting {len(volumes)} unattached EBS volumes...")
        
        for volume in volumes:
            volume_id = volume['volume_id']
            monthly_cost = volume['monthly_cost']
            
            try:
                if self.dry_run:
                    log(f"[DRY RUN] Would delete volume {volume_id}", "info")
                    action = {
                        'action': 'delete_volume',
                        'resource_id': volume_id,
                        'status': 'dry_run',
                        'savings': monthly_cost
                    }
                else:
                    # Create snapshot first
                    if self.create_snapshot_before_delete:
                        snapshot = self.ec2.create_snapshot(
                            VolumeId=volume_id,
                            Description=f'Backup before deletion - CloudWise {datetime.utcnow().isoformat()}'
                        )
                        log(f"Created snapshot {snapshot['SnapshotId']} for volume {volume_id}", "info")
                    
                    # Delete volume
                    self.ec2.delete_volume(VolumeId=volume_id)
                    log(f"Deleted volume {volume_id} saving {currency(monthly_cost)}/month", "success")
                    
                    action = {
                        'action': 'delete_volume',
                        'resource_id': volume_id,
                        'status': 'success',
                        'savings': monthly_cost,
                        'timestamp': datetime.utcnow().isoformat()
                    }
                
                actions.append(action)
                
            except ClientError as e:
                log(f"Failed to delete volume {volume_id}: {str(e)}", "error")
                actions.append({
                    'action': 'delete_volume',
                    'resource_id': volume_id,
                    'status': 'error',
                    'error': str(e)
                })
        
        return actions
    
    def delete_old_snapshots(self, snapshots_data: Dict) -> List[Dict]:
        """Delete old EBS snapshots"""
        actions = []
        
        if not snapshots_data or 'snapshots' not in snapshots_data:
            return actions
        
        snapshots = snapshots_data['snapshots']
        
        log(f"Deleting {len(snapshots)} old snapshots...")
        
        for snapshot in snapshots:
            snapshot_id = snapshot['snapshot_id']
            monthly_cost = snapshot['monthly_cost']
            
            try:
                if self.dry_run:
                    log(f"[DRY RUN] Would delete snapshot {snapshot_id}", "info")
                    action = {
                        'action': 'delete_snapshot',
                        'resource_id': snapshot_id,
                        'status': 'dry_run',
                        'savings': monthly_cost
                    }
                else:
                    self.ec2.delete_snapshot(SnapshotId=snapshot_id)
                    log(f"Deleted snapshot {snapshot_id} saving {currency(monthly_cost)}/month", "success")
                    
                    action = {
                        'action': 'delete_snapshot',
                        'resource_id': snapshot_id,
                        'status': 'success',
                        'savings': monthly_cost,
                        'timestamp': datetime.utcnow().isoformat()
                    }
                
                actions.append(action)
                
            except ClientError as e:
                log(f"Failed to delete snapshot {snapshot_id}: {str(e)}", "error")
                actions.append({
                    'action': 'delete_snapshot',
                    'resource_id': snapshot_id,
                    'status': 'error',
                    'error': str(e)
                })
        
        return actions
    
    def _create_instance_snapshot(self, instance_id: str) -> str:
        """Create AMI snapshot of instance"""
        try:
            response = self.ec2.create_image(
                InstanceId=instance_id,
                Name=f'cloudwise-backup-{instance_id}-{datetime.utcnow().strftime("%Y%m%d-%H%M%S")}',
                Description='CloudWise automated backup before stopping',
                NoReboot=True
            )
            return response['ImageId']
        except ClientError as e:
            log(f"Failed to create snapshot for {instance_id}: {str(e)}", "warning")
            return None
    
    def _send_optimization_report(self, results: Dict):
        """Send SNS notification with optimization results"""
        subject = f"CloudWise Auto-Optimization Report - {currency(results['total_savings'])} saved"
        
        message = f"""
CloudWise Auto-Optimization Report
===================================

Timestamp: {results['timestamp']}
Total Actions: {len(results['actions_taken'])}
Total Monthly Savings: {currency(results['total_savings'])}

Actions Taken:
"""
        
        for action in results['actions_taken']:
            status_label = "SUCCESS" if action['status'] == 'success' else "FAILED"
            message += f"\n{status_label}: {action['action']} - {action['resource_id']} "
            if action['status'] == 'success':
                message += f"({currency(action.get('savings', 0))}/month saved)"
            else:
                message += f"(Error: {action.get('error', 'unknown')})"
        
        message += "\n\n---\nCloudWise Automated Cost Optimization"
        
        send_sns_notification(self.sns_topic_arn, subject, message)


def lambda_handler(event, context):
    """AWS Lambda entry point"""
    try:
        log("Lambda function invoked")
        
        # Run analysis
        analyzer = CloudWiseAnalyzer()
        analysis_results = analyzer.analyze_all()
        
        # Run optimizations
        optimizer = AutoOptimizer(dry_run=False)
        optimization_results = optimizer.optimize_all(analysis_results)
        
        return {
            'statusCode': 200,
            'body': {
                'message': 'CloudWise optimization complete',
                'savings': optimization_results['total_savings'],
                'actions': len(optimization_results['actions_taken'])
            }
        }
        
    except Exception as e:
        log(f"Lambda execution failed: {str(e)}", "error")
        return {
            'statusCode': 500,
            'body': {
                'error': str(e)
            }
        }


if __name__ == '__main__':
    analyzer = CloudWiseAnalyzer()
    results = analyzer.analyze_all()
    
    # Read dry run flag from environment
    dry_run_env = os.getenv('DRY_RUN', 'true').lower() == 'true'
    optimizer = AutoOptimizer(dry_run=dry_run_env)
    
    optimization_results = optimizer.optimize_all(results)
    
    print("\n" + "="*80)
    print("CLOUDWISE AUTO-OPTIMIZATION SUMMARY")
    print("="*80)
    print(f"Dry Run: {optimization_results['dry_run']}")
    print(f"Actions Taken: {len(optimization_results['actions_taken'])}")
    print(f"Total Savings: {currency(optimization_results['total_savings'])}")
    print("="*80 + "\n")

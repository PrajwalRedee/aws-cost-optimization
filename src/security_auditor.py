"""
CloudWise Security Auditor
Security compliance checks for AWS resources
"""

import os
import sys
from typing import Dict, List, Any
from botocore.exceptions import ClientError

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.utils import log, get_aws_client, retry_on_throttle


class SecurityAuditor:
    """Security compliance and best practices auditor"""
    
    def __init__(self, region: str = None):
        self.region = region or os.getenv('AWS_REGION', 'us-east-1')
        self.ec2 = get_aws_client('ec2', self.region)
        self.s3 = get_aws_client('s3', self.region)
        self.iam = get_aws_client('iam', 'us-east-1')  # IAM is global
        
        log("Security Auditor initialized")
    
    def audit_all(self) -> Dict[str, Any]:
        """Run all security audits"""
        log("Starting security audit...")
        
        results = {
            'public_s3_buckets': self.check_public_s3_buckets(),
            'unencrypted_ebs': self.check_unencrypted_ebs_volumes(),
            'unencrypted_snapshots': self.check_unencrypted_snapshots(),
            'iam_users_no_mfa': self.check_iam_users_without_mfa(),
            'security_groups_open': self.check_open_security_groups(),
            'unused_iam_access_keys': self.check_unused_access_keys()
        }
        
        total_issues = sum(r.get('count', 0) for r in results.values() if isinstance(r, dict))
        
        log(f"Security audit complete. Found {total_issues} issues", 
            "warning" if total_issues > 0 else "success")
        
        return results
    
    @retry_on_throttle()
    def check_public_s3_buckets(self) -> Dict[str, Any]:
        """Find publicly accessible S3 buckets"""
        log("Checking S3 buckets for public access...")
        
        try:
            s3 = get_aws_client('s3')
            buckets = s3.list_buckets()
            
            public_buckets = []
            
            for bucket in buckets['Buckets']:
                bucket_name = bucket['Name']
                
                try:
                    # Check bucket ACL
                    acl = s3.get_bucket_acl(Bucket=bucket_name)
                    for grant in acl['Grants']:
                        grantee = grant.get('Grantee', {})
                        if grantee.get('Type') == 'Group' and 'AllUsers' in grantee.get('URI', ''):
                            public_buckets.append({
                                'bucket_name': bucket_name,
                                'reason': 'Public ACL grants',
                                'severity': 'CRITICAL',
                                'recommendation': 'Remove public ACL grants'
                            })
                            break
                    
                    # Check public access block
                    try:
                        block_config = s3.get_public_access_block(Bucket=bucket_name)
                        config = block_config['PublicAccessBlockConfiguration']
                        
                        if not all([
                            config.get('BlockPublicAcls', False),
                            config.get('BlockPublicPolicy', False),
                            config.get('IgnorePublicAcls', False),
                            config.get('RestrictPublicBuckets', False)
                        ]):
                            if bucket_name not in [b['bucket_name'] for b in public_buckets]:
                                public_buckets.append({
                                    'bucket_name': bucket_name,
                                    'reason': 'Public access not fully blocked',
                                    'severity': 'HIGH',
                                    'recommendation': 'Enable all public access blocks'
                                })
                    except ClientError:
                        pass  # No public access block configured
                        
                except ClientError as e:
                    if 'AccessDenied' not in str(e):
                        log(f"Error checking bucket {bucket_name}: {str(e)}", "warning")
            
            result = {
                'count': len(public_buckets),
                'buckets': public_buckets,
                'severity': 'CRITICAL' if len(public_buckets) > 0 else 'OK'
            }
            
            log(f"Found {len(public_buckets)} public S3 buckets", 
                "error" if len(public_buckets) > 0 else "success")
            
            return result
            
        except ClientError as e:
            log(f"Error checking S3 buckets: {str(e)}", "error")
            return {'error': str(e)}
    
    @retry_on_throttle()
    def check_unencrypted_ebs_volumes(self) -> Dict[str, Any]:
        """Find unencrypted EBS volumes"""
        log("Checking EBS volumes for encryption...")
        
        try:
            volumes = self.ec2.describe_volumes()
            
            unencrypted = []
            
            for vol in volumes['Volumes']:
                if not vol.get('Encrypted', False):
                    attachments = vol.get('Attachments', [])
                    attached_to = attachments[0]['InstanceId'] if attachments else 'None'
                    
                    unencrypted.append({
                        'volume_id': vol['VolumeId'],
                        'size_gb': vol['Size'],
                        'state': vol['State'],
                        'attached_to': attached_to,
                        'severity': 'HIGH',
                        'recommendation': 'Enable encryption or migrate to encrypted volume'
                    })
            
            result = {
                'count': len(unencrypted),
                'volumes': unencrypted,
                'severity': 'HIGH' if len(unencrypted) > 0 else 'OK'
            }
            
            log(f"Found {len(unencrypted)} unencrypted EBS volumes",
                "warning" if len(unencrypted) > 0 else "success")
            
            return result
            
        except ClientError as e:
            log(f"Error checking EBS encryption: {str(e)}", "error")
            return {'error': str(e)}
    
    @retry_on_throttle()
    def check_unencrypted_snapshots(self) -> Dict[str, Any]:
        """Find unencrypted EBS snapshots"""
        log("Checking EBS snapshots for encryption...")
        
        try:
            snapshots = self.ec2.describe_snapshots(OwnerIds=['self'])
            
            unencrypted = []
            
            for snap in snapshots['Snapshots']:
                if not snap.get('Encrypted', False):
                    unencrypted.append({
                        'snapshot_id': snap['SnapshotId'],
                        'size_gb': snap['VolumeSize'],
                        'description': snap.get('Description', 'N/A'),
                        'severity': 'MEDIUM',
                        'recommendation': 'Copy to encrypted snapshot'
                    })
            
            result = {
                'count': len(unencrypted),
                'snapshots': unencrypted[:50],  # Limit to 50
                'severity': 'MEDIUM' if len(unencrypted) > 0 else 'OK'
            }
            
            log(f"Found {len(unencrypted)} unencrypted snapshots",
                "warning" if len(unencrypted) > 0 else "success")
            
            return result
            
        except ClientError as e:
            log(f"Error checking snapshot encryption: {str(e)}", "error")
            return {'error': str(e)}
    
    @retry_on_throttle()
    def check_iam_users_without_mfa(self) -> Dict[str, Any]:
        """Find IAM users without MFA enabled"""
        log("Checking IAM users for MFA...")
        
        try:
            users = self.iam.list_users()
            
            no_mfa_users = []
            
            for user in users['Users']:
                username = user['UserName']
                
                # Check MFA devices
                mfa_devices = self.iam.list_mfa_devices(UserName=username)
                
                if not mfa_devices['MFADevices']:
                    # Check if user has console access
                    try:
                        login_profile = self.iam.get_login_profile(UserName=username)
                        has_console = True
                    except ClientError:
                        has_console = False
                    
                    if has_console:
                        no_mfa_users.append({
                            'username': username,
                            'created': user['CreateDate'].isoformat(),
                            'severity': 'HIGH',
                            'recommendation': 'Enable MFA for console access'
                        })
            
            result = {
                'count': len(no_mfa_users),
                'users': no_mfa_users,
                'severity': 'HIGH' if len(no_mfa_users) > 0 else 'OK'
            }
            
            log(f"Found {len(no_mfa_users)} IAM users without MFA",
                "warning" if len(no_mfa_users) > 0 else "success")
            
            return result
            
        except ClientError as e:
            log(f"Error checking IAM MFA: {str(e)}", "error")
            return {'error': str(e)}
    
    @retry_on_throttle()
    def check_open_security_groups(self) -> Dict[str, Any]:
        """Find security groups with open (0.0.0.0/0) rules"""
        log("Checking security groups for open access...")
        
        try:
            security_groups = self.ec2.describe_security_groups()
            
            open_groups = []
            
            for sg in security_groups['SecurityGroups']:
                sg_id = sg['GroupId']
                sg_name = sg['GroupName']
                
                # Skip default VPC security groups
                if sg_name == 'default':
                    continue
                
                open_rules = []
                
                for rule in sg.get('IpPermissions', []):
                    for ip_range in rule.get('IpRanges', []):
                        if ip_range.get('CidrIp') == '0.0.0.0/0':
                            from_port = rule.get('FromPort', 'ALL')
                            to_port = rule.get('ToPort', 'ALL')
                            protocol = rule.get('IpProtocol', 'ALL')
                            
                            # Critical ports
                            critical_ports = [22, 3389, 3306, 5432, 27017, 6379]
                            is_critical = from_port in critical_ports or to_port in critical_ports
                            
                            open_rules.append({
                                'from_port': from_port,
                                'to_port': to_port,
                                'protocol': protocol,
                                'severity': 'CRITICAL' if is_critical else 'HIGH'
                            })
                
                if open_rules:
                    open_groups.append({
                        'group_id': sg_id,
                        'group_name': sg_name,
                        'open_rules': open_rules,
                        'vpc_id': sg.get('VpcId', 'N/A'),
                        'recommendation': 'Restrict to specific IP ranges'
                    })
            
            result = {
                'count': len(open_groups),
                'security_groups': open_groups,
                'severity': 'CRITICAL' if len(open_groups) > 0 else 'OK'
            }
            
            log(f"Found {len(open_groups)} security groups with open access",
                "error" if len(open_groups) > 0 else "success")
            
            return result
            
        except ClientError as e:
            log(f"Error checking security groups: {str(e)}", "error")
            return {'error': str(e)}
    
    @retry_on_throttle()
    def check_unused_access_keys(self) -> Dict[str, Any]:
        """Find IAM access keys not used in 90+ days"""
        log("Checking for unused IAM access keys...")
        
        try:
            from datetime import datetime, timedelta
            
            users = self.iam.list_users()
            unused_keys = []
            threshold_days = 90
            
            for user in users['Users']:
                username = user['UserName']
                
                # Get access keys
                keys = self.iam.list_access_keys(UserName=username)
                
                for key in keys['AccessKeyMetadata']:
                    key_id = key['AccessKeyId']
                    
                    # Get last used date
                    try:
                        last_used = self.iam.get_access_key_last_used(AccessKeyId=key_id)
                        last_used_date = last_used.get('AccessKeyLastUsed', {}).get('LastUsedDate')
                        
                        if last_used_date:
                            days_since_use = (datetime.now(last_used_date.tzinfo) - last_used_date).days
                            
                            if days_since_use > threshold_days:
                                unused_keys.append({
                                    'username': username,
                                    'access_key_id': key_id,
                                    'days_since_use': days_since_use,
                                    'created': key['CreateDate'].isoformat(),
                                    'status': key['Status'],
                                    'severity': 'MEDIUM',
                                    'recommendation': 'Deactivate or delete unused key'
                                })
                        else:
                            # Never used
                            days_since_creation = (datetime.now(key['CreateDate'].tzinfo) - key['CreateDate']).days
                            if days_since_creation > threshold_days:
                                unused_keys.append({
                                    'username': username,
                                    'access_key_id': key_id,
                                    'days_since_use': 'Never used',
                                    'created': key['CreateDate'].isoformat(),
                                    'status': key['Status'],
                                    'severity': 'HIGH',
                                    'recommendation': 'Delete never-used key'
                                })
                    except ClientError:
                        pass
            
            result = {
                'count': len(unused_keys),
                'keys': unused_keys,
                'severity': 'MEDIUM' if len(unused_keys) > 0 else 'OK'
            }
            
            log(f"Found {len(unused_keys)} unused IAM access keys",
                "warning" if len(unused_keys) > 0 else "success")
            
            return result
            
        except ClientError as e:
            log(f"Error checking access keys: {str(e)}", "error")
            return {'error': str(e)}


if __name__ == '__main__':
    auditor = SecurityAuditor()
    results = auditor.audit_all()
    
    print("\n" + "="*80)
    print("CLOUDWISE SECURITY AUDIT SUMMARY")
    print("="*80)
    
    for check_name, check_results in results.items():
        if isinstance(check_results, dict) and 'count' in check_results:
            severity = check_results.get('severity', 'UNKNOWN')
            count = check_results['count']
            print(f"{check_name}: {count} issues ({severity})")
    
    print("="*80 + "\n")

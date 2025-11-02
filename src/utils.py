"""
CloudWise Utility Functions
Logging, formatting, AWS helpers, and common utilities
"""

import os
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from functools import wraps
import time
from rich.console import Console
from rich.table import Table
import boto3
from botocore.exceptions import ClientError

# Rich console for formatted output
console = Console()

# Configure logging
logging.basicConfig(
    level=os.getenv('LOG_LEVEL', 'INFO'),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.getenv('LOG_FILE', 'cloudwise.log')),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger('cloudwise')


def log(message: str, level: str = "info"):
    """Enhanced logging with rich console output (emoji-free)"""
    if level == "info":
        console.print(f"[bold blue]{message}[/bold blue]")
        logger.info(message)
    elif level == "success":
        console.print(f"[bold green]{message}[/bold green]")
        logger.info(message)
    elif level == "warning":
        console.print(f"[bold yellow]{message}[/bold yellow]")
        logger.warning(message)
    elif level == "error":
        console.print(f"[bold red]{message}[/bold red]")
        logger.error(message)
    elif level == "critical":
        console.print(f"[bold red]{message}[/bold red]")
        logger.critical(message)


def currency(amount: float, symbol: str = "$") -> str:
    """Format currency with proper symbol and decimals"""
    return f"{symbol}{amount:,.2f}"


def percentage(value: float) -> str:
    """Format percentage with 2 decimal places"""
    return f"{value:.2f}%"


def human_readable_size(size_bytes: int) -> str:
    """Convert bytes to human readable format"""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} PB"


def get_date_range(days: int = 30) -> tuple:
    """Get start and end date for cost analysis"""
    end_date = datetime.utcnow().date()
    start_date = end_date - timedelta(days=days)
    return start_date, end_date


def retry_on_throttle(max_retries: int = 3, backoff: float = 2.0):
    """Decorator to retry AWS API calls on throttling"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            retries = 0
            while retries < max_retries:
                try:
                    return func(*args, **kwargs)
                except ClientError as e:
                    if e.response['Error']['Code'] == 'ThrottlingException':
                        retries += 1
                        wait_time = backoff ** retries
                        log(f"Throttled. Retrying in {wait_time}s... ({retries}/{max_retries})", "warning")
                        time.sleep(wait_time)
                    else:
                        raise
            raise Exception(f"Max retries ({max_retries}) exceeded")
        return wrapper
    return decorator


def get_aws_client(service: str, region: str = None):
    """Get boto3 client with error handling"""
    try:
        region = region or os.getenv('AWS_REGION', 'us-east-1')
        return boto3.client(service, region_name=region)
    except Exception as e:
        log(f"Failed to create {service} client: {str(e)}", "error")
        raise


def get_resource_tags(client, resource_id: str, resource_type: str = "instance") -> Dict[str, str]:
    """Get tags for AWS resource"""
    try:
        if resource_type == "instance":
            response = client.describe_tags(
                Filters=[{'Name': 'resource-id', 'Values': [resource_id]}]
            )
            return {tag['Key']: tag['Value'] for tag in response.get('Tags', [])}
        return {}
    except ClientError as e:
        log(f"Failed to get tags for {resource_id}: {str(e)}", "warning")
        return {}


def validate_required_tags(tags: Dict[str, str], required_tags: List[str]) -> List[str]:
    """Check if resource has all required tags"""
    missing_tags = [tag for tag in required_tags if tag not in tags]
    return missing_tags


def calculate_monthly_cost(hourly_cost: float) -> float:
    """Calculate estimated monthly cost from hourly rate"""
    hours_per_month = 730  # Average hours in a month
    return hourly_cost * hours_per_month


def get_instance_pricing(instance_type: str, region: str = "us-east-1") -> float:
    """Get on-demand pricing for EC2 instance type"""
    pricing_map = {
        't2.micro': 0.0116,
        't2.small': 0.023,
        't2.medium': 0.046,
        't2.large': 0.093,
        't3.micro': 0.0104,
        't3.small': 0.0208,
        't3.medium': 0.0416,
        't3.large': 0.0832,
        'm5.large': 0.096,
        'm5.xlarge': 0.192,
        'm5.2xlarge': 0.384,
        'c5.large': 0.085,
        'c5.xlarge': 0.17,
    }
    return pricing_map.get(instance_type, 0.10)  # Default to $0.10/hr if unknown


def create_rich_table(title: str, columns: List[str], rows: List[List[str]]) -> Table:
    """Create a rich formatted table"""
    table = Table(title=title, show_header=True, header_style="bold magenta")
    
    for column in columns:
        table.add_column(column, style="cyan", no_wrap=False)
    
    for row in rows:
        table.add_row(*[str(cell) for cell in row])
    
    return table


def send_sns_notification(topic_arn: str, subject: str, message: str):
    """Send SNS notification"""
    try:
        sns = get_aws_client('sns')
        response = sns.publish(
            TopicArn=topic_arn,
            Subject=subject,
            Message=message
        )
        log(f"SNS notification sent: {subject}", "success")
        return response
    except ClientError as e:
        log(f"Failed to send SNS: {str(e)}", "error")
        return None


def validate_aws_credentials() -> bool:
    """Validate AWS credentials are configured"""
    try:
        sts = get_aws_client('sts')
        response = sts.get_caller_identity()
        log(f"AWS credentials valid for account: {response['Account']}", "success")
        return True
    except Exception as e:
        log(f"AWS credentials invalid: {str(e)}", "error")
        return False


def get_account_id() -> str:
    """Get current AWS account ID"""
    try:
        sts = get_aws_client('sts')
        return sts.get_caller_identity()['Account']
    except Exception as e:
        log(f"Failed to get account ID: {str(e)}", "error")
        return "unknown"


def format_timestamp(dt: datetime) -> str:
    """Format datetime to readable string"""
    return dt.strftime('%Y-%m-%d %H:%M:%S UTC')


def chunk_list(lst: List, chunk_size: int) -> List[List]:
    """Split list into chunks for batch processing"""
    return [lst[i:i + chunk_size] for i in range(0, len(lst), chunk_size)]


class AWSResourceCache:
    """Simple cache for AWS API responses"""
    def __init__(self, ttl_seconds: int = 3600):
        self.cache = {}
        self.ttl = ttl_seconds
    
    def get(self, key: str) -> Optional[Any]:
        if key in self.cache:
            value, timestamp = self.cache[key]
            if time.time() - timestamp < self.ttl:
                return value
            del self.cache[key]
        return None
    
    def set(self, key: str, value: Any):
        self.cache[key] = (value, time.time())
    
    def clear(self):
        self.cache.clear()


# Global cache instance
resource_cache = AWSResourceCache(
    ttl_seconds=int(os.getenv('CACHE_TTL_SECONDS', 3600))
)

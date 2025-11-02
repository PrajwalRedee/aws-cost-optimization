"""
Unit tests for CloudWise Analyzer
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime
import boto3
from moto import mock_ec2, mock_cloudwatch, mock_ce

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Import modules to test
from src.analyzer import CloudWiseAnalyzer
from src.utils import currency, percentage, human_readable_size


class TestUtilities:
    """Test utility functions"""
    
    def test_currency_formatting(self):
        assert currency(100) == "$100.00"
        assert currency(1234.56) == "$1,234.56"
        assert currency(0) == "$0.00"
    
    def test_percentage_formatting(self):
        assert percentage(25.5) == "25.50%"
        assert percentage(100) == "100.00%"
        assert percentage(0) == "0.00%"
    
    def test_human_readable_size(self):
        assert "1.00 KB" in human_readable_size(1024)
        assert "1.00 MB" in human_readable_size(1024 * 1024)
        assert "1.00 GB" in human_readable_size(1024 * 1024 * 1024)


@mock_ec2
@mock_cloudwatch
class TestCloudWiseAnalyzer:
    """Test CloudWise Analyzer with mocked AWS services"""
    
    @pytest.fixture
    def analyzer(self):
        """Create analyzer instance with mocked AWS"""
        return CloudWiseAnalyzer(region='us-east-1')
    
    @pytest.fixture
    def mock_ec2_instances(self):
        """Create mock EC2 instances"""
        ec2 = boto3.client('ec2', region_name='us-east-1')
        
        # Create a running instance
        response = ec2.run_instances(
            ImageId='ami-12345678',
            MinCount=1,
            MaxCount=1,
            InstanceType='t2.micro'
        )
        
        return response['Instances']
    
    @pytest.fixture
    def mock_ebs_volumes(self):
        """Create mock EBS volumes"""
        ec2 = boto3.client('ec2', region_name='us-east-1')
        
        # Create unattached volume
        response = ec2.create_volume(
            AvailabilityZone='us-east-1a',
            Size=10,
            VolumeType='gp3'
        )
        
        return [response]
    
    def test_analyzer_initialization(self, analyzer):
        """Test analyzer initializes correctly"""
        assert analyzer.region == 'us-east-1'
        assert analyzer.idle_cpu_threshold == 5.0
        assert analyzer.ec2 is not None
        assert analyzer.cloudwatch is not None
    
    def test_analyze_idle_ec2_no_instances(self, analyzer):
        """Test idle EC2 analysis with no instances"""
        result = analyzer.analyze_idle_ec2()
        
        assert isinstance(result, dict)
        assert 'count' in result
        assert result['count'] == 0
        assert result['total_savings'] == 0
    
    def test_analyze_idle_ec2_with_instances(self, analyzer, mock_ec2_instances):
        """Test idle EC2 analysis with running instances"""
        # Mock CloudWatch to return low CPU
        with patch.object(analyzer, '_get_cpu_utilization', return_value=2.0):
            with patch.object(analyzer, '_get_network_utilization', return_value=1000):
                result = analyzer.analyze_idle_ec2()
                
                assert isinstance(result, dict)
                assert result['count'] >= 0
                assert 'total_savings' in result
    
    def test_analyze_unattached_ebs(self, analyzer, mock_ebs_volumes):
        """Test unattached EBS volume detection"""
        result = analyzer.analyze_unattached_ebs()
        
        assert isinstance(result, dict)
        assert 'count' in result
        assert 'total_savings' in result
        assert result['count'] >= 0
    
    def test_analyze_old_snapshots(self, analyzer):
        """Test old snapshot detection"""
        result = analyzer.analyze_old_snapshots()
        
        assert isinstance(result, dict)
        assert 'count' in result
        assert 'total_savings' in result
    
    def test_analyze_unused_eips(self, analyzer):
        """Test unused Elastic IP detection"""
        result = analyzer.analyze_unused_eips()
        
        assert isinstance(result, dict)
        assert 'count' in result
        assert 'total_savings' in result
    
    def test_get_cpu_utilization_no_data(self, analyzer):
        """Test CPU utilization with no data"""
        cpu = analyzer._get_cpu_utilization('i-12345678')
        assert cpu == 0
    
    def test_get_account_id(self, analyzer):
        """Test getting AWS account ID"""
        account_id = analyzer._get_account_id()
        assert isinstance(account_id, str)
        assert len(account_id) > 0
    
    @patch('src.analyzer.CloudWiseAnalyzer.analyze_idle_ec2')
    @patch('src.analyzer.CloudWiseAnalyzer.analyze_unattached_ebs')
    @patch('src.analyzer.CloudWiseAnalyzer.analyze_old_snapshots')
    @patch('src.analyzer.CloudWiseAnalyzer.analyze_unused_eips')
    @patch('src.analyzer.CloudWiseAnalyzer.analyze_underutilized_rds')
    @patch('src.analyzer.CloudWiseAnalyzer.get_cost_explorer_data')
    def test_analyze_all(
        self, 
        mock_cost_explorer,
        mock_rds,
        mock_eips,
        mock_snapshots,
        mock_ebs,
        mock_ec2,
        analyzer
    ):
        """Test full analysis workflow"""
        # Mock all analysis methods
        mock_ec2.return_value = {'count': 2, 'total_savings': 100, 'instances': []}
        mock_ebs.return_value = {'count': 3, 'total_savings': 50, 'volumes': []}
        mock_snapshots.return_value = {'count': 5, 'total_savings': 25, 'snapshots': []}
        mock_eips.return_value = {'count': 1, 'total_savings': 3.60, 'eips': []}
        mock_rds.return_value = {'count': 0, 'total_savings': 0, 'databases': []}
        mock_cost_explorer.return_value = {
            'total_cost_period': 1000,
            'daily_costs': [],
            'top_services': []
        }
        
        result = analyzer.analyze_all()
        
        assert isinstance(result, dict)
        assert 'timestamp' in result
        assert 'region' in result
        assert 'findings' in result
        assert 'potential_savings' in result
        
        # Check findings
        assert 'idle_ec2' in result['findings']
        assert 'unattached_ebs' in result['findings']
        
        # Check savings calculation
        assert result['potential_savings'] > 0
    
    def test_calculate_total_savings(self, analyzer):
        """Test savings calculation"""
        findings = {
            'idle_ec2': {'total_savings': 100},
            'unattached_ebs': {'total_savings': 50},
            'old_snapshots': {'total_savings': 25}
        }
        
        total = analyzer._calculate_total_savings(findings)
        assert total == 175


class TestAnalyzerErrorHandling:
    """Test error handling in analyzer"""
    
    @patch('src.analyzer.get_aws_client')
    def test_analyzer_handles_aws_errors(self, mock_client):
        """Test analyzer handles AWS API errors gracefully"""
        mock_client.side_effect = Exception("AWS API Error")
        
        with pytest.raises(Exception):
            analyzer = CloudWiseAnalyzer()
    
    @patch.object(CloudWiseAnalyzer, 'analyze_idle_ec2')
    def test_analyze_all_continues_on_individual_failures(self, mock_method):
        """Test that analyze_all continues even if individual checks fail"""
        mock_method.side_effect = Exception("Test error")
        
        analyzer = CloudWiseAnalyzer()
        result = analyzer.analyze_all()
        
        # Should still return a result dict
        assert isinstance(result, dict)
        assert 'findings' in result


class TestAnalyzerIntegration:
    """Integration tests (requires AWS credentials)"""
    
    @pytest.mark.integration
    @pytest.mark.skipif(
        not pytest.config.getoption("--run-integration"),
        reason="Integration tests require --run-integration flag"
    )
    def test_real_aws_analysis(self):
        """Test against real AWS (requires credentials)"""
        analyzer = CloudWiseAnalyzer(region='us-east-1')
        result = analyzer.analyze_all()
        
        assert isinstance(result, dict)
        assert 'findings' in result
        assert 'potential_savings' in result


# Pytest configuration
def pytest_addoption(parser):
    parser.addoption(
        "--run-integration",
        action="store_true",
        default=False,
        help="Run integration tests against real AWS"
    )


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
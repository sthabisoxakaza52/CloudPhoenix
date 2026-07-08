import unittest
from unittest.mock import patch, MagicMock
import os
import json

from monitor.engine import load_config, check_and_remediate_all, lambda_handler
from monitor.checkers.ec2_state_checker import EC2StateChecker
from monitor.alerts.sns_client import AlertManager

class TestCloudPhoenix(unittest.TestCase):
    def setUp(self):
        self.config = {
            "aws_region": "us-east-1",
            "alerting": {
                "sns_topic_arn": "arn:aws:sns:us-east-1:123456789012:CloudPhoenix-Alerts"
            },
            "resources_to_monitor": [
                {
                    "type": "ec2",
                    "id": "i-0abcd1234efgh5678",
                    "expected_state": "running"
                }
            ]
        }

    @patch('monitor.alerts.sns_client.boto3.client')
    def test_alert_manager_send_alert_success(self, mock_boto_client):
        # Setup mock SNS client
        mock_sns = MagicMock()
        mock_sns.publish.return_value = {"MessageId": "12345"}
        mock_boto_client.return_value = mock_sns

        alert_mgr = AlertManager(self.config)
        result = alert_mgr.send_alert("Subject", "Message")
        
        self.assertTrue(result)
        mock_sns.publish.assert_called_once_with(
            TopicArn="arn:aws:sns:us-east-1:123456789012:CloudPhoenix-Alerts",
            Subject="Subject",
            Message="Message"
        )

    @patch('monitor.alerts.sns_client.boto3.client')
    def test_alert_manager_send_alert_no_arn(self, mock_boto_client):
        mock_sns = MagicMock()
        mock_boto_client.return_value = mock_sns

        # Empty config or no topic ARN
        config_no_arn = {"aws_region": "us-east-1", "alerting": {}}
        alert_mgr = AlertManager(config_no_arn)
        result = alert_mgr.send_alert("Subject", "Message")
        
        self.assertFalse(result)
        mock_sns.publish.assert_not_called()

    @patch('monitor.checkers.ec2_state_checker.boto3.client')
    def test_ec2_checker_check_healthy(self, mock_boto_client):
        mock_ec2 = MagicMock()
        mock_ec2.describe_instances.return_value = {
            "Reservations": [{
                "Instances": [{"State": {"Name": "running"}}]
            }]
        }
        mock_boto_client.return_value = mock_ec2

        checker = EC2StateChecker(self.config)
        resource = self.config["resources_to_monitor"][0]
        self.assertTrue(checker.check(resource))

    @patch('monitor.checkers.ec2_state_checker.boto3.client')
    def test_ec2_checker_check_unhealthy(self, mock_boto_client):
        mock_ec2 = MagicMock()
        mock_ec2.describe_instances.return_value = {
            "Reservations": [{
                "Instances": [{"State": {"Name": "stopped"}}]
            }]
        }
        mock_boto_client.return_value = mock_ec2

        checker = EC2StateChecker(self.config)
        resource = self.config["resources_to_monitor"][0]
        self.assertFalse(checker.check(resource))

    @patch('monitor.checkers.ec2_state_checker.boto3.client')
    def test_ec2_checker_remediate(self, mock_boto_client):
        mock_ec2 = MagicMock()
        mock_ec2.start_instances.return_value = {}
        mock_boto_client.return_value = mock_ec2

        checker = EC2StateChecker(self.config)
        resource = self.config["resources_to_monitor"][0]
        self.assertTrue(checker.remediate(resource))
        mock_ec2.start_instances.assert_called_once_with(
            InstanceIds=["i-0abcd1234efgh5678"]
        )

    @patch('monitor.engine.AlertManager')
    @patch('monitor.engine.EC2StateChecker')
    def test_check_and_remediate_all_healthy(self, mock_checker_class, mock_alert_mgr_class):
        mock_checker = MagicMock()
        mock_checker.check.return_value = True  # Healthy
        mock_checker_class.return_value = mock_checker

        mock_alert_mgr = MagicMock()
        mock_alert_mgr_class.return_value = mock_alert_mgr

        check_and_remediate_all(self.config)

        mock_checker.check.assert_called_once()
        mock_checker.remediate.assert_not_called()
        mock_alert_mgr.send_alert.assert_not_called()

    @patch('monitor.engine.AlertManager')
    @patch('monitor.engine.EC2StateChecker')
    def test_check_and_remediate_all_unhealthy_remediation_success(self, mock_checker_class, mock_alert_mgr_class):
        mock_checker = MagicMock()
        mock_checker.check.return_value = False  # Unhealthy
        mock_checker.remediate.return_value = True  # Remediation success
        mock_checker_class.return_value = mock_checker

        mock_alert_mgr = MagicMock()
        mock_alert_mgr_class.return_value = mock_alert_mgr

        check_and_remediate_all(self.config)

        mock_checker.check.assert_called_once()
        mock_checker.remediate.assert_called_once()
        self.assertEqual(mock_alert_mgr.send_alert.call_count, 2)

    @patch('monitor.engine.load_config')
    @patch('monitor.engine.AlertManager')
    @patch('monitor.engine.EC2StateChecker')
    def test_lambda_handler_unhealthy_event(self, mock_checker_class, mock_alert_mgr_class, mock_load_config):
        mock_load_config.return_value = self.config
        
        mock_checker = MagicMock()
        mock_checker.remediate.return_value = True
        mock_checker_class.return_value = mock_checker

        mock_alert_mgr = MagicMock()
        mock_alert_mgr_class.return_value = mock_alert_mgr

        event = {
            "detail": {
                "instance-id": "i-0abcd1234efgh5678",
                "state": "stopped"
            }
        }
        
        response = lambda_handler(event, None)
        self.assertEqual(response["statusCode"], 200)
        mock_checker.remediate.assert_called_once()
        self.assertEqual(mock_alert_mgr.send_alert.call_count, 2)

if __name__ == '__main__':
    unittest.main()

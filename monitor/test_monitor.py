import unittest
from unittest.mock import patch, MagicMock
import os
import json
import subprocess

from monitor.engine import load_config, check_and_remediate_all, lambda_handler, validate_config, summarize_resource_health, resolve_config_path, smoke_check, terraform_smoke_check, build_alert_context, should_remediate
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

    def test_validate_config_requires_region_and_resources(self):
        with self.assertRaises(ValueError):
            validate_config({"resources_to_monitor": []})

        with self.assertRaises(ValueError):
            validate_config({"aws_region": "us-east-1", "resources_to_monitor": [{"type": "ec2"}]})

    @patch.dict(os.environ, {"CLOUDPHOENIX_AWS_REGION": "us-west-2", "CLOUDPHOENIX_ENVIRONMENT": "prod"}, clear=False)
    def test_load_config_uses_environment_overrides(self):
        with open("tmp_monitor_config.yaml", "w", encoding="utf-8") as handle:
            handle.write("aws_region: us-east-1\nresources_to_monitor:\n  - type: ec2\n    id: i-123\n    expected_state: running\n")

        try:
            loaded = load_config("tmp_monitor_config.yaml")
            self.assertEqual(loaded["aws_region"], "us-west-2")
            self.assertEqual(loaded["environment"], "prod")
        finally:
            os.remove("tmp_monitor_config.yaml")

    def test_resolve_config_path_prefers_environment_file(self):
        config_dir = os.path.join(os.getcwd(), "tmp_config_dir")
        os.makedirs(config_dir, exist_ok=True)
        base_path = os.path.join(config_dir, "monitor-config.yaml")
        prod_path = os.path.join(config_dir, "monitor-config.prod.yaml")

        with open(base_path, "w", encoding="utf-8") as handle:
            handle.write("aws_region: us-east-1\nresources_to_monitor: []\n")
        with open(prod_path, "w", encoding="utf-8") as handle:
            handle.write("aws_region: us-west-2\nresources_to_monitor:\n  - type: ec2\n    id: i-prod\n    expected_state: running\n")

        try:
            self.assertEqual(resolve_config_path(base_path, "prod"), prod_path)
            self.assertEqual(resolve_config_path(base_path, "staging"), base_path)
        finally:
            os.remove(base_path)
            os.remove(prod_path)
            os.rmdir(config_dir)

    def test_smoke_check_validates_config(self):
        config = {
            "aws_region": "us-east-1",
            "resources_to_monitor": [{"type": "ec2", "id": "i-123", "expected_state": "running"}]
        }
        self.assertTrue(smoke_check(config))

        with self.assertRaises(ValueError):
            smoke_check({"aws_region": "us-east-1", "resources_to_monitor": []})

    @patch("monitor.engine.subprocess.run")
    @patch("monitor.engine.shutil.which", return_value="terraform")
    def test_terraform_smoke_check_runs_init_and_validate(self, _mock_which, mock_run):
        with self.assertRaises(FileNotFoundError):
            terraform_smoke_check("missing_dir")

        mock_run.return_value = subprocess.CompletedProcess([], 0, stdout="Success", stderr="")
        result = terraform_smoke_check("terraform")

        self.assertTrue(result)
        self.assertEqual(mock_run.call_count, 2)
        self.assertEqual(mock_run.call_args_list[0].args[0][1], "init")
        self.assertEqual(mock_run.call_args_list[1].args[0][1], "validate")

    def test_build_alert_context_includes_environment_and_state(self):
        context = build_alert_context(
            {"type": "ec2", "id": "i-123", "expected_state": "running"},
            actual_state="stopped",
            environment="prod",
        )

        self.assertEqual(context["resource_id"], "i-123")
        self.assertEqual(context["environment"], "prod")
        self.assertEqual(context["actual_state"], "stopped")
        self.assertEqual(context["expected_state"], "running")

    def test_should_remediate_respects_cooldown(self):
        config = {"aws_region": "us-east-1", "resources_to_monitor": [{"type": "ec2", "id": "i-123", "expected_state": "running"}]}
        resource = config["resources_to_monitor"][0]

        self.assertTrue(should_remediate(config, resource))
        self.assertFalse(should_remediate(config, resource, cooldown_seconds=300))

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

    @patch('monitor.engine.AlertManager')
    @patch('monitor.engine.EC2StateChecker')
    def test_check_and_remediate_all_deduplicates_repeat_unhealthy_state(self, mock_checker_class, mock_alert_mgr_class):
        mock_checker = MagicMock()
        mock_checker.check.return_value = False
        mock_checker.remediate.return_value = True
        mock_checker_class.return_value = mock_checker

        mock_alert_mgr = MagicMock()
        mock_alert_mgr_class.return_value = mock_alert_mgr

        check_and_remediate_all(self.config)
        check_and_remediate_all(self.config)

        self.assertEqual(mock_checker.remediate.call_count, 1)
        self.assertEqual(mock_alert_mgr.send_alert.call_count, 2)

    @patch('monitor.engine.EC2StateChecker')
    def test_summarize_resource_health(self, mock_checker_class):
        mock_checker = MagicMock()
        mock_checker.check.side_effect = [True, False]
        mock_checker_class.return_value = mock_checker

        summary = summarize_resource_health({
            "aws_region": "us-east-1",
            "resources_to_monitor": [
                {"type": "ec2", "id": "i-1", "expected_state": "running"},
                {"type": "ec2", "id": "i-2", "expected_state": "running"}
            ]
        })

        self.assertEqual(len(summary), 2)
        self.assertTrue(summary[0]["healthy"])
        self.assertFalse(summary[1]["healthy"])
        self.assertEqual(summary[0]["resource_id"], "i-1")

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

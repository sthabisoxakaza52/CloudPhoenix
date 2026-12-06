import boto3
from botocore.config import Config
from typing import Dict, Any

class AlertManager:
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.region = config.get("aws_region", "us-east-1")
        alerting_config = config.get("alerting", {})
        self.topic_arn = alerting_config.get("sns_topic_arn")
        retry_config = Config(retries={"max_attempts": 3, "mode": "standard"})
        self.client = boto3.client("sns", region_name=self.region, config=retry_config)

    def send_alert(self, subject: str, message: str) -> bool:
        if not self.topic_arn:
            print("Alert not sent: No SNS topic ARN configured.")
            return False
            
        try:
            response = self.client.publish(
                TopicArn=self.topic_arn,
                Subject=subject,
                Message=message
            )
            print(f"Alert sent successfully. Message ID: {response.get('MessageId')}")
            return True
        except Exception as e:
            print(f"Failed to send alert via SNS: {e}")
            return False

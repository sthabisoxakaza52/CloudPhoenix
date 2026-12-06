import boto3
from botocore.config import Config
from typing import Dict, Any
from .base_checker import BaseChecker

class EC2StateChecker(BaseChecker):
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.region = config.get("aws_region", "us-east-1")
        retry_config = Config(retries={"max_attempts": 3, "mode": "standard"})
        self.client = boto3.client("ec2", region_name=self.region, config=retry_config)

    def check(self, resource: Dict[str, Any]) -> bool:
        instance_id = resource.get("id")
        expected_state = resource.get("expected_state", "running")

        if not instance_id:
            print("Instance id is missing from resource definition.")
            return False
        
        try:
            response = self.client.describe_instances(InstanceIds=[instance_id])
            reservations = response.get("Reservations", [])
            if not reservations:
                print(f"Instance {instance_id} not found.")
                return False
                
            instances = reservations[0].get("Instances", [])
            if not instances:
                print(f"Instance {instance_id} not found.")
                return False
                
            state = instances[0].get("State", {}).get("Name")
            print(f"Instance {instance_id} is in state: {state}")
            return state == expected_state
        except Exception as e:
            print(f"Error checking EC2 state for {instance_id}: {e}")
            return False

    def remediate(self, resource: Dict[str, Any]) -> bool:
        instance_id = resource.get("id")
        if not instance_id:
            print("Cannot remediate instance without an id.")
            return False

        print(f"Attempting remediation for EC2 instance {instance_id}: Starting instance...")
        try:
            self.client.start_instances(InstanceIds=[instance_id])
            return True
        except Exception as e:
            print(f"Failed to start instance {instance_id}: {e}")
            return False

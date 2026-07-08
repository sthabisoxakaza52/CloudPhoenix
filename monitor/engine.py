import yaml
import json
import os
from typing import Dict, Any
from checkers.ec2_state_checker import EC2StateChecker
from alerts.sns_client import AlertManager

def load_config(config_path: str) -> Dict[str, Any]:
    try:
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    except Exception as e:
        print(f"Error loading configuration from {config_path}: {e}")
        return {}

def lambda_handler(event, context):
    print("Received event: " + json.dumps(event))
    
    # In a deployed Lambda, files are typically at the root of the task.
    # We resolve the path relative to this script.
    config_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'config', 'monitor-config.yaml')
    
    # Fallback to local config path if running locally
    if not os.path.exists(config_path):
         config_path = os.path.join(os.environ.get("LAMBDA_TASK_ROOT", "."), 'monitor-config.yaml')
         
    config = load_config(config_path)
    
    alert_manager = AlertManager(config)
    ec2_checker = EC2StateChecker(config)
    
    # Parse EventBridge payload
    detail = event.get("detail", {})
    instance_id = detail.get("instance-id")
    new_state = detail.get("state")
    
    if not instance_id or not new_state:
        print("Invalid event payload: missing instance-id or state.")
        return {"statusCode": 400, "body": "Invalid event payload"}
        
    print(f"Detected state change for {instance_id} to {new_state}")
    
    # Check if this instance is in our monitoring list
    resources = config.get("resources_to_monitor", [])
    monitored_resource = next((r for r in resources if r.get("id") == instance_id and r.get("type") == "ec2"), None)
    
    if not monitored_resource:
        print(f"Instance {instance_id} is not in the configured monitoring list. Ignoring.")
        return {"statusCode": 200, "body": "Resource not monitored"}
        
    expected_state = monitored_resource.get("expected_state", "running")
    
    if new_state != expected_state:
        print(f"Instance {instance_id} entered unexpected state: {new_state}. Expected: {expected_state}.")
        
        # We don't need to describe_instances again, we know it's stopped/unhealthy
        alert_manager.send_alert(
            subject=f"CloudPhoenix Alert: EC2 {instance_id} Unexpected State",
            message=f"The EC2 instance {instance_id} transitioned to '{new_state}', but is expected to be '{expected_state}'. Attempting remediation."
        )
        
        remediation_success = ec2_checker.remediate(monitored_resource)
        if remediation_success:
            alert_manager.send_alert(
                subject=f"CloudPhoenix Remediation: EC2 {instance_id}",
                message=f"Remediation was successfully triggered for {instance_id}. The instance start command was issued."
            )
        else:
            alert_manager.send_alert(
                subject=f"CloudPhoenix Remediation Failed: EC2 {instance_id}",
                message=f"Failed to issue start command for {instance_id}."
            )
            
    return {"statusCode": 200, "body": "Event processed successfully"}

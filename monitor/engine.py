import yaml
import json
import os
import time
import logging
import shutil
import subprocess
from typing import Dict, Any
from .checkers.ec2_state_checker import EC2StateChecker
from .alerts.sns_client import AlertManager

logger = logging.getLogger("cloudphoenix")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="%(message)s")


def _structured_log(level: str, event: str, **context: Any) -> None:
    payload = {"event": event, **context}
    getattr(logger, level.lower(), logger.info)(json.dumps(payload, default=str))


def _resource_dedupe_key(resource: Dict[str, Any]) -> str:
    return f"{resource.get('type', 'unknown')}:{resource.get('id', 'unknown')}"


def build_alert_context(resource: Dict[str, Any], actual_state: str = None, environment: str = None) -> Dict[str, Any]:
    """Return a consistent alert payload with resource and environment metadata."""
    context = {
        "resource_type": resource.get("type"),
        "resource_id": resource.get("id"),
        "expected_state": resource.get("expected_state", "running"),
    }
    if actual_state is not None:
        context["actual_state"] = actual_state
    if environment is not None:
        context["environment"] = environment
    return context


def should_remediate(config: Dict[str, Any], resource: Dict[str, Any], cooldown_seconds: int = 300) -> bool:
    """True when a resource is eligible for remediation after its cooldown period has expired."""
    state = config.setdefault("_cloudphoenix_state", {})
    key = _resource_dedupe_key(resource)
    now = time.time()
    last_attempt = state.get(f"{key}:last_remediation")
    if last_attempt and now - last_attempt < cooldown_seconds:
        return False
    state[f"{key}:last_remediation"] = now
    return True


def _is_duplicate_action(config: Dict[str, Any], resource: Dict[str, Any], window_seconds: int = 300) -> bool:
    if "_cloudphoenix_state" not in config:
        config["_cloudphoenix_state"] = {}

    key = _resource_dedupe_key(resource)
    now = time.time()
    state = config["_cloudphoenix_state"]
    last_seen = state.get(f"{key}:last_alert")
    if last_seen and now - last_seen < window_seconds:
        return True
    state[f"{key}:last_alert"] = now
    return False


def validate_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """Validate the monitor configuration before any AWS action is attempted."""
    if not isinstance(config, dict):
        raise ValueError("Config must be a dictionary.")

    aws_region = config.get("aws_region")
    if not aws_region or not isinstance(aws_region, str):
        raise ValueError("Config requires a valid 'aws_region' value.")

    resources = config.get("resources_to_monitor")
    if not isinstance(resources, list) or not resources:
        raise ValueError("Config requires at least one resource in 'resources_to_monitor'.")

    for index, resource in enumerate(resources):
        if not isinstance(resource, dict):
            raise ValueError(f"Resource at index {index} must be a dictionary.")

        resource_type = resource.get("type")
        resource_id = resource.get("id")
        if not resource_type or not isinstance(resource_type, str):
            raise ValueError(f"Resource at index {index} is missing a valid 'type'.")
        if not resource_id or not isinstance(resource_id, str):
            raise ValueError(f"Resource at index {index} is missing a valid 'id'.")

    polling_interval = config.get("polling_interval")
    if polling_interval is not None and (not isinstance(polling_interval, (int, float)) or polling_interval <= 0):
        raise ValueError("'polling_interval' must be a positive number when provided.")

    return config


def _apply_environment_overrides(config: Dict[str, Any]) -> Dict[str, Any]:
    """Allow environment-specific overrides without changing the YAML source."""
    if not isinstance(config, dict):
        return config

    env_region = os.environ.get("CLOUDPHOENIX_AWS_REGION")
    if env_region:
        config["aws_region"] = env_region

    env_name = os.environ.get("CLOUDPHOENIX_ENVIRONMENT")
    if env_name:
        config["environment"] = env_name

    env_topic_arn = os.environ.get("CLOUDPHOENIX_SNS_TOPIC_ARN")
    if env_topic_arn:
        alerting = config.setdefault("alerting", {})
        if isinstance(alerting, dict):
            alerting["sns_topic_arn"] = env_topic_arn

    return config


def resolve_config_path(config_path: str, environment: str = None) -> str:
    """Return the best matching config file for the requested environment."""
    if not config_path or not os.path.exists(config_path):
        return config_path

    directory = os.path.dirname(config_path)
    file_name = os.path.basename(config_path)
    base_name, ext = os.path.splitext(file_name)

    if environment:
        env_path = os.path.join(directory, f"{base_name}.{environment}{ext}")
        if os.path.exists(env_path):
            return env_path

    return config_path


def load_config(config_path: str) -> Dict[str, Any]:
    resolved_path = resolve_config_path(
        config_path, os.environ.get("CLOUDPHOENIX_ENVIRONMENT")
    )
    try:
        with open(resolved_path, encoding="utf-8") as config_file:
            config = yaml.safe_load(config_file) or {}
    except (OSError, yaml.YAMLError) as error:
        raise ValueError(f"Could not load configuration from {resolved_path}: {error}") from error

    return validate_config(_apply_environment_overrides(config))


def summarize_resource_health(config: Dict[str, Any]) -> list:
    """Return a machine-readable health summary for all configured resources."""
    validate_config(config)
    checker = EC2StateChecker(config)
    summary = []

    for resource in config.get("resources_to_monitor", []):
        resource_type = resource.get("type")
        resource_id = resource.get("id")
        expected_state = resource.get("expected_state", "running")

        if resource_type == "ec2":
            healthy = checker.check(resource)
            summary.append({
                "resource_type": resource_type,
                "resource_id": resource_id,
                "expected_state": expected_state,
                "healthy": healthy,
                "status": "healthy" if healthy else "unhealthy",
            })
        else:
            summary.append({
                "resource_type": resource_type,
                "resource_id": resource_id,
                "expected_state": expected_state,
                "healthy": None,
                "status": "unsupported",
            })

    return summary


def smoke_check(config: Dict[str, Any]) -> bool:
    """Validate that the monitor setup is deployment-safe and internally consistent."""
    validated = validate_config(config)
    if not isinstance(validated.get("resources_to_monitor"), list) or not validated["resources_to_monitor"]:
        raise ValueError("Smoke check failed: no resources configured.")
    if not validated.get("aws_region"):
        raise ValueError("Smoke check failed: aws_region is missing.")
    return True


def terraform_smoke_check(terraform_dir: str) -> bool:
    """Check that the Terraform directory exists and that the configuration parses cleanly."""
    if not terraform_dir or not os.path.isdir(terraform_dir):
        raise FileNotFoundError(f"Terraform directory not found: {terraform_dir}")

    terraform_executable = shutil.which("terraform")
    if not terraform_executable:
        raise FileNotFoundError("Terraform CLI is not installed or not on PATH.")

    init_result = subprocess.run(
        [terraform_executable, "init", "-backend=false", "-input=false"],
        cwd=terraform_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    if init_result.returncode != 0:
        raise ValueError(f"Terraform init failed: {init_result.stderr or init_result.stdout}")

    validate_result = subprocess.run(
        [terraform_executable, "validate", "-no-color"],
        cwd=terraform_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    if validate_result.returncode != 0:
        raise ValueError(f"Terraform validation failed: {validate_result.stderr or validate_result.stdout}")

    return True


def check_and_remediate_all(config: Dict[str, Any]) -> None:
    """
    Check the health of all configured resources and attempt remediation
    for any that are unhealthy or not in their expected state.
    """
    validate_config(config)
    alert_manager = AlertManager(config)
    ec2_checker = EC2StateChecker(config)
    
    resources = config.get("resources_to_monitor", [])
    _structured_log("info", "monitor.start", resource_count=len(resources))
    print(f"Starting health check for {len(resources)} configured resource(s)...")
    
    for resource in resources:
        resource_type = resource.get("type")
        resource_id = resource.get("id")
        expected_state = resource.get("expected_state", "running")
        
        if resource_type == "ec2":
            _structured_log("info", "ec2.check.start", resource_id=resource_id, expected_state=expected_state)
            print(f"Checking state of EC2 instance {resource_id}...")
            is_healthy = ec2_checker.check(resource)
            if not is_healthy:
                if _is_duplicate_action(config, resource):
                    _structured_log("warning", "ec2.duplicate_unhealthy", resource_id=resource_id, expected_state=expected_state)
                    print(f"Duplicate unhealthy state for {resource_id}; skipping alert and remediation within the dedupe window.")
                    continue

                _structured_log(
                    "warning",
                    "ec2.unhealthy",
                    resource_id=resource_id,
                    expected_state=expected_state,
                    environment=config.get("environment", "unknown"),
                    actual_state="unknown"
                )
                print(f"EC2 instance {resource_id} is unhealthy (expected: {expected_state}). Triggering alert & remediation...")
                alert_context = build_alert_context(
                    resource,
                    actual_state="unknown",
                    environment=config.get("environment", "unknown"),
                )
                alert_manager.send_alert(
                    subject=f"CloudPhoenix Alert: EC2 {resource_id} Unexpected State",
                    message=(
                        "The EC2 instance is not in the expected state. "
                        + json.dumps(alert_context, default=str)
                    )
                )
                
                if expected_state != "running":
                    _structured_log(
                        "warning",
                        "ec2.remediation.skipped",
                        resource_id=resource_id,
                        reason="automatic remediation only starts instances",
                    )
                    alert_manager.send_alert(
                        subject=f"CloudPhoenix Remediation Skipped: EC2 {resource_id}",
                        message=(
                            f"Instance {resource_id} is not in its expected state, but automatic "
                            "remediation only supports the expected state 'running'."
                        ),
                    )
                elif should_remediate(config, resource):
                    remediation_success = ec2_checker.remediate(resource)
                    log_context = {"resource_id": resource_id, **alert_context}
                    if remediation_success:
                        _structured_log("info", "ec2.remediation.success", **log_context)
                        alert_manager.send_alert(
                            subject=f"CloudPhoenix Remediation: EC2 {resource_id}",
                            message=f"Remediation was successfully triggered for {resource_id}. {json.dumps(alert_context, default=str)}"
                        )
                    else:
                        _structured_log("error", "ec2.remediation.failed", **log_context)
                        alert_manager.send_alert(
                            subject=f"CloudPhoenix Remediation Failed: EC2 {resource_id}",
                            message=f"Failed to issue start command for {resource_id}. {json.dumps(alert_context, default=str)}"
                        )
                else:
                    log_context = {"resource_id": resource_id, **alert_context}
                    _structured_log("warning", "ec2.remediation.cooldown", **log_context)
                    alert_manager.send_alert(
                        subject=f"CloudPhoenix Remediation Deferred: EC2 {resource_id}",
                        message=f"Remediation for {resource_id} is deferred because the cooldown window is still active. {json.dumps(alert_context, default=str)}"
                    )
            else:
                _structured_log("info", "ec2.check.healthy", resource_id=resource_id, expected_state=expected_state)
                print(f"EC2 instance {resource_id} is healthy (state: {expected_state}).")
        else:
            _structured_log("warning", "resource.unsupported", resource_id=resource_id, resource_type=resource_type)
            print(f"Unsupported resource type: {resource_type}")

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
        
        alert_manager.send_alert(
            subject=f"CloudPhoenix Alert: EC2 {instance_id} Unexpected State",
            message=f"The EC2 instance {instance_id} transitioned to '{new_state}', but is expected to be '{expected_state}'. Attempting remediation."
        )
        
        if expected_state != "running":
            return {
                "statusCode": 200,
                "body": "Alert sent; automatic remediation only supports running instances",
            }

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

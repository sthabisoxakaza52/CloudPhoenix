# CloudPhoenix

CloudPhoenix is an AWS infrastructure monitoring and self-healing platform.
It provisions infrastructure in Terraform and runs a Python monitor that checks EC2 state, sends alerts, and can trigger remediation when a resource becomes unhealthy.

## Features

- Defines AWS monitoring infrastructure with Terraform
- Watches EC2 instances for unexpected state changes
- Publishes alerts through SNS
- Can start an unhealthy EC2 instance when its expected state is `running`
- Supports local and environment-based configuration override patterns

## Key directories

- `config/`: runtime config files and examples
- `terraform/`: AWS infrastructure definition and Lambda packaging
- `monitor/`: Python monitoring logic, alerting, and orchestration
- `docs/`: project and architecture notes
- `logs/`: execution logs and runtime output

## Configuration

Use the example file as your starting point:

```bash
cp config/monitor-config.example.yaml config/monitor-config.yaml
```

You can also support environment-specific config files such as:

- `config/monitor-config.prod.yaml`
- `config/monitor-config.staging.yaml`

The loader will prefer the environment-specific file when the `CLOUDPHOENIX_ENVIRONMENT` variable is set.

## Environment variables

The monitor supports these overrides:

- `CLOUDPHOENIX_AWS_REGION`
- `CLOUDPHOENIX_ENVIRONMENT`
- `CLOUDPHOENIX_SNS_TOPIC_ARN`

## Quick start

1. Create and activate a Python environment.
2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Copy the example config and set the right AWS values:

   ```bash
   cp config/monitor-config.example.yaml config/monitor-config.yaml
   ```

4. Review and update the resource list and alert topic in the config file.
5. Build the Lambda source package using the config you want Lambda to load:

   ```bash
   python scripts/package_lambda.py --config config/monitor-config.yaml
   ```

6. Review the Terraform configuration and deploy it from `terraform/` with your chosen variables (including `alert_email`).
7. Run the monitor:

   ```bash
   python -m monitor.cli --config config/monitor-config.yaml check
   ```

8. Check current health status:

   ```bash
   python -m monitor.cli --config config/monitor-config.yaml status
   ```

9. Run the monitoring loop:

   ```bash
   python -m monitor.cli --config config/monitor-config.yaml run --interval 60
   ```

## Current limitations

- EC2 is the only supported resource type, and automatic remediation only starts instances.
- Build a fresh Lambda package after changing monitor code, dependencies, or configuration.
- Terraform provisions the monitor, alert topic, and event trigger. It does not create the EC2 instances being monitored.
- The example configuration contains placeholder values and must be updated before use.

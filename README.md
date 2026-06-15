# CloudPhoenix

CloudPhoenix is a monitoring and self-healing orchestration platform for AWS infrastructure.
It combines Terraform-based provisioning with a Python runtime that checks resource health and triggers remediation.

## What this project does

- Defines AWS infrastructure for compute, alerting, and automation.
- Provides a local Python monitoring engine for runtime health checks.
- Integrates SNS alerts with self-healing remediation logic.
- Keeps configuration, code, and documentation clearly separated.

## Key directories

- `config/`: Global runtime settings such as AWS region and polling interval.
- `terraform/`: AWS infrastructure code and Lambda packaging.
- `monitor/`: Python orchestration, alerting, and checker logic.
- `docs/`: Architecture and project documentation.
- `logs/`: Local console and execution logs.

## Quick start

1. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

2. Review `config/monitor-config.yaml` and set your AWS region and polling values.
3. Deploy the infrastructure from `terraform/`.
4. Run the monitor CLI to start health checking and alerting.

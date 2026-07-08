# CloudPhoenix Architecture

CloudPhoenix uses a layered architecture to manage AWS resources, monitor health and drive remediation.
The design separates infrastructure provisioning, runtime configuration, monitoring logic and alert integration.

## Architecture Overview

- `terraform/`: Builds AWS resources and packages the remediation Lambda.
- `monitor/`: Runs local health checks, orchestrates alerting, and performs remediation.
- `monitor/alerts/`: Sends alerts through SNS and validates notification flow.
- `monitor/checkers/`: Encapsulates health rules used to verify resource state.

## System flow

1. Terraform provisions core AWS resources such as EC2, EventBridge, and SNS.
2. The local monitor engine reads configuration from `config/monitor-config.yaml`.
3. Checkers evaluate EC2 state and other infrastructure health conditions.
4. When an issue is detected, alerts are sent through SNS.
5. The monitor engine triggers remediation (e.g. restarting the EC2 instance) to restore the infrastructure baseline.

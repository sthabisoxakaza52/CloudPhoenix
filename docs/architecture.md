# CloudPhoenix Architecture

CloudPhoenix uses a layered architecture to manage AWS resources, monitor health and drive remediation.
The design separates infrastructure provisioning, runtime configuration, monitoring logic and alert integration.

## Architecture Overview

- `terraform/`: Builds AWS resources and packages the remediation Lambda.
- `monitor/`: Runs local health checks and orchestrates alerting.
- `monitor/alerts/`: Sends alerts through SNS and validates notification flow.
- `monitor/checkers/`: Encapsulates health rules used to verify resource state.
- `terraform/lambda/self_heal.py`: Remediation function invoked when a health issue is detected.

## System flow

1. Terraform provisions core AWS resources such as EC2, EventBridge, and SNS.
2. The local monitor engine reads configuration from `config/monitor-config.yaml`.
3. Checkers evaluate EC2 state and other infrastructure health conditions.
4. When an issue is detected, alerts are sent through SNS.
5. The self-heal Lambda can be triggered to restore the infrastructure baseline.

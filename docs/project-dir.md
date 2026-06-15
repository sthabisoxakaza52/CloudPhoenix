# CloudPhoenix Project Layout

CloudPhoenix is a monitoring and self-healing orchestration project for AWS infrastructure.
It combines Terraform-based provisioning with Python-driven local monitoring, alerting and remediation.

## Project Structure

cloudphoenix/
├── config/
│   └── monitor-config.yaml       # Global settings (AWS region, polling interval, etc.)
├── docs/
│   ├── architecture.md           # System architecture and workflow documentation
│   └── project-dir.md            # This directory structure documentation
├── logs/                         # Local folder for runtime logs and console output
├── terraform/                    # Infrastructure provisioning layer
│   ├── main.tf                   # Core AWS resources (EC2, EventBridge, SNS)
│   ├── variables.tf              # Terraform input variables
│   ├── outputs.tf                # Terraform outputs (EC2 instance ID, SNS ARN)
│   └── lambda/
│       └── self_heal.py          # Python remediation code packaged by Terraform
├── monitor/                      # Main Python orchestration package
│   ├── __init__.py               # Package marker
│   ├── cli.py                    # Command-line interface definitions
│   ├── engine.py                 # Monitoring engine and health loop
│   ├── alerts/                   # Alert integration layer
│   │   ├── __init__.py           # Package marker
│   │   └── sns_client.py         # Boto3 SNS alert integration
│   └── checkers/                 # Health verification logic
│       ├── __init__.py           # Package marker
│       ├── base_checker.py       # Base class for health checker implementations
│       └── ec2_state_checker.py  # Checks EC2 instance state
├── .gitignore                    # Ignore rules for Python and Terraform artifacts
├── README.md                     # Project overview and getting started guide
└── requirements.txt              # Python dependencies

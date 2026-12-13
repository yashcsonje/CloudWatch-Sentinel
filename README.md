# CloudWatch Sentinel

## AWS serverless incident correlation and notification prototype

CloudWatch Sentinel is an educational AWS prototype that converts structured application logs into grouped incidents. It classifies errors, correlates related failures across services, stores incident state, detects recovery, and sends email notifications through Amazon SNS.

The project is designed to demonstrate practical AWS serverless services with a small, cost-conscious workload. It is not intended to replace Amazon CloudWatch or to be used as a production incident-management platform.

## Problem statement

CloudWatch is excellent for collecting logs, searching log data, creating alarms, and sending alarm actions. However, raw application logs can still create noisy operational workflows:

- The same failure may appear many times across different services.
- Individual log events do not automatically represent one business incident.
- Teams need a durable incident state such as open, ongoing, or recovered.
- Repeated alerts can create notification fatigue.
- Investigators need a concise summary of the category, severity, affected services, dependency, and likely cause.

The problem addressed by this project is:

> How can a small serverless application transform repeated structured CloudWatch log events into deduplicated, explainable, recoverable incidents with a simple investigation dashboard and email notification?

## Solution

CloudWatch Sentinel adds an incident-intelligence layer after CloudWatch Logs:

1. Receive structured JSON application logs in CloudWatch Logs.
2. Forward log events through a CloudWatch Logs subscription filter.
3. Classify each event as a timeout, permission error, throttling error, connectivity error, resource error, or application error.
4. Create an incident fingerprint from the category, error type, and dependency.
5. Group matching events into one incident instead of sending one alert per log line.
6. Store incident state and processed event IDs in DynamoDB.
7. Add new and recovery notifications to a DynamoDB outbox.
8. Publish pending notifications to Amazon SNS.
9. Periodically evaluate whether incidents have recovered.
10. Display incidents from DynamoDB in the Streamlit dashboard.

## Architecture

```mermaid
flowchart TB
    subgraph INGESTION["Incident ingestion and correlation"]
        A["Application JSON<br/>logs"] --> B["CloudWatch Logs"]
        B -->|"subscription filter"| C["Incident Processor<br/>Lambda"]
        C --> D["Classifier"]
        D --> E["Fingerprint and<br/>correlation"]
        E -->|"writes incident"| F[("DynamoDB:<br/>Incident Table")]
        C -->|"writes processed event"| G[("DynamoDB:<br/>Processed Events")]
        C -->|"writes notification"| H[("DynamoDB:<br/>Notification Outbox")]
    end

    subgraph SCHEDULED["Scheduled recovery and notification"]
        I["EventBridge schedules<br/>every 5 minutes"]
        J["Recovery Evaluator<br/>Lambda"]
        K["Notification Dispatcher<br/>Lambda"]
        L["Amazon SNS Topic"]
        M["Confirmed email subscribers"]

        I -->|"scheduled trigger"| J
        I -->|"scheduled trigger"| K
        K -->|"reads pending notifications"| H
        K --> L --> M
    end

    J -->|"reads logs"| B
    J -->|"updates incidents"| F
    J -->|"writes recovery notification"| H

    F -->|"reads incidents"| N["Streamlit Dashboard"]
    H -->|"reads notification status"| N
```

## Fingerprinting and noise reduction

A fingerprint is the stable identity of an incident type. The prototype uses:

```text
category:error_type:dependency
```

Examples:

```text
TIMEOUT:timeouterror:dynamodb
PERMISSION:accessdeniedexception:paymentapi
APPLICATION_ERROR:databaseconnectionerror:orderservice
```

The service name is not the main grouping key. This allows related failures from multiple services to be correlated when they share the same error and dependency.

For example, 100 DynamoDB timeout events from `OrderService` and `InventoryService` can become one incident with:

- Event count: 100
- Affected services: `OrderService`, `InventoryService`
- One new-incident notification instead of 100 notifications

## What is different from Amazon CloudWatch?

CloudWatch Sentinel is not a replacement for CloudWatch. It uses CloudWatch Logs as its input and adds custom incident state and correlation behavior.

| Capability | Amazon CloudWatch | CloudWatch Sentinel |
|---|---|---|
| Log collection and storage | CloudWatch Logs log groups and streams | Uses CloudWatch Logs as the input source |
| Log search and analysis | Logs Insights queries, fields, and dashboards | Converts selected log events into incidents |
| Error detection | Metric filters, alarms, Logs Insights, and Application Signals | Rule-based classification of structured error events |
| Error grouping | Possible through queries, metrics, and configured alarms | Fingerprint-based grouping across services and dependencies |
| Incident state | Alarm states such as OK, ALARM, and INSUFFICIENT_DATA | DynamoDB states such as OPEN, ONGOING, and RECOVERED |
| Recovery | Alarm can return to OK | Scheduled recovery evaluator checks missing incident activity |
| Notification | CloudWatch alarm actions can publish to SNS or invoke Lambda | Custom outbox, deduplication, retry tracking, and SNS publishing |
| Investigation view | CloudWatch console dashboards and Application Signals | Custom Streamlit incident explorer and filters |
| Root-cause guidance | Metrics, traces, logs, and service views | Lightweight rule-based root-cause hints |
| Manual alert | CloudWatch alarm actions and console workflows | Dashboard button can send a selected incident notification |
| Advanced observability | Application Signals, SLOs, traces, and service maps | Not included in this small prototype |

Amazon CloudWatch also has advanced Application Signals features for service health, dependencies, latency, availability, SLOs, and traces. The distinction is that this project implements a small, understandable, log-driven incident workflow for learning and demonstration.

## Highlighted features

- Structured JSON log processing.
- Timeout, permission, throttling, connectivity, resource, and application-error classification.
- Fingerprint-based incident correlation.
- Severity assignment: critical, high, medium, and low.
- Root-cause hints for common error categories.
- DynamoDB incident persistence.
- Processed-event deduplication.
- New-incident and incident-recovered notifications.
- Notification outbox with `PENDING`, `PROCESSING`, `SENT`, and `FAILED` states.
- Scheduled recovery evaluation.
- Streamlit dashboard with local and AWS DynamoDB modes.
- Dashboard filters for status, severity, category, service, and fingerprint.
- Dashboard test-incident and manual-notification controls.
- AWS smoke test and end-to-end test scripts.

## AWS services used

| Service | Purpose |
|---|---|
| Amazon CloudWatch Logs | Receives and stores application logs |
| AWS Lambda | Processes incidents, evaluates recovery, and dispatches notifications |
| Amazon DynamoDB | Stores incident state, processed events, and notification outbox records |
| Amazon SNS | Delivers email notifications |
| Amazon EventBridge | Runs recovery and notification schedules |
| AWS SAM and CloudFormation | Defines and deploys the infrastructure |
| IAM | Controls AWS access |

The project does not require S3 for its core workflow. CloudWatch Logs forwards matching events directly to the processor Lambda through a subscription filter.

## Free-tier and cost scope

This project is designed for a small demonstration workload using serverless services and free-tier or low-volume usage where eligible. It does not guarantee that AWS usage is always free. AWS pricing, free-tier eligibility, account age, region, data volume, and retention settings can affect cost.

To control cost:

- Use a small test log group.
- Keep log retention short for experiments.
- Avoid sending large volumes of test logs.
- Avoid repeatedly clicking manual notification buttons.
- Delete the CloudFormation stack and unused resources when finished learning.
- Never commit AWS credentials to GitHub.

## Technology stack

- Python 3.12
- AWS Lambda
- AWS SAM and CloudFormation
- Amazon CloudWatch Logs
- Amazon DynamoDB
- Amazon SNS
- Amazon EventBridge
- AWS IAM
- GitHub Actions
- GitHub OIDC for keyless AWS deployment authentication
- Boto3
- Streamlit
- pytest and moto
- Ruff
- PowerShell scripts for AWS testing

## Project structure

```text
cloudwatch-sentinel/
├── dashboard/
│   ├── app.py
│   ├── requirements.txt
│   └── README.md
├── scripts/
│   ├── aws-smoke-test.ps1
│   ├── aws-end-to-end-test.ps1
│   ├── aws-ensure-subscription.ps1
│   └── send-test-alert.ps1
├── src/sentinel/
│   ├── classifier.py
│   ├── correlator.py
│   ├── cloudwatch.py
│   ├── dynamodb_store.py
│   ├── lambda_handler.py
│   ├── notification_dispatcher.py
│   └── recovery_handler.py
├── tests/
├── template.yaml
├── samconfig.toml
├── pyproject.toml
└── README.md
```

The repository also contains local demonstration helpers and tests for learning and validation.

## Prerequisites

- Python 3.12
- AWS CLI
- AWS SAM CLI
- An AWS account
- Git
- PowerShell on Windows
- AWS authentication configured securely

Default project settings:

```text
Region: ap-south-1
Log group: /cloudwatch-sentinel/application
Stack: cloudwatch-sentinel
```

## Local setup

```powershell
git clone https://github.com/yashcsonje/cloudwatch-sentinel.git
cd cloudwatch-sentinel

python -m venv .venv
.venv\Scripts\Activate.ps1

python -m pip install boto3 pytest ruff moto
python -m pip install -r dashboard\requirements.txt
```

Configure AWS using an approved method. For a named profile:

```powershell
$env:AWS_PROFILE = "cloudwatch-sentinel"
aws sts get-caller-identity --region ap-south-1
```

Never put access keys, secret keys, or session tokens in this repository.

## Deploy to AWS

Validate and build:

```powershell
sam validate --lint
sam build
```

Deploy:

```powershell
sam deploy --no-confirm-changeset --no-fail-on-empty-changeset
```

### GitHub Actions OIDC deployment

GitHub OIDC is implemented and used by `.github/workflows/deploy.yml`. The
workflow authenticates to AWS with a short-lived OIDC token and an IAM role,
so long-lived AWS access keys are not stored in GitHub.

The workflow is ready to run after the AWS and GitHub configuration below is
completed. Its deployment trigger is manual: **Actions → Deploy CloudWatch
Sentinel → Run workflow**.

Create an IAM OIDC provider for `https://token.actions.githubusercontent.com`
in AWS, then create an IAM role with a trust policy like this. Replace
`ACCOUNT_ID` with your AWS account ID and adjust the repository or branch if
needed:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::ACCOUNT_ID:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
        },
        "StringLike": {
          "token.actions.githubusercontent.com:sub": "repo:yashcsonje/cloudwatch-sentinel:ref:refs/heads/main"
        }
      }
    }
  ]
}
```

Give that role only the AWS permissions required to build and deploy this SAM
stack. In the GitHub repository, add these **Actions variables** under
**Settings → Secrets and variables → Actions → Variables**:

| Variable | Value |
| --- | --- |
| `AWS_ROLE_ARN` | ARN of the IAM deployment role |
| `AWS_REGION` | AWS region, for example `ap-south-1` |
| `SAM_STACK_NAME` | `cloudwatch-sentinel` |

Then run **Actions → Deploy CloudWatch Sentinel → Run workflow**. The workflow
has `id-token: write` permission and exchanges the short-lived GitHub token for
temporary AWS credentials through the IAM role.

This project does not claim an end-to-end OIDC deployment until the IAM role,
trust policy, AWS permissions, and GitHub variables have been configured for
the target account and repository.

After deployment, confirm the stack:

```powershell
aws cloudformation describe-stacks `
  --stack-name cloudwatch-sentinel `
  --region ap-south-1 `
  --query "Stacks[0].StackStatus" `
  --output text
```

The expected status is:

```text
UPDATE_COMPLETE
```

## Confirm SNS email subscriptions

Subscribe an email address:

```powershell
aws sns subscribe `
  --topic-arn <topic-arn-from-stack-output> `
  --protocol email `
  --notification-endpoint you@example.com `
  --region ap-south-1
```

Open the confirmation email before testing notifications. Email subscriptions must be confirmed before they receive messages.

## Run the dashboard

```powershell
streamlit run dashboard/app.py
```

Open:

```text
http://localhost:8501
```

Select **AWS DynamoDB** to load the deployed incident table. The dashboard supports:

- Incident overview and metrics
- Status, severity, category, service, and fingerprint filters
- Incident explorer
- Lifecycle simulator for local demonstration
- One-click test incident email in AWS mode
- Manual notification for a selected incident

## Test the deployed workflow

Read-only smoke test:

```powershell
.\scripts\aws-smoke-test.ps1
```

End-to-end test:

```powershell
.\scripts\aws-end-to-end-test.ps1
```

The end-to-end test checks the subscription filter, uploads a unique incident, waits for processing, invokes the notification dispatcher, and checks the DynamoDB incident and notification tables.

Quick one-click test alert:

```powershell
.\scripts\send-test-alert.ps1
```

Look for a dispatcher result containing:

```json
"sent": 1
```

Then check the confirmed email inbox and Spam/Junk folder.

## Test suite

```powershell
python -m pytest -v
python -m ruff check .
sam validate --lint
sam build
```

The tests cover classification, fingerprints, correlation, DynamoDB persistence, deduplication, recovery, Lambda processing, and notification dispatch.

## Limitations

This is an educational prototype, not a production-ready incident platform. It currently does not provide:

- Multi-account or multi-region incident management
- Dashboard authentication or role-based access
- Real-time WebSocket updates
- Full raw-log storage inside every incident record
- Automatic remediation
- AI-generated root-cause analysis
- Full distributed tracing or service topology discovery
- Production compliance, on-call escalation, or high-availability guarantees

## Project outcome

The completed prototype demonstrates how AWS serverless services can be combined to build an incident-correlation layer on top of CloudWatch Logs:

```text
Raw logs → classified events → correlated incidents → durable state
        → recovery evaluation → deduplicated SNS notifications → dashboard
```

## Author

**Yash Sonje**

GitHub: https://github.com/yashcsonje

Repository: https://github.com/yashcsonje/cloudwatch-sentinel

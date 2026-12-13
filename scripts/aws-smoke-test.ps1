# Read-only AWS smoke test for CloudWatch Sentinel.

$ErrorActionPreference = "Stop"
$env:AWS_PAGER = ""

function Invoke-Aws {
    param(
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    & aws @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "AWS CLI command failed: aws $($Arguments -join ' ')"
    }
}

$region = (& aws configure get region).Trim()
if ([string]::IsNullOrWhiteSpace($region)) {
    $region = "ap-south-1"
}

Write-Host "CloudWatch Sentinel AWS smoke test"
Write-Host "Region: $region"
Write-Host ""

Write-Host "[1/6] AWS identity"
Invoke-Aws @("sts", "get-caller-identity", "--output", "table")
Write-Host ""

Write-Host "[2/6] CloudFormation stack"
Invoke-Aws @(
    "cloudformation", "describe-stacks",
    "--stack-name", "cloudwatch-sentinel",
    "--region", $region,
    "--query", "Stacks[0].[StackName,StackStatus,LastUpdatedTime]",
    "--output", "table"
)
Write-Host ""

Write-Host "[3/6] CloudWatch log group"
Invoke-Aws @(
    "logs", "describe-log-groups",
    "--log-group-name-prefix", "/cloudwatch-sentinel/application",
    "--region", $region,
    "--query", "logGroups[].[logGroupName,retentionInDays,storedBytes]",
    "--output", "table"
)
Write-Host ""

Write-Host "[4/6] Lambda functions"
Invoke-Aws @(
    "lambda", "list-functions",
    "--region", $region,
    "--query", "Functions[?contains(FunctionName, 'cloudwatch-sentinel')].[FunctionName,State,LastUpdateStatus]",
    "--output", "table"
)
Write-Host ""

Write-Host "[5/6] DynamoDB tables"
Invoke-Aws @(
    "dynamodb", "list-tables",
    "--region", $region,
    "--query", "TableNames[?contains(@, 'cloudwatch-sentinel')]",
    "--output", "table"
)
Write-Host ""

Write-Host "[6/6] SNS topic and subscriptions"
$topicArn = (& aws cloudformation describe-stacks `
    --stack-name cloudwatch-sentinel `
    --region $region `
    --query "Stacks[0].Outputs[?OutputKey=='IncidentTopicArn'].OutputValue | [0]" `
    --output text).Trim()

if ([string]::IsNullOrWhiteSpace($topicArn) -or $topicArn -eq "None") {
    Write-Host "SNS topic ARN was not found in stack outputs."
} else {
    Write-Host "Topic: $topicArn"
    Invoke-Aws @(
        "sns", "list-subscriptions-by-topic",
        "--topic-arn", $topicArn,
        "--region", $region,
        "--query", "Subscriptions[].[Protocol,Endpoint,SubscriptionArn]",
        "--output", "table"
    )
}

Write-Host ""
Write-Host "Smoke test completed. No AWS resources were created or changed."

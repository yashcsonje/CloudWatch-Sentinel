# Ensure the application log group forwards events to the processor Lambda.

$ErrorActionPreference = "Stop"
$env:AWS_PAGER = ""

function Invoke-AwsText {
    param(
        [Parameter(Mandatory = $true)]
        [AllowEmptyString()]
        [string[]]$Arguments
    )

    $result = & aws @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "AWS CLI command failed: aws $($Arguments -join ' ')"
    }
    return ($result -join [Environment]::NewLine)
}

$region = (& aws configure get region).Trim()
if ([string]::IsNullOrWhiteSpace($region)) {
    $region = "ap-south-1"
}

$processorArn = (Invoke-AwsText @(
    "cloudformation", "describe-stacks",
    "--stack-name", "cloudwatch-sentinel",
    "--region", $region,
    "--query", "Stacks[0].Outputs[?OutputKey=='IncidentProcessorArn'].OutputValue | [0]",
    "--output", "text"
)).Trim()

if ([string]::IsNullOrWhiteSpace($processorArn) -or $processorArn -eq "None") {
    throw "IncidentProcessorArn was not found in CloudFormation outputs."
}

Write-Host "Region: $region"
Write-Host "Processor: $processorArn"
Write-Host "Applying subscription filter to /cloudwatch-sentinel/application"

Invoke-AwsText @(
    "logs", "put-subscription-filter",
    "--log-group-name", "/cloudwatch-sentinel/application",
    "--filter-name", "CloudWatchSentinelAllLogs",
    "--filter-pattern", '""',
    "--destination-arn", $processorArn,
    "--region", $region,
    "--output", "json"
)

Write-Host "Subscription filter is configured."

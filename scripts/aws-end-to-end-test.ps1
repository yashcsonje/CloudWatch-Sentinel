# Send sample logs and verify the deployed incident pipeline.

$ErrorActionPreference = "Stop"
$env:AWS_PAGER = ""

function Invoke-AwsText {
    param(
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    $result = & aws @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "AWS CLI command failed: aws $($Arguments -join ' ')"
    }
    return ($result -join [Environment]::NewLine)
}

$configuredRegion = & aws configure get region 2>$null
$region = if ($null -eq $configuredRegion) { "" } else { ($configuredRegion -join "").Trim() }
if ([string]::IsNullOrWhiteSpace($region)) {
    $region = "ap-south-1"
}

Write-Host "CloudWatch Sentinel end-to-end test"
Write-Host "Region: $region"
Write-Host ""

Write-Host "[1/5] Checking the CloudWatch subscription filter"
Invoke-AwsText @(
    "logs", "describe-subscription-filters",
    "--log-group-name", "/cloudwatch-sentinel/application",
    "--region", $region,
    "--query", "subscriptionFilters[*].[filterName,destinationArn,filterPattern]",
    "--output", "table"
)
Write-Host ""

Write-Host "[2/5] Uploading sample timeout and permission logs"
$logStream = "order-service-stream"
$streamCount = Invoke-AwsText @(
    "logs", "describe-log-streams",
    "--log-group-name", "/cloudwatch-sentinel/application",
    "--log-stream-name-prefix", $logStream,
    "--region", $region,
    "--query", "logStreams[?logStreamName=='$logStream'] | length(@)",
    "--output", "text"
)

if ([int]$streamCount -eq 0) {
    Invoke-AwsText @(
        "logs", "create-log-stream",
        "--log-group-name", "/cloudwatch-sentinel/application",
        "--log-stream-name", $logStream,
        "--region", $region,
        "--output", "json"
    )
} else {
    Write-Host "Log stream already exists: $logStream"
}

$now = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
$uniqueErrorType = "EmailEndToEndError-$now"
$sampleEvents = @(
    @{
        timestamp = $now
        message = (@{
            service = "OrderService"
            level = "ERROR"
            message = "DynamoDB request timed out"
            error_type = "TimeoutError"
        } | ConvertTo-Json -Compress)
    }
    @{
        timestamp = $now + 1
        message = (@{
            service = "InventoryService"
            level = "ERROR"
            message = "DynamoDB request timed out"
            error_type = "TimeoutError"
        } | ConvertTo-Json -Compress)
    }
    @{
        timestamp = $now + 2
        message = (@{
            service = "PaymentService"
            level = "ERROR"
            message = "Access denied while accessing payment resource"
            error_type = "AccessDeniedException"
        } | ConvertTo-Json -Compress)
    }
    @{
        timestamp = $now + 3
        message = (@{
            service = "EmailEndToEndService"
            level = "ERROR"
            message = "End-to-end email notification test incident"
            error_type = $uniqueErrorType
            dependency = "DemoService"
        } | ConvertTo-Json -Compress)
    }
)

$eventsFile = Join-Path ([System.IO.Path]::GetTempPath()) "cloudwatch-sentinel-events.json"
$eventsJson = $sampleEvents | ConvertTo-Json -Depth 5 -Compress
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($eventsFile, $eventsJson, $utf8NoBom)

Invoke-AwsText @(
    "logs", "put-log-events",
    "--log-group-name", "/cloudwatch-sentinel/application",
    "--log-stream-name", $logStream,
    "--log-events", "file://$eventsFile",
    "--region", $region,
    "--output", "json"
)
Remove-Item -LiteralPath $eventsFile -Force -ErrorAction SilentlyContinue
Write-Host ""

Write-Host "[3/5] Waiting for CloudWatch and Lambda processing"
Start-Sleep -Seconds 15
Write-Host "Invoking notification dispatcher immediately"
$dispatcherResponseFile = Join-Path ([System.IO.Path]::GetTempPath()) "cloudwatch-sentinel-dispatcher-response.json"
Invoke-AwsText @(
    "lambda", "invoke",
    "--function-name", "cloudwatch-sentinel-notification-dispatcher",
    "--region", $region,
    "--invocation-type", "RequestResponse",
    "--payload", "{}",
    "--cli-binary-format", "raw-in-base64-out",
    $dispatcherResponseFile,
    "--output", "json"
)
Write-Host "Dispatcher response:"
Get-Content -LiteralPath $dispatcherResponseFile
Remove-Item -LiteralPath $dispatcherResponseFile -Force -ErrorAction SilentlyContinue
Write-Host ""

$tableNames = (Invoke-AwsText @(
    "dynamodb", "list-tables",
    "--region", $region,
    "--query", "TableNames[?contains(@, 'cloudwatch-sentinel-')]",
    "--output", "json"
)) | ConvertFrom-Json

$incidentTable = $tableNames | Where-Object { $_ -match "IncidentTable" } | Select-Object -First 1
$outboxTable = $tableNames | Where-Object { $_ -match "NotificationOutboxTable" } | Select-Object -First 1

if (-not $incidentTable -or -not $outboxTable) {
    throw "Could not find the deployed incident or notification table."
}

Write-Host "[4/5] Checking stored incidents"
Invoke-AwsText @(
    "dynamodb", "scan",
    "--table-name", $incidentTable,
    "--region", $region,
    "--select", "COUNT",
    "--output", "table"
)
Write-Host ""

Write-Host "[5/5] Checking notification outbox"
Invoke-AwsText @(
    "dynamodb", "scan",
    "--table-name", $outboxTable,
    "--region", $region,
    "--query", "Items[*].[notification_id.S,status.S,notification_type.S]",
    "--output", "table"
)

Write-Host ""
Write-Host "End-to-end test completed. Check the subscribed email for a new incident alert."

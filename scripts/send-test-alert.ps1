# Send one unique test incident and trigger its email notification.

$ErrorActionPreference = "Stop"
$env:AWS_PAGER = ""

$region = (& aws configure get region 2>$null) -join ""
if ([string]::IsNullOrWhiteSpace($region)) {
    $region = "ap-south-1"
}

$logGroup = "/cloudwatch-sentinel/application"
$logStream = "order-service-stream"
$now = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
$uniqueError = "OneClickEmailTest-$now"

$streamCount = aws logs describe-log-streams `
    --log-group-name $logGroup `
    --log-stream-name-prefix $logStream `
    --region $region `
    --query "logStreams[?logStreamName=='$logStream'] | length(@)" `
    --output text

if ([int]$streamCount -eq 0) {
    aws logs create-log-stream `
        --log-group-name $logGroup `
        --log-stream-name $logStream `
        --region $region | Out-Null
}

$token = aws logs describe-log-streams `
    --log-group-name $logGroup `
    --log-stream-name $logStream `
    --region $region `
    --query "logStreams[0].uploadSequenceToken" `
    --output text

$message = [ordered]@{
    service = "OneClickTestService"
    level = "ERROR"
    message = "One-click incident email test"
    error_type = $uniqueError
    dependency = "DemoService"
} | ConvertTo-Json -Compress

$payload = @(
    [ordered]@{
        timestamp = $now
        message = $message
    }
)

$file = Join-Path $env:TEMP "cloudwatch-sentinel-one-click-alert.json"
$json = ConvertTo-Json -InputObject $payload -Depth 5 -Compress
[System.IO.File]::WriteAllText(
    $file,
    $json,
    (New-Object System.Text.UTF8Encoding($false))
)

$putArguments = @(
    "logs", "put-log-events",
    "--log-group-name", $logGroup,
    "--log-stream-name", $logStream,
    "--log-events", "file://$file",
    "--region", $region,
    "--output", "json"
)
if ($token -and $token -ne "None") {
    $putArguments += @("--sequence-token", $token)
}

& aws @putArguments
if ($LASTEXITCODE -ne 0) {
    throw "Could not upload the test incident."
}

Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue
Write-Host "Incident submitted. Waiting for CloudWatch processing..."
Start-Sleep -Seconds 15

$responseFile = Join-Path $env:TEMP "cloudwatch-sentinel-one-click-dispatch.json"
aws lambda invoke `
    --function-name cloudwatch-sentinel-notification-dispatcher `
    --region $region `
    --invocation-type RequestResponse `
    --payload '{}' `
    --cli-binary-format raw-in-base64-out `
    $responseFile | Out-Null

Write-Host "Dispatcher response:"
Get-Content -LiteralPath $responseFile
Remove-Item -LiteralPath $responseFile -Force -ErrorAction SilentlyContinue
Write-Host "Check both confirmed email inboxes, including Spam/Junk."

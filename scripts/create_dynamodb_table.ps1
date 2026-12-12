param(
    [string]$TableName = "serverless-resume-data",
    [string]$Region = $(if ($env:AWS_REGION) { $env:AWS_REGION } else { "us-east-1" })
)

$ErrorActionPreference = "Stop"

Write-Host "Creating Amazon DynamoDB table '$TableName' in region '$Region'..."

aws dynamodb create-table `
    --table-name $TableName `
    --attribute-definitions AttributeName=pk,AttributeType=S AttributeName=sk,AttributeType=S `
    --key-schema AttributeName=pk,KeyType=HASH AttributeName=sk,KeyType=RANGE `
    --billing-mode PAY_PER_REQUEST `
    --region $Region

Write-Host "Waiting for table '$TableName' to become ACTIVE..."
aws dynamodb wait table-exists --table-name $TableName --region $Region

Write-Host "Enabling point-in-time recovery on '$TableName'..."
aws dynamodb update-continuous-backups `
    --table-name $TableName `
    --point-in-time-recovery-specification PointInTimeRecoveryEnabled=true `
    --region $Region

Write-Host "Table '$TableName' is ready."

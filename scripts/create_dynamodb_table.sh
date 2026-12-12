#!/usr/bin/env bash
set -euo pipefail

TABLE_NAME="${1:-serverless-resume-data}"
REGION="${AWS_REGION:-us-east-1}"

echo "Creating Amazon DynamoDB table '${TABLE_NAME}' in region '${REGION}'..."

aws dynamodb create-table \
  --table-name "${TABLE_NAME}" \
  --attribute-definitions \
    AttributeName=pk,AttributeType=S \
    AttributeName=sk,AttributeType=S \
  --key-schema \
    AttributeName=pk,KeyType=HASH \
    AttributeName=sk,KeyType=RANGE \
  --billing-mode PAY_PER_REQUEST \
  --region "${REGION}"

echo "Waiting for table '${TABLE_NAME}' to become ACTIVE..."
aws dynamodb wait table-exists \
  --table-name "${TABLE_NAME}" \
  --region "${REGION}"

echo "Enabling point-in-time recovery on '${TABLE_NAME}'..."
aws dynamodb update-continuous-backups \
  --table-name "${TABLE_NAME}" \
  --point-in-time-recovery-specification PointInTimeRecoveryEnabled=true \
  --region "${REGION}"

echo "Table '${TABLE_NAME}' is ready."

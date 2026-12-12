# Serverless Resume REST API on AWS

A cloud-native, serverless REST API built with **Amazon API Gateway**, **AWS Lambda (Python 3.12)**, **Amazon DynamoDB**, and **AWS SAM / CloudFormation** to serve structured professional resume data with API key authentication and rate-limited usage plans.

## Architecture

```mermaid
flowchart LR
    Client["API Client (x-api-key header)"] --> APIGW["Amazon API Gateway REST API<br/>(API Key + Usage Plan Throttling)"]
    APIGW --> L1["PersonalFunction<br/>GET /personal"]
    APIGW --> L2["ExperienceFunction<br/>GET /experience, /experience/{id}"]
    APIGW --> L3["EducationFunction<br/>GET /education, /education/{id}"]
    APIGW --> L4["SkillsFunction<br/>GET /skills, /skills/{category}"]
    APIGW --> L5["ResumeFunction<br/>GET /resume, /health"]
    L1 & L2 & L3 & L4 & L5 --> SVC["ResumeService"]
    SVC -->|DATA_SOURCE=dynamodb or auto| DDB[("Amazon DynamoDB<br/>PK: pk, SK: sk")]
    SVC -->|DATA_SOURCE=json or fallback| JSON["src/data/resume.json"]
```

## Project Structure

```text
serverless_resume_api/
├── template.yaml                      # AWS SAM / CloudFormation IaC template
├── samconfig.toml                     # Default AWS SAM deployment configuration
├── requirements.txt                   # Python dependencies
├── pytest.ini                         # Pytest configuration
├── scripts/
│   ├── create_dynamodb_table.sh       # AWS CLI script (Bash) to create DynamoDB table
│   ├── create_dynamodb_table.ps1      # AWS CLI script (PowerShell) to create DynamoDB table
│   └── seed_dynamodb.py               # Populates DynamoDB from src/data/resume.json
├── src/
│   ├── data/
│   │   └── resume.json                # Structured resume JSON dataset
│   ├── handlers/
│   │   ├── base.py                    # Shared Lambda error handling & response wrapper
│   │   ├── personal.py                # GET /personal
│   │   ├── experience.py              # GET /experience, GET /experience/{id}
│   │   ├── education.py               # GET /education, GET /education/{id}
│   │   ├── skills.py                  # GET /skills, GET /skills/{category}
│   │   └── resume.py                  # GET /resume, GET /health
│   ├── http_utils.py                  # API Gateway proxy response & parameter helpers
│   └── resume_service.py              # JSON & DynamoDB (pk/sk) data access service
└── tests/
    ├── fakes.py                       # In-memory DynamoDB simulator for offline testing
    ├── test_lambda_handlers.py        # Lambda handler integration tests (JSON + DynamoDB)
    ├── test_resume_service.py         # Service unit tests & DynamoDB pagination/Decimal tests
    └── test_template.py               # SAM/CloudFormation structure & security tests
```

## REST API Endpoints

All endpoints require the `x-api-key` HTTP header (`ApiKeyRequired: true`).

| Method | Path | Query / Path Parameters | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/personal` | — | Retrieve personal contact info, summary, and links |
| `GET` | `/experience` | `?company=<filter>` | List all work experience entries (optional company substring filter) |
| `GET` | `/experience/{id}` | `{id}` (e.g. `exp-001`) | Retrieve a single work experience entry |
| `GET` | `/education` | `?institution=<filter>` | List education history (optional institution filter) |
| `GET` | `/education/{id}` | `{id}` (e.g. `edu-001`) | Retrieve a single education entry |
| `GET` | `/skills` | `?category=<name>` | List all skill categories or filter by category |
| `GET` | `/skills/{category}` | `{category}` (e.g. `aws_serverless`) | Retrieve skills for a specific category |
| `GET` | `/resume` | — | Retrieve the complete resume document |
| `GET` | `/health` | — | Check service health and active data source configuration |

## Amazon DynamoDB Key Design

The table uses a composite primary key (**Partition Key**: `pk`, **Sort Key**: `sk`) to support single-request section lookups and full-resume queries:

| Partition Key (`pk`) | Sort Key (`sk`) | Access Pattern |
| :--- | :--- | :--- |
| `RESUME#default` | `PERSONAL` | `GetItem` for `GET /personal` |
| `RESUME#default` | `EXPERIENCE#001#exp-001` | `Query` (`begins_with(sk, "EXPERIENCE#")`) for `GET /experience` |
| `RESUME#default` | `EDUCATION#001#edu-001` | `Query` (`begins_with(sk, "EDUCATION#")`) for `GET /education` |
| `RESUME#default` | `SKILLS#aws_serverless` | `GetItem` / `Query` (`begins_with(sk, "SKILLS#")`) for `GET /skills` |
| `RESUME#default` | `CERTIFICATION#001#cert-001` | Included in single-partition `Query` (`pk = :pk`) for `GET /resume` |

### Data Source Modes (`DATA_SOURCE`)

- `auto` *(default)*: Queries DynamoDB when `RESUME_TABLE_NAME` is configured and seeded; seamlessly falls back to `src/data/resume.json` if the table is empty or unconfigured.
- `json`: Reads strictly from `src/data/resume.json`.
- `dynamodb`: Queries strictly from Amazon DynamoDB.

## Deployment Guide

### Option A: Automated Deployment with AWS SAM (Recommended)

1. **Build the SAM application** (packages `src/` including `src/data/resume.json` for all 5 Lambda functions):
   ```bash
   sam build
   ```
2. **Deploy all resources** (API Gateway, Lambda functions, IAM role, DynamoDB table, API Key, Usage Plan):
   ```bash
   sam deploy --guided
   ```
3. **Seed the DynamoDB table** created by the stack (replace `<TableName>` from stack outputs):
   ```bash
   python scripts/seed_dynamodb.py --table-name <TableName> --region us-east-1
   ```

### Option B: Pre-Create DynamoDB via AWS CLI & Reference It

1. **Create the DynamoDB table with AWS CLI**:
   - **Linux / macOS**:
     ```bash
     bash scripts/create_dynamodb_table.sh serverless-resume-data
     ```
   - **Windows PowerShell**:
     ```powershell
     .\scripts\create_dynamodb_table.ps1 -TableName serverless-resume-data -Region us-east-1
     ```
2. **Seed the table**:
   ```bash
   python scripts/seed_dynamodb.py --table-name serverless-resume-data --region us-east-1
   ```
3. **Deploy the SAM stack pointing to the existing table**:
   ```bash
   sam build
   sam deploy --parameter-overrides ExistingDynamoDBTableName=serverless-resume-data DataSource=dynamodb
   ```

## Testing the Deployed API

1. Retrieve the generated API Key value using the `ApiKeyId` stack output:
   ```bash
   aws apigateway get-api-key --api-key <ApiKeyId> --include-value --query "value" --output text
   ```
2. Verify unauthenticated requests are rejected (`403 Forbidden`):
   ```bash
   curl -i https://<api-id>.execute-api.<region>.amazonaws.com/dev/personal
   ```
3. Invoke endpoints with the `x-api-key` header:
   ```bash
   curl -H "x-api-key: <YOUR_API_KEY>" https://<api-id>.execute-api.<region>.amazonaws.com/dev/personal
   curl -H "x-api-key: <YOUR_API_KEY>" https://<api-id>.execute-api.<region>.amazonaws.com/dev/experience
   curl -H "x-api-key: <YOUR_API_KEY>" https://<api-id>.execute-api.<region>.amazonaws.com/dev/education
   curl -H "x-api-key: <YOUR_API_KEY>" https://<api-id>.execute-api.<region>.amazonaws.com/dev/skills/aws_serverless
   ```

The configured **Usage Plan** enforces `10` requests/second steady-state rate limit, `20` burst limit, and `1000` requests/day quota (configurable via stack parameters).

## Local Verification

Run the automated test suite and dry-run DynamoDB item generator locally without AWS credentials:

```bash
pytest -v
python scripts/seed_dynamodb.py --dry-run
```

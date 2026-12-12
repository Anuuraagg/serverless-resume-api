"""Integration tests for all AWS Lambda API Gateway proxy handlers."""

from __future__ import annotations

import json
from typing import Any

import pytest

from handlers import education, experience, personal, resume, skills
from resume_service import ResumeService
from scripts.seed_dynamodb import seed_table
from tests.fakes import FakeDynamoDBTable


def _parse_body(response: dict[str, Any]) -> dict[str, Any]:
    assert "statusCode" in response
    assert response["headers"]["Content-Type"] == "application/json"
    assert response["headers"]["Access-Control-Allow-Origin"] == "*"
    return json.loads(response["body"])


@pytest.fixture(params=["json", "dynamodb"])
def resume_service(request: pytest.FixtureRequest) -> ResumeService:
    mode = request.param
    if mode == "json":
        return ResumeService(data_source="json")

    fake_table = FakeDynamoDBTable()
    seed_table("test-resume-table", table_resource=fake_table)
    return ResumeService(
        table_name="test-resume-table",
        data_source="dynamodb",
        table_resource=fake_table,
    )


def test_personal_handler(resume_service: ResumeService) -> None:
    resp = personal.lambda_handler({"httpMethod": "GET", "path": "/personal"}, service=resume_service)
    assert resp["statusCode"] == 200
    assert resp["headers"]["X-Resume-Source"] == resume_service.data_source
    body = _parse_body(resp)
    assert body["full_name"] == "Alex Morgan"
    assert "email" in body


def test_experience_handler_list_filter_and_by_id(resume_service: ResumeService) -> None:
    resp = experience.lambda_handler({"httpMethod": "GET", "path": "/experience"}, service=resume_service)
    assert resp["statusCode"] == 200
    body = _parse_body(resp)
    assert body["count"] == 3

    filtered = experience.lambda_handler(
        {"queryStringParameters": {"company": "Nimbus"}},
        service=resume_service,
    )
    assert filtered["statusCode"] == 200
    filtered_body = _parse_body(filtered)
    assert filtered_body["count"] == 1
    assert filtered_body["experience"][0]["company"] == "Nimbus Cloud Systems"

    single = experience.lambda_handler(
        {"pathParameters": {"id": "exp-002"}},
        service=resume_service,
    )
    assert single["statusCode"] == 200
    assert _parse_body(single)["id"] == "exp-002"

    missing = experience.lambda_handler(
        {"pathParameters": {"id": "exp-999"}},
        service=resume_service,
    )
    assert missing["statusCode"] == 404
    assert _parse_body(missing)["error"] == "NotFound"


def test_education_handler_list_filter_and_by_id(resume_service: ResumeService) -> None:
    resp = education.lambda_handler({"httpMethod": "GET", "path": "/education"}, service=resume_service)
    assert resp["statusCode"] == 200
    body = _parse_body(resp)
    assert body["count"] == 1
    assert body["education"][0]["institution"] == "University of Washington"

    filtered = education.lambda_handler(
        {"queryStringParameters": {"institution": "Washington"}},
        service=resume_service,
    )
    assert _parse_body(filtered)["count"] == 1

    single = education.lambda_handler(
        {"pathParameters": {"id": "edu-001"}},
        service=resume_service,
    )
    assert single["statusCode"] == 200
    assert _parse_body(single)["degree"] == "Bachelor of Science in Computer Science"

    missing = education.lambda_handler(
        {"pathParameters": {"id": "edu-404"}},
        service=resume_service,
    )
    assert missing["statusCode"] == 404


def test_skills_handler_all_and_category(resume_service: ResumeService) -> None:
    resp = skills.lambda_handler({"httpMethod": "GET", "path": "/skills"}, service=resume_service)
    assert resp["statusCode"] == 200
    body = _parse_body(resp)
    assert "aws_serverless" in body["categories"]
    assert "AWS Lambda" in body["skills"]["aws_serverless"]

    by_path = skills.lambda_handler(
        {"pathParameters": {"category": "programming"}},
        service=resume_service,
    )
    assert by_path["statusCode"] == 200
    assert "Python" in _parse_body(by_path)["skills"]

    by_query = skills.lambda_handler(
        {"queryStringParameters": {"category": "devops_iac"}},
        service=resume_service,
    )
    assert by_query["statusCode"] == 200
    assert "AWS CLI" in _parse_body(by_query)["skills"]

    missing = skills.lambda_handler(
        {"pathParameters": {"category": "unknown_category"}},
        service=resume_service,
    )
    assert missing["statusCode"] == 404


def test_resume_and_health_handler(resume_service: ResumeService) -> None:
    full_resp = resume.lambda_handler({"path": "/resume"}, service=resume_service)
    assert full_resp["statusCode"] == 200
    full_body = _parse_body(full_resp)
    assert "personal" in full_body
    assert "experience" in full_body
    assert "education" in full_body
    assert "skills" in full_body

    health_resp = resume.lambda_handler({"path": "/health"}, service=resume_service)
    assert health_resp["statusCode"] == 200
    health_body = _parse_body(health_resp)
    assert health_body["status"] == "healthy"
    assert health_body["json_file_available"] is True

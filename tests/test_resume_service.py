"""Unit tests for resume_service, JSON loading, DynamoDB modeling, and seeding."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from resume_service import (
    DEFAULT_RESUME_PATH,
    ResumeDataError,
    ResumeNotFoundError,
    ResumeService,
    build_dynamodb_items,
    load_resume_from_json,
)
from scripts.seed_dynamodb import seed_table
from tests.fakes import FakeDynamoDBTable


def test_load_resume_from_default_json() -> None:
    data = load_resume_from_json(DEFAULT_RESUME_PATH)
    assert data["resume_id"] == "default"
    assert data["personal"]["full_name"] == "Alex Morgan"
    assert len(data["experience"]) >= 2
    assert len(data["education"]) >= 1
    assert "aws_serverless" in data["skills"]


def test_load_resume_missing_or_invalid_file(tmp_path: Path) -> None:
    with pytest.raises(ResumeDataError, match="not found"):
        load_resume_from_json(tmp_path / "missing.json")

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not-valid-json", encoding="utf-8")
    with pytest.raises(ResumeDataError, match="Failed to parse"):
        load_resume_from_json(bad_json)

    incomplete = tmp_path / "incomplete.json"
    incomplete.write_text(json.dumps({"personal": {}}), encoding="utf-8")
    with pytest.raises(ResumeDataError, match="missing required section"):
        load_resume_from_json(incomplete)


def test_build_dynamodb_items_keys_and_seed_dry_run() -> None:
    resume = load_resume_from_json(DEFAULT_RESUME_PATH)
    items = build_dynamodb_items(resume)

    keys = {(item["pk"], item["sk"]) for item in items}
    assert ("RESUME#default", "PERSONAL") in keys
    assert ("RESUME#default", "EXPERIENCE#001#exp-001") in keys
    assert ("RESUME#default", "EDUCATION#001#edu-001") in keys
    assert ("RESUME#default", "SKILLS#aws_serverless") in keys

    dry_run_items = seed_table("dummy-table", dry_run=True)
    assert len(dry_run_items) == len(items)


def test_service_dynamodb_mode_with_pagination_and_decimals() -> None:
    fake_table = FakeDynamoDBTable(page_size=2)
    seeded = seed_table("resume-table", table_resource=fake_table)
    assert len(seeded) > 0

    # Inject a Decimal value to verify DynamoDB Decimal normalization
    personal_item = fake_table.items[("RESUME#default", "PERSONAL")]
    personal_item["data"]["years_experience"] = Decimal("4")

    service = ResumeService(
        table_name="resume-table",
        data_source="dynamodb",
        table_resource=fake_table,
    )

    personal, source = service.get_personal()
    assert source == "dynamodb"
    assert personal["years_experience"] == 4
    assert isinstance(personal["years_experience"], int)

    experiences, exp_source = service.get_experience()
    assert exp_source == "dynamodb"
    assert len(experiences) == 3

    education, edu_source = service.get_education()
    assert edu_source == "dynamodb"
    assert education[0]["institution"] == "University of Washington"

    skills, skills_source = service.get_skills()
    assert skills_source == "dynamodb"
    assert "Python" in skills["programming"]

    cat_payload, cat_source = service.get_skills(category="programming")
    assert cat_source == "dynamodb"
    assert cat_payload == {"category": "programming", "skills": skills["programming"]}

    full_resume, full_source = service.get_full_resume()
    assert full_source == "dynamodb"
    assert full_resume["personal"]["full_name"] == "Alex Morgan"
    assert len(full_resume["experience"]) == 3


def test_service_auto_mode_falls_back_to_json_on_empty_or_error() -> None:
    empty_table = FakeDynamoDBTable()
    auto_service = ResumeService(
        table_name="resume-table",
        data_source="auto",
        table_resource=empty_table,
    )
    personal, source = auto_service.get_personal()
    assert source == "json"
    assert personal["full_name"] == "Alex Morgan"

    broken_table = FakeDynamoDBTable(fail_on_read=True)
    fallback_service = ResumeService(
        table_name="resume-table",
        data_source="auto",
        table_resource=broken_table,
    )
    exp, exp_source = fallback_service.get_experience()
    assert exp_source == "json"
    assert len(exp) == 3


def test_service_strict_dynamodb_errors() -> None:
    empty_table = FakeDynamoDBTable()
    strict_service = ResumeService(
        table_name="resume-table",
        data_source="dynamodb",
        table_resource=empty_table,
    )
    with pytest.raises(ResumeNotFoundError):
        strict_service.get_personal()

    broken_table = FakeDynamoDBTable(fail_on_read=True)
    failing_service = ResumeService(
        table_name="resume-table",
        data_source="dynamodb",
        table_resource=broken_table,
    )
    with pytest.raises(ResumeDataError, match="DynamoDB query failed"):
        failing_service.get_personal()

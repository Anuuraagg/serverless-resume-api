"""Resume data access service supporting local JSON files and Amazon DynamoDB."""

from __future__ import annotations

import json
import logging
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_RESUME_PATH = Path(__file__).resolve().parent / "data" / "resume.json"
DEFAULT_RESUME_ID = "default"
VALID_DATA_SOURCES = {"json", "dynamodb", "auto"}


class ResumeNotFoundError(LookupError):
    """Raised when a requested resume section or item cannot be found."""


class ResumeDataError(RuntimeError):
    """Raised when resume data cannot be loaded or is malformed."""


def _normalize_decimals(value: Any) -> Any:
    """Recursively convert DynamoDB Decimal values to int or float for JSON output."""
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    if isinstance(value, list):
        return [_normalize_decimals(item) for item in value]
    if isinstance(value, dict):
        return {k: _normalize_decimals(v) for k, v in value.items()}
    return value


def load_resume_from_json(json_path: str | Path | None = None) -> dict[str, Any]:
    """Read and validate resume data from a JSON file."""
    path = Path(json_path) if json_path else DEFAULT_RESUME_PATH
    if not path.is_file():
        raise ResumeDataError(f"Resume JSON file not found: {path}")

    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ResumeDataError(f"Failed to parse resume JSON file {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ResumeDataError("Resume JSON root must be an object.")

    for required_section in ("personal", "experience", "education", "skills"):
        if required_section not in data:
            raise ResumeDataError(f"Resume JSON missing required section: '{required_section}'")

    return data


def build_partition_key(resume_id: str = DEFAULT_RESUME_ID) -> str:
    """Build the DynamoDB partition key for a resume record."""
    return f"RESUME#{resume_id}"


def build_dynamodb_items(
    resume_data: dict[str, Any],
    resume_id: str | None = None,
) -> list[dict[str, Any]]:
    """Transform structured resume JSON into DynamoDB items with partition and sort keys."""
    effective_id = resume_id or str(resume_data.get("resume_id") or DEFAULT_RESUME_ID)
    pk = build_partition_key(effective_id)
    items: list[dict[str, Any]] = [
        {
            "pk": pk,
            "sk": "PERSONAL",
            "section": "personal",
            "data": resume_data["personal"],
        }
    ]

    for idx, exp in enumerate(resume_data.get("experience", []), start=1):
        item_id = str(exp.get("id") or f"exp-{idx:03d}")
        items.append(
            {
                "pk": pk,
                "sk": f"EXPERIENCE#{idx:03d}#{item_id}",
                "section": "experience",
                "item_id": item_id,
                "data": exp,
            }
        )

    for idx, edu in enumerate(resume_data.get("education", []), start=1):
        item_id = str(edu.get("id") or f"edu-{idx:03d}")
        items.append(
            {
                "pk": pk,
                "sk": f"EDUCATION#{idx:03d}#{item_id}",
                "section": "education",
                "item_id": item_id,
                "data": edu,
            }
        )

    for category, skill_list in resume_data.get("skills", {}).items():
        items.append(
            {
                "pk": pk,
                "sk": f"SKILLS#{category}",
                "section": "skills",
                "category": category,
                "data": skill_list,
            }
        )

    for idx, cert in enumerate(resume_data.get("certifications", []), start=1):
        item_id = str(cert.get("id") or f"cert-{idx:03d}")
        items.append(
            {
                "pk": pk,
                "sk": f"CERTIFICATION#{idx:03d}#{item_id}",
                "section": "certifications",
                "item_id": item_id,
                "data": cert,
            }
        )

    return items


class DynamoDBResumeRepository:
    """Repository for querying resume sections from Amazon DynamoDB using pk/sk."""

    def __init__(
        self,
        table_name: str,
        resume_id: str = DEFAULT_RESUME_ID,
        table_resource: Any = None,
        region_name: str | None = None,
    ) -> None:
        self.table_name = table_name
        self.resume_id = resume_id
        self.pk = build_partition_key(resume_id)
        self._table = table_resource
        self._region_name = region_name

    @property
    def table(self) -> Any:
        """Lazily initialize the boto3 DynamoDB Table resource."""
        if self._table is None:
            import boto3  # Imported lazily so offline tests run without boto3 installed.

            kwargs = {"region_name": self._region_name} if self._region_name else {}
            self._table = boto3.resource("dynamodb", **kwargs).Table(self.table_name)
        return self._table

    def get_personal(self) -> dict[str, Any] | None:
        """Fetch the personal section via GetItem on (pk, sk='PERSONAL')."""
        response = self.table.get_item(Key={"pk": self.pk, "sk": "PERSONAL"})
        item = response.get("Item")
        if not item:
            return None
        return _normalize_decimals(item.get("data"))

    def _query_prefix(self, sk_prefix: str) -> list[dict[str, Any]]:
        """Query items for the resume partition key matching a sort-key prefix."""
        items: list[dict[str, Any]] = []
        last_evaluated_key = None

        while True:
            query_kwargs: dict[str, Any] = {
                "KeyConditionExpression": "pk = :pk AND begins_with(sk, :sk_prefix)",
                "ExpressionAttributeValues": {
                    ":pk": self.pk,
                    ":sk_prefix": sk_prefix,
                },
            }
            if last_evaluated_key is not None:
                query_kwargs["ExclusiveStartKey"] = last_evaluated_key

            response = self.table.query(**query_kwargs)
            items.extend(_normalize_decimals(response.get("Items", [])))
            last_evaluated_key = response.get("LastEvaluatedKey")
            if not last_evaluated_key:
                break

        return items

    def get_experience(self) -> list[dict[str, Any]]:
        """Fetch all experience records ordered by sort key."""
        items = self._query_prefix("EXPERIENCE#")
        return [item["data"] for item in items if "data" in item]

    def get_education(self) -> list[dict[str, Any]]:
        """Fetch all education records ordered by sort key."""
        items = self._query_prefix("EDUCATION#")
        return [item["data"] for item in items if "data" in item]

    def get_skills(self) -> dict[str, list[str]]:
        """Fetch all skill categories mapped to their skill lists."""
        items = self._query_prefix("SKILLS#")
        skills: dict[str, list[str]] = {}
        for item in items:
            category = item.get("category") or str(item.get("sk", "")).removeprefix("SKILLS#")
            if category and "data" in item:
                skills[category] = item["data"]
        return skills

    def get_skill_category(self, category: str) -> list[str] | None:
        """Fetch a single skill category via GetItem on (pk, sk='SKILLS#<category>')."""
        response = self.table.get_item(Key={"pk": self.pk, "sk": f"SKILLS#{category}"})
        item = response.get("Item")
        if not item:
            return None
        return _normalize_decimals(item.get("data"))

    def get_full_resume(self) -> dict[str, Any] | None:
        """Fetch the complete resume in a single partition query."""
        items: list[dict[str, Any]] = []
        last_evaluated_key = None

        while True:
            query_kwargs: dict[str, Any] = {
                "KeyConditionExpression": "pk = :pk",
                "ExpressionAttributeValues": {":pk": self.pk},
            }
            if last_evaluated_key is not None:
                query_kwargs["ExclusiveStartKey"] = last_evaluated_key

            response = self.table.query(**query_kwargs)
            items.extend(_normalize_decimals(response.get("Items", [])))
            last_evaluated_key = response.get("LastEvaluatedKey")
            if not last_evaluated_key:
                break

        if not items:
            return None

        resume: dict[str, Any] = {
            "resume_id": self.resume_id,
            "personal": {},
            "experience": [],
            "education": [],
            "skills": {},
            "certifications": [],
        }

        for item in sorted(items, key=lambda entry: str(entry.get("sk", ""))):
            section = item.get("section")
            if section == "personal":
                resume["personal"] = item.get("data", {})
            elif section in ("experience", "education", "certifications"):
                if "data" in item:
                    resume[section].append(item["data"])
            elif section == "skills":
                category = item.get("category") or str(item.get("sk", "")).removeprefix("SKILLS#")
                if category and "data" in item:
                    resume["skills"][category] = item["data"]

        return resume


class ResumeService:
    """High-level resume query service backing all API Gateway Lambda handlers."""

    def __init__(
        self,
        json_path: str | Path | None = None,
        table_name: str | None = None,
        resume_id: str | None = None,
        data_source: str | None = None,
        table_resource: Any = None,
    ) -> None:
        self.json_path = Path(json_path) if json_path else Path(
            os.environ.get("RESUME_JSON_PATH") or DEFAULT_RESUME_PATH
        )
        self.table_name = (
            table_name if table_name is not None else os.environ.get("RESUME_TABLE_NAME", "").strip()
        )
        self.resume_id = resume_id or os.environ.get("RESUME_ID", DEFAULT_RESUME_ID).strip() or DEFAULT_RESUME_ID

        configured_source = (data_source or os.environ.get("DATA_SOURCE", "auto")).strip().lower()
        if configured_source not in VALID_DATA_SOURCES:
            raise ValueError(
                f"Invalid DATA_SOURCE '{configured_source}'. Expected one of {sorted(VALID_DATA_SOURCES)}."
            )
        self.data_source = configured_source

        self._repo: DynamoDBResumeRepository | None = None
        if self.table_name or table_resource is not None:
            self._repo = DynamoDBResumeRepository(
                table_name=self.table_name or "ResumeData",
                resume_id=self.resume_id,
                table_resource=table_resource,
            )

    def _load_json(self) -> dict[str, Any]:
        return load_resume_from_json(self.json_path)

    def _try_dynamodb(self, operation: Any) -> Any:
        """Run a DynamoDB repository call according to configured data_source mode."""
        if self.data_source == "json" or self._repo is None:
            return None

        try:
            return operation(self._repo)
        except Exception as exc:
            if self.data_source == "dynamodb":
                raise ResumeDataError(f"DynamoDB query failed: {exc}") from exc
            logger.warning("DynamoDB lookup failed in 'auto' mode, falling back to JSON: %s", exc)
            return None

    def get_personal(self) -> tuple[dict[str, Any], str]:
        """Return personal profile details and the backend source used."""
        ddb_result = self._try_dynamodb(lambda repo: repo.get_personal())
        if ddb_result:
            return ddb_result, "dynamodb"

        if self.data_source == "dynamodb":
            raise ResumeNotFoundError(f"Personal section not found in DynamoDB for resume '{self.resume_id}'.")

        data = self._load_json()
        return data["personal"], "json"

    def get_experience(
        self,
        company: str | None = None,
        item_id: str | None = None,
    ) -> tuple[list[dict[str, Any]] | dict[str, Any], str]:
        """Return work experience entries, optionally filtered by company or id."""
        ddb_items = self._try_dynamodb(lambda repo: repo.get_experience())
        if ddb_items:
            items, source = ddb_items, "dynamodb"
        elif self.data_source == "dynamodb":
            raise ResumeNotFoundError(f"Experience records not found in DynamoDB for resume '{self.resume_id}'.")
        else:
            items, source = list(self._load_json().get("experience", [])), "json"

        if item_id:
            for entry in items:
                if str(entry.get("id", "")).lower() == item_id.lower():
                    return entry, source
            raise ResumeNotFoundError(f"Experience item '{item_id}' not found.")

        if company:
            target = company.lower()
            items = [entry for entry in items if target in str(entry.get("company", "")).lower()]

        return items, source

    def get_education(
        self,
        institution: str | None = None,
        item_id: str | None = None,
    ) -> tuple[list[dict[str, Any]] | dict[str, Any], str]:
        """Return education entries, optionally filtered by institution or id."""
        ddb_items = self._try_dynamodb(lambda repo: repo.get_education())
        if ddb_items:
            items, source = ddb_items, "dynamodb"
        elif self.data_source == "dynamodb":
            raise ResumeNotFoundError(f"Education records not found in DynamoDB for resume '{self.resume_id}'.")
        else:
            items, source = list(self._load_json().get("education", [])), "json"

        if item_id:
            for entry in items:
                if str(entry.get("id", "")).lower() == item_id.lower():
                    return entry, source
            raise ResumeNotFoundError(f"Education item '{item_id}' not found.")

        if institution:
            target = institution.lower()
            items = [entry for entry in items if target in str(entry.get("institution", "")).lower()]

        return items, source

    def get_skills(
        self,
        category: str | None = None,
    ) -> tuple[dict[str, list[str]] | dict[str, Any], str]:
        """Return skills grouped by category, or a single category when specified."""
        if category:
            ddb_cat = self._try_dynamodb(lambda repo: repo.get_skill_category(category))
            if ddb_cat is not None:
                return {"category": category, "skills": ddb_cat}, "dynamodb"

        ddb_skills = self._try_dynamodb(lambda repo: repo.get_skills())
        if ddb_skills:
            skills_map, source = ddb_skills, "dynamodb"
        elif self.data_source == "dynamodb":
            raise ResumeNotFoundError(f"Skills records not found in DynamoDB for resume '{self.resume_id}'.")
        else:
            skills_map, source = dict(self._load_json().get("skills", {})), "json"

        if category:
            for key, values in skills_map.items():
                if key.lower() == category.lower():
                    return {"category": key, "skills": values}, source
            raise ResumeNotFoundError(f"Skill category '{category}' not found.")

        return skills_map, source

    def get_full_resume(self) -> tuple[dict[str, Any], str]:
        """Return the complete resume payload."""
        ddb_resume = self._try_dynamodb(lambda repo: repo.get_full_resume())
        if ddb_resume and ddb_resume.get("personal"):
            return ddb_resume, "dynamodb"

        if self.data_source == "dynamodb":
            raise ResumeNotFoundError(f"Resume '{self.resume_id}' not found in DynamoDB.")

        return self._load_json(), "json"

    def get_health(self) -> dict[str, Any]:
        """Return service configuration and JSON file readiness."""
        json_available = self.json_path.is_file()
        return {
            "status": "healthy" if json_available or self._repo is not None else "degraded",
            "data_source_mode": self.data_source,
            "dynamodb_configured": bool(self.table_name),
            "dynamodb_table": self.table_name or None,
            "json_file_available": json_available,
            "resume_id": self.resume_id,
        }


def build_default_service() -> ResumeService:
    """Construct a ResumeService from environment variables."""
    return ResumeService()

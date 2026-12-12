"""Seed the Amazon DynamoDB resume table from src/data/resume.json."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from resume_service import DEFAULT_RESUME_PATH, build_dynamodb_items, load_resume_from_json  # noqa: E402


def seed_table(
    table_name: str,
    json_path: Path = DEFAULT_RESUME_PATH,
    resume_id: str | None = None,
    region_name: str | None = None,
    dry_run: bool = False,
    table_resource: Any = None,
) -> list[dict[str, Any]]:
    """Build DynamoDB items from resume JSON and write them to DynamoDB (or print in dry-run)."""
    resume_data = load_resume_from_json(json_path)
    items = build_dynamodb_items(resume_data, resume_id=resume_id)

    if dry_run:
        return items

    table = table_resource
    if table is None:
        import boto3  # Imported lazily so --dry-run and unit tests work without boto3.

        kwargs = {"region_name": region_name} if region_name else {}
        table = boto3.resource("dynamodb", **kwargs).Table(table_name)

    with table.batch_writer() as batch:
        for item in items:
            batch.put_item(Item=item)

    return items


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for seeding DynamoDB with resume items."""
    parser = argparse.ArgumentParser(description="Seed Amazon DynamoDB with resume data from JSON.")
    parser.add_argument("--table-name", default="serverless-resume-data", help="Target DynamoDB table name.")
    parser.add_argument("--file", type=Path, default=DEFAULT_RESUME_PATH, help="Path to resume JSON file.")
    parser.add_argument("--resume-id", default=None, help="Override resume_id partition key suffix.")
    parser.add_argument("--region", default=None, help="AWS region name (optional).")
    parser.add_argument("--dry-run", action="store_true", help="Print generated DynamoDB items without writing.")
    args = parser.parse_args(argv)

    items = seed_table(
        table_name=args.table_name,
        json_path=args.file,
        resume_id=args.resume_id,
        region_name=args.region,
        dry_run=args.dry_run,
    )

    if args.dry_run:
        print(json.dumps(items, indent=2))
    else:
        print(f"Successfully seeded {len(items)} items into DynamoDB table '{args.table_name}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

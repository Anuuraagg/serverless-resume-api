"""AWS Lambda handler for GET /experience and GET /experience/{id}."""

from __future__ import annotations

from typing import Any

from handlers.base import execute_handler
from http_utils import get_path_param, get_query_param
from resume_service import ResumeService


def lambda_handler(
    event: dict[str, Any] | None,
    context: Any = None,
    service: ResumeService | None = None,
) -> dict[str, Any]:
    """Return work experience records, optionally filtered by id or company."""

    def _action(svc: ResumeService, evt: dict[str, Any]) -> tuple[Any, str]:
        item_id = get_path_param(evt, "id")
        company = get_query_param(evt, "company")
        items, source = svc.get_experience(company=company, item_id=item_id)
        if item_id:
            return items, source
        return {"count": len(items), "experience": items}, source

    return execute_handler(event=event, action=_action, service=service)
